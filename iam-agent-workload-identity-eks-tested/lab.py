"""IAM agent and workload identity (preview) on Amazon EKS: several workloads on ONE IAM role, each with its own
verifiable identity. What a resource policy can tell apart, what a JWT-SVID contains, whether the identity survives
role chaining, and what CloudTrail records.

Run from AWS CloudShell, one step at a time:

    pip install -q -U boto3
    python3 lab.py setup      # about 20 minutes: network, EKS Auto Mode cluster, roles, bucket, identities, pods
    python3 lab.py test       # about 5 minutes: the tests from inside the pods
    python3 lab.py disable    # about 3 minutes: turn the identity off for one workload and try again
    python3 lab.py trail      # run 15 minutes or more after "test": what CloudTrail recorded
    python3 lab.py teardown   # about 15 minutes: removes everything

What it creates: a VPC with two public subnets, an EKS Auto Mode cluster, three IAM roles for the cluster, its nodes
and the workloads plus one role to chain into, a workload identity provider and two templates in IAM, an S3 bucket
with one object, and five small pods. kubectl must be on the path (it is in CloudShell).

The pods run a public Python image and install boto3 and PyJWT when they start. A JWT-SVID is a bearer credential:
the probe verifies it and prints its claims inside the pod, and the token itself is never printed or copied out.
The account ID and bucket name are masked in what is printed.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

STATE = Path("agent-identity-state.json")
session = boto3.session.Session()
REGION = session.region_name
ACCOUNT = session.client("sts").get_caller_identity()["Account"]
iam = session.client("iam")
eks = session.client("eks")
ec2 = session.client("ec2")
s3 = session.client("s3")
START = time.time()
NAMESPACE = "agents"
EKS_DEFINITION = "arn:aws:iam::aws:workload-identity-template-definition/eks.amazonaws.com/account-provider-default:1"
FACT = "aws:WorkloadAttestation/aws/eks/"


def state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save(**more) -> dict:
    st = state()
    st.update(more)
    STATE.write_text(json.dumps(st))
    return st


def mask(text: str) -> str:
    text = text.replace(ACCOUNT, "111122223333")
    st = state()
    if st.get("bucket"):
        text = text.replace(st["bucket"], "amzn-s3-demo-bucket")
    return text


def say(*parts) -> None:
    print(f"[{time.time() - START:5.0f} s] " + mask(" ".join(str(p) for p in parts)), flush=True)


def problem(error: Exception) -> str:
    if isinstance(error, ClientError):
        e = error.response
        return f"HTTP {e['ResponseMetadata']['HTTPStatusCode']} {e['Error'].get('Code')}: {e['Error'].get('Message', '')[:300]}"
    return f"{type(error).__name__}: {str(error)[:300]}"


def kubectl(*args: str, stdin: str | None = None, timeout: int = 180) -> str:
    done = subprocess.run(["kubectl", *args], input=stdin, capture_output=True, text=True, timeout=timeout)
    if done.returncode:
        raise RuntimeError(f"kubectl {' '.join(args[:4])}: {done.stderr.strip()[:400]}")
    return done.stdout


# ---------------------------------------------------------------- the probe that runs inside each pod

PROBE = r'''
import base64, json, sys, urllib.request
import boto3
from botocore.exceptions import ClientError

region = boto3.session.Session().region_name
sts = boto3.client("sts")


def out(**fields):
    print(json.dumps(fields, default=str))


def fail(error):
    e = error.response
    out(ok=False, code=e["Error"].get("Code"), message=e["Error"].get("Message", "")[:260])


def s3_get(client, bucket, key):
    try:
        body = client.get_object(Bucket=bucket, Key=key)["Body"].read().decode()
        out(ok=True, body=body.strip())
    except ClientError as error:
        fail(error)


command = sys.argv[1]
if command == "whoami":
    out(ok=True, arn=sts.get_caller_identity()["Arn"])
elif command == "s3get":
    s3_get(boto3.client("s3"), sys.argv[2], sys.argv[3])
elif command == "jwt":
    import jwt
    try:
        token = sts.get_web_identity_token(TokenType="JWT_SVID", Audience=[sys.argv[2]], SigningAlgorithm=sys.argv[3], DurationSeconds=300)["WebIdentityToken"]
    except ClientError as error:
        fail(error)
        sys.exit(0)
    header = jwt.get_unverified_header(token)
    issuer = jwt.decode(token, options={"verify_signature": False})["iss"]
    discovery = json.load(urllib.request.urlopen(issuer + "/.well-known/openid-configuration", timeout=15))
    key = jwt.PyJWKClient(discovery["jwks_uri"]).get_signing_key_from_jwt(token)
    claims = jwt.decode(token, key.key, algorithms=[header["alg"]], audience=sys.argv[2], issuer=issuer)   # raises if the signature, audience or issuer is wrong
    out(ok=True, verified=True, alg=header["alg"], claims={k: claims[k] for k in sorted(claims) if k != "jti"}, lifetime=claims["exp"] - claims["iat"],
        claim_names=sorted(claims), token_length=len(token))
elif command == "chain":
    try:
        creds = sts.assume_role(RoleArn=sys.argv[2], RoleSessionName="chained-from-pod")["Credentials"]
    except ClientError as error:
        fail(error)
        sys.exit(0)
    chained = boto3.session.Session(aws_access_key_id=creds["AccessKeyId"], aws_secret_access_key=creds["SecretAccessKey"], aws_session_token=creds["SessionToken"], region_name=region)
    out(ok=True, arn=chained.client("sts").get_caller_identity()["Arn"])
    s3_get(chained.client("s3"), sys.argv[3], sys.argv[4])
'''


def manifest(image: str) -> str:
    parts = [f"apiVersion: v1\nkind: Namespace\nmetadata:\n  name: {NAMESPACE}\n",
             "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: probe\n  namespace: " + NAMESPACE + "\ndata:\n  probe.py: |\n"
             + "\n".join("    " + line for line in PROBE.strip().splitlines()) + "\n"]
    for name, replicas in (("agent-a", 1), ("agent-b", 1), ("agent-plain", 1), ("agent-pod", 2)):
        parts.append(f"apiVersion: v1\nkind: ServiceAccount\nmetadata:\n  name: {name}\n  namespace: {NAMESPACE}\n")
        parts.append(f"""apiVersion: apps/v1
kind: Deployment
metadata:
  name: {name}
  namespace: {NAMESPACE}
spec:
  replicas: {replicas}
  selector:
    matchLabels: {{app: {name}}}
  template:
    metadata:
      labels: {{app: {name}}}
    spec:
      serviceAccountName: {name}
      containers:
        - name: probe
          image: {image}
          command: ["sh", "-c", "pip install -q boto3 'pyjwt[crypto]' && touch /tmp/ready && sleep infinity"]
          env:
            - {{name: AWS_DEFAULT_REGION, value: {REGION}}}
          readinessProbe:
            exec: {{command: ["test", "-f", "/tmp/ready"]}}
            periodSeconds: 3
          resources:
            requests: {{cpu: 100m, memory: 200Mi}}
          volumeMounts:
            - {{name: probe, mountPath: /probe}}
      volumes:
        - name: probe
          configMap: {{name: probe}}
""")
    return "---\n".join(parts)


def pods(app: str) -> list[str]:
    names = kubectl("get", "pods", "-n", NAMESPACE, "-l", f"app={app}", "--field-selector=status.phase=Running", "-o", "jsonpath={.items[*].metadata.name}").split()
    return sorted(names)


def probe(pod: str, *args: str) -> list[dict]:
    text = kubectl("exec", "-n", NAMESPACE, pod, "--", "python", "/probe/probe.py", *args, timeout=120)
    return [json.loads(line) for line in text.splitlines() if line.startswith("{")]


def brief(result: dict) -> str:
    if result.get("ok"):
        return "OK " + json.dumps({k: v for k, v in result.items() if k != "ok"})
    return f"DENIED {result.get('code')}: {result.get('message')}"


# ---------------------------------------------------------------- setup

def trust(service: str, actions: list[str]) -> str:
    return json.dumps({"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Principal": {"Service": service}, "Action": actions}]})


def setup() -> None:
    say("boto3", boto3.__version__, "| Region", REGION)
    tag = uuid.uuid4().hex[:8]
    name = f"agent-id-lab-{tag}"
    save(tag=tag, name=name)

    vpc = ec2.create_vpc(CidrBlock="10.78.0.0/16", TagSpecifications=[{"ResourceType": "vpc", "Tags": [{"Key": "Name", "Value": name}]}])["Vpc"]["VpcId"]
    save(vpc=vpc)
    ec2.modify_vpc_attribute(VpcId=vpc, EnableDnsSupport={"Value": True})
    ec2.modify_vpc_attribute(VpcId=vpc, EnableDnsHostnames={"Value": True})
    igw = ec2.create_internet_gateway()["InternetGateway"]["InternetGatewayId"]
    save(igw=igw)
    ec2.attach_internet_gateway(InternetGatewayId=igw, VpcId=vpc)
    table = ec2.describe_route_tables(Filters=[{"Name": "vpc-id", "Values": [vpc]}])["RouteTables"][0]["RouteTableId"]
    ec2.create_route(RouteTableId=table, DestinationCidrBlock="0.0.0.0/0", GatewayId=igw)
    zones = [z["ZoneName"] for z in ec2.describe_availability_zones(Filters=[{"Name": "state", "Values": ["available"]}])["AvailabilityZones"]][:2]
    subnets = []
    for i, zone in enumerate(zones):
        subnet = ec2.create_subnet(VpcId=vpc, CidrBlock=f"10.78.{i * 16}.0/20", AvailabilityZone=zone)["Subnet"]["SubnetId"]
        ec2.modify_subnet_attribute(SubnetId=subnet, MapPublicIpOnLaunch={"Value": True})
        subnets.append(subnet)
    save(subnets=subnets)

    cluster_role = iam.create_role(RoleName=f"{name}-cluster", AssumeRolePolicyDocument=trust("eks.amazonaws.com", ["sts:AssumeRole", "sts:TagSession"]))["Role"]["Arn"]
    save(cluster_role=f"{name}-cluster")
    for policy in ("AmazonEKSClusterPolicy", "AmazonEKSComputePolicy", "AmazonEKSBlockStoragePolicy", "AmazonEKSLoadBalancingPolicy", "AmazonEKSNetworkingPolicy"):
        iam.attach_role_policy(RoleName=f"{name}-cluster", PolicyArn=f"arn:aws:iam::aws:policy/{policy}")
    node_role = iam.create_role(RoleName=f"{name}-node", AssumeRolePolicyDocument=trust("ec2.amazonaws.com", ["sts:AssumeRole"]))["Role"]["Arn"]
    save(node_role=f"{name}-node")
    for policy in ("AmazonEKSWorkerNodeMinimalPolicy", "AmazonEC2ContainerRegistryPullOnly"):
        iam.attach_role_policy(RoleName=f"{name}-node", PolicyArn=f"arn:aws:iam::aws:policy/{policy}")
    iam.put_role_policy(RoleName=f"{name}-node", PolicyName="trust-bundles", PolicyDocument=json.dumps(
        {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": "sts:GetTrustBundles", "Resource": "*"}]}))
    time.sleep(12)                                  # new roles take a few seconds to be usable

    started = time.time()
    for attempt_number in range(6):
        try:
            eks.create_cluster(name=name, roleArn=cluster_role, resourcesVpcConfig={"subnetIds": subnets, "endpointPublicAccess": True},
                               accessConfig={"authenticationMode": "API", "bootstrapClusterCreatorAdminPermissions": True},
                               computeConfig={"enabled": True, "nodePools": ["general-purpose", "system"], "nodeRoleArn": node_role},
                               kubernetesNetworkConfig={"elasticLoadBalancing": {"enabled": True}}, storageConfig={"blockStorage": {"enabled": True}},
                               bootstrapSelfManagedAddons=False)
            break
        except ClientError as error:
            if attempt_number == 5 or error.response["Error"]["Code"] not in ("InvalidParameterException",):
                raise
            time.sleep(10)
    save(cluster=name)
    say("cluster requested (EKS Auto Mode); waiting")
    eks.get_waiter("cluster_active").wait(name=name, WaiterConfig={"Delay": 20, "MaxAttempts": 90})
    info = eks.describe_cluster(name=name)["cluster"]
    say(f"cluster ACTIVE {time.time() - started:.0f} s after the create call; Kubernetes {info['version']}")
    subprocess.run(["aws", "eks", "update-kubeconfig", "--name", name, "--region", REGION], check=True, capture_output=True)
    identities()


def identities() -> None:
    """Everything after the cluster exists. Run by setup; can be run again on its own."""
    st = state()
    name = st["name"]
    cluster_arn = eks.describe_cluster(name=name)["cluster"]["arn"]

    if st.get("provider_arn"):                       # resumed after an earlier partial run
        provider = {"Arn": st["provider_arn"], "WorkloadIdentityDomain": st["domain"]}
        say("provider already exists; trust domain", st["domain"])
    else:
        provider = iam.create_workload_identity_provider(ProviderName=name, Scheme="SPIFFE", ResourceScope="ACCOUNT", WorkloadIdentityDomain=f"{ACCOUNT}.aws.internal")
        save(provider_arn=provider["Arn"], domain=provider.get("WorkloadIdentityDomain"), issuer=(provider.get("OutboundSigners") or {}).get("OidcIssuerUri"))
        say("provider created; trust domain", provider.get("WorkloadIdentityDomain"), "| JWT signers", [j.get("SigningAlgorithm") for j in (provider.get("OutboundSigners") or {}).get("Jwt", [])],
            "| X.509 signers", len((provider.get("OutboundSigners") or {}).get("X509", [])))
    if st.get("template_arn"):
        template = {"Arn": st["template_arn"]}
        say("template already exists")
    else:
        template = iam.create_workload_identity_template(TemplateDefinition={"TemplateDefinitionArn": EKS_DEFINITION, "ReplacementValues": {
            "Name": {"Values": [f"{name}-sa"]}, "WorkloadIdentityProviderArn": {"Values": [provider["Arn"]]}}})
        save(template_arn=template["Arn"])
        say("template from the EKS definition; path pattern:", template["PathPattern"].replace(FACT, ""))
    attestation = iam.get_workload_identity_template_attestation_policy(WorkloadIdentityTemplateArn=template["Arn"])["AttestationPolicy"]
    shown = attestation if isinstance(attestation, str) else json.dumps(attestation)
    say("its attestation policy (", type(attestation).__name__, "):", shown.replace(cluster_arn, "arn:aws:eks:region:111122223333:cluster/lab").replace(ACCOUNT, "111122223333")[:900])
    try:
        per_pod = iam.create_workload_identity_template(
            Name=f"{name}-pod", ResourceScope="ACCOUNT", WorkloadIdentityProviderArn=provider["Arn"],
            PathPattern="{aws:RequestedRegion}/eks/{%sClusterName}/ns/{%sNamespace}/sa/{%sServiceAccount}/pod/{%sPodName}" % (FACT, FACT, FACT, FACT),
            AttestationPolicy=attestation if isinstance(attestation, str) else json.dumps(attestation))
        save(pod_template_arn=per_pod["Arn"])
        say("second template with the pod name in the path:", per_pod["PathPattern"].replace(FACT, ""))
    except Exception as error:
        say("second template with the pod name in the path:", problem(error))

    prefix = f"spiffe://{provider.get('WorkloadIdentityDomain')}/{REGION}/eks/{name}/ns/{NAMESPACE}/sa/"
    save(prefix=prefix)
    chained = f"{name}-chained"
    shared = f"{name}-shared"
    shared_arn = iam.create_role(RoleName=shared, AssumeRolePolicyDocument=trust("pods.eks.amazonaws.com", ["sts:AssumeRole", "sts:TagSession", "sts:SetContext"]))["Role"]["Arn"]
    save(shared_role=shared, shared_arn=shared_arn)
    time.sleep(12)
    chained_arn = iam.create_role(RoleName=chained, AssumeRolePolicyDocument=json.dumps({"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Principal": {"AWS": shared_arn}, "Action": ["sts:AssumeRole", "sts:TagSession", "sts:SetContext"]}]}))["Role"]["Arn"]
    save(chained_role=chained, chained_arn=chained_arn)
    iam.put_role_policy(RoleName=shared, PolicyName="identity-credentials-and-chain", PolicyDocument=json.dumps({"Version": "2012-10-17", "Statement": [
        {"Sid": "ExternalCredentialsForItsOwnIdentity", "Effect": "Allow", "Action": ["sts:GetWebIdentityToken", "sts:GetCertificate"], "Resource": "*",
         "Condition": {"StringLike": {"aws:OriginIdentity/Subject": f"spiffe://{provider.get('WorkloadIdentityDomain')}/{REGION}/eks/{name}/*"}}},
        {"Sid": "TrustBundles", "Effect": "Allow", "Action": "sts:GetTrustBundles", "Resource": "*"},
        {"Sid": "Chain", "Effect": "Allow", "Action": ["sts:AssumeRole", "sts:TagSession", "sts:SetContext"], "Resource": chained_arn}]}))
    say("one shared role for every workload (no S3 permissions of its own) and one role to chain into")

    bucket = f"agent-id-lab-{uuid.uuid4().hex[:12]}"
    s3.create_bucket(Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": REGION})
    save(bucket=bucket)
    s3.put_object(Bucket=bucket, Key="reports/hello.txt", Body=b"hello from the bucket only agent-a may read\n")
    s3.put_bucket_policy(Bucket=bucket, Policy=json.dumps({"Version": "2012-10-17", "Statement": [{
        "Sid": "OnlyAgentA", "Effect": "Allow", "Principal": "*", "Action": "s3:GetObject", "Resource": f"arn:aws:s3:::{bucket}/*",
        "Condition": {"StringEquals": {"aws:PrincipalAccount": ACCOUNT, "aws:OriginIdentity/Subject": prefix + "agent-a",
                                       "aws:OriginIdentity/Issuer": provider["Arn"]}}}]}))
    say("bucket policy allows s3:GetObject only where aws:OriginIdentity/Subject is", prefix + "agent-a", "and the issuer is this provider")

    associations = {}
    for account, template_arn in (("agent-a", template["Arn"]), ("agent-b", template["Arn"]), ("agent-pod", state().get("pod_template_arn")), ("agent-plain", None)):
        request = {"clusterName": name, "namespace": NAMESPACE, "serviceAccount": account, "roleArn": shared_arn}
        if template_arn:
            request["workloadIdentityConfig"] = {"enabled": True, "templateArn": template_arn, "providerArn": provider["Arn"]}
        for attempt_number in range(8):
            try:
                made = eks.create_pod_identity_association(**request)["association"]
                associations[account] = made["associationId"]
                break
            except ClientError as error:
                if attempt_number == 7:
                    say(f"association for {account}:", problem(error))
                time.sleep(8)
    save(associations=associations)
    say("Pod Identity associations, all to the shared role:", {a: ("without" if a == "agent-plain" or (a == "agent-pod" and not state().get("pod_template_arn")) else "with workload identity") for a in associations})

    kubectl("apply", "-f", "-", stdin=manifest("public.ecr.aws/docker/library/python:3.13-slim"))
    started = time.time()
    say("pods applied; waiting for nodes and for the pods to be ready (Auto Mode starts nodes on demand)")
    while time.time() - started < 900:
        ready = {a: len(pods_ready(a)) for a in ("agent-a", "agent-b", "agent-plain", "agent-pod")}
        if ready == {"agent-a": 1, "agent-b": 1, "agent-plain": 1, "agent-pod": 2}:
            break
        time.sleep(10)
    say(f"pods ready after {time.time() - started:.0f} s:", ready, "| nodes:", kubectl("get", "nodes", "--no-headers").count("Ready"))


def podtemplate() -> None:
    """Create the per-pod template if setup could not, then move agent-pod's association onto it and restart its pods."""
    st = state()
    name = st["name"]
    if not st.get("pod_template_arn"):
        attestation = iam.get_workload_identity_template_attestation_policy(WorkloadIdentityTemplateArn=st["template_arn"])["AttestationPolicy"]
        try:
            per_pod = iam.create_workload_identity_template(
                Name=f"{name}-pod", ResourceScope="ACCOUNT", WorkloadIdentityProviderArn=st["provider_arn"],
                PathPattern="{aws:RequestedRegion}/eks/{%sClusterName}/ns/{%sNamespace}/sa/{%sServiceAccount}/pod/{%sPodName}" % (FACT, FACT, FACT, FACT),
                AttestationPolicy=attestation if isinstance(attestation, str) else json.dumps(attestation))
        except Exception as error:
            say("second template with the pod name in the path:", problem(error))
            return
        save(pod_template_arn=per_pod["Arn"])
        say("second template with the pod name in the path:", per_pod["PathPattern"].replace(FACT, ""))
    st = state()
    associations = st.get("associations", {})
    if associations.get("agent-pod"):
        eks.delete_pod_identity_association(clusterName=name, associationId=associations["agent-pod"])
        time.sleep(5)
    for attempt_number in range(8):
        try:
            made = eks.create_pod_identity_association(clusterName=name, namespace=NAMESPACE, serviceAccount="agent-pod", roleArn=st["shared_arn"],
                                                       workloadIdentityConfig={"enabled": True, "templateArn": st["pod_template_arn"], "providerArn": st["provider_arn"]})["association"]
            associations["agent-pod"] = made["associationId"]
            save(associations=associations)
            say("agent-pod association recreated with the per-pod template")
            break
        except ClientError as error:
            if attempt_number == 7:
                say("association for agent-pod:", problem(error))
                return
            time.sleep(8)
    time.sleep(15)
    say(kubectl("-n", NAMESPACE, "rollout", "restart", "deployment/agent-pod").strip())
    say(kubectl("-n", NAMESPACE, "rollout", "status", "deployment/agent-pod", "--timeout=150s").strip()[-200:])
    say(kubectl("-n", NAMESPACE, "get", "pods", "--no-headers").strip())


def pods_ready(app: str) -> list[str]:
    text = kubectl("get", "pods", "-n", NAMESPACE, "-l", f"app={app}", "-o", "jsonpath={range .items[*]}{.metadata.name}={.status.containerStatuses[0].ready}={.metadata.deletionTimestamp} {end}")
    return sorted(p.split("=")[0] for p in text.split() if p.endswith("=true="))        # ready, and not being deleted


# ---------------------------------------------------------------- tests

def test() -> None:
    st = state()
    bucket, key = st["bucket"], "reports/hello.txt"
    one = {a: pods_ready(a)[0] for a in ("agent-a", "agent-b", "agent-plain")}
    say("## 1. Who the pods are to AWS (all three service accounts use the same IAM role)")
    for account, pod in one.items():
        say(f"  {account}:", brief(probe(pod, "whoami")[0]).replace(pod, "<pod name>"))

    say("## 2. A bucket policy that names one workload")
    for account, pod in one.items():
        say(f"  {account} s3:GetObject:", brief(probe(pod, "s3get", bucket, key)[0]))

    say("## 3. JWT-SVID: requested, verified against the provider's published keys, and decoded inside the pod")
    for account, pod in one.items():
        for algorithm in (("RS256", "ES384") if account == "agent-a" else ("RS256",)):
            result = probe(pod, "jwt", "https://api.example.com", algorithm)[0]
            if result.get("ok"):
                claims = dict(result["claims"])
                claims["iss"] = "https://<issuer-id>." + claims["iss"].split("//")[1].split(".", 1)[1]
                say(f"  {account} {algorithm}: verified {result['verified']} | claim names {result['claim_names']} | lifetime {result['lifetime']} s | token length {result['token_length']} | "
                    + json.dumps({k: claims[k] for k in ("sub", "aud", "iss")}))
            else:
                say(f"  {account} {algorithm}:", brief(result))

    say("## 4. Role chaining: the pod assumes a second role, then reads the object")
    for account in ("agent-a", "agent-b"):
        results = probe(one[account], "chain", st["chained_arn"], bucket, key)
        say(f"  {account}:", " | then s3:GetObject: ".join(brief(r) for r in results))

    say("## 5. A template with the pod name in the path: two replicas of one deployment")
    for pod in pods_ready("agent-pod"):
        result = probe(pod, "jwt", "https://api.example.com", "RS256")[0]
        say("  replica:", ("sub " + result["claims"]["sub"].replace(pod, "<this pod's name>") + f" | ends with its own pod name: {result['claims']['sub'].endswith(pod)}") if result.get("ok") else brief(result))
        say("  replica s3:GetObject:", brief(probe(pod, "s3get", bucket, key)[0]))

    say("## 6. A wildcard in the policy: allow every service account in the namespace")
    s3.put_bucket_policy(Bucket=bucket, Policy=json.dumps({"Version": "2012-10-17", "Statement": [{
        "Sid": "AnyWorkloadInTheNamespace", "Effect": "Allow", "Principal": "*", "Action": "s3:GetObject", "Resource": f"arn:aws:s3:::{bucket}/*",
        "Condition": {"StringEquals": {"aws:PrincipalAccount": ACCOUNT, "aws:OriginIdentity/Issuer": st["provider_arn"]},
                      "StringLike": {"aws:OriginIdentity/Subject": st["prefix"] + "*"}}}]}))
    time.sleep(15)
    for account, pod in list(one.items()) + [("agent-pod", pods_ready("agent-pod")[0])]:
        say(f"  {account} s3:GetObject:", brief(probe(pod, "s3get", bucket, key)[0]))
    s3.put_bucket_policy(Bucket=bucket, Policy=json.dumps({"Version": "2012-10-17", "Statement": [{
        "Sid": "OnlyAgentA", "Effect": "Allow", "Principal": "*", "Action": "s3:GetObject", "Resource": f"arn:aws:s3:::{bucket}/*",
        "Condition": {"StringEquals": {"aws:PrincipalAccount": ACCOUNT, "aws:OriginIdentity/Subject": st["prefix"] + "agent-a",
                                       "aws:OriginIdentity/Issuer": st["provider_arn"]}}}]}))
    save(tested_at=time.time())
    say("bucket policy put back to agent-a only")


def disable() -> None:
    st = state()
    pod = pods_ready("agent-a")[0]
    say("agent-a before:", brief(probe(pod, "s3get", st["bucket"], "reports/hello.txt")[0]))
    eks.update_pod_identity_association(clusterName=st["cluster"], associationId=st["associations"]["agent-a"],
                                        workloadIdentityConfig={"enabled": False, "templateArn": st["template_arn"], "providerArn": st["provider_arn"]})
    say("workload identity disabled on agent-a's association; the pod is NOT restarted yet")
    time.sleep(30)
    say("agent-a, same pod, 30 s later:", brief(probe(pod, "s3get", st["bucket"], "reports/hello.txt")[0]))
    kubectl("rollout", "restart", "deployment/agent-a", "-n", NAMESPACE)
    kubectl("rollout", "status", "deployment/agent-a", "-n", NAMESPACE, "--timeout=150s", timeout=320)
    time.sleep(10)
    pod = pods_ready("agent-a")[0]
    say("agent-a, new pod: whoami", brief(probe(pod, "whoami")[0]).replace(pod, "<pod name>"), "| s3:GetObject:", brief(probe(pod, "s3get", st["bucket"], "reports/hello.txt")[0]))
    say("agent-a, new pod, JWT-SVID:", brief(probe(pod, "jwt", "https://api.example.com", "RS256")[0]))


def recheck() -> None:
    """After disable: what the association says now, and what a pod created after the change gets."""
    st = state()
    found = eks.describe_pod_identity_association(clusterName=st["cluster"], associationId=st["associations"]["agent-a"])["association"]
    config = found.get("workloadIdentityConfig") or {}
    say("agent-a association now: workloadIdentityConfig", {k: (v if isinstance(v, bool) else str(v).split("/")[-1]) for k, v in config.items()} or "absent")
    say(kubectl("-n", NAMESPACE, "get", "pods", "-l", "app=agent-a", "--no-headers").strip())
    pod = pods_ready("agent-a")[0]
    say("agent-a, pod created after the change: whoami", brief(probe(pod, "whoami")[0]), "| s3:GetObject:", brief(probe(pod, "s3get", st["bucket"], "reports/hello.txt")[0]))
    say("agent-a, pod created after the change, JWT-SVID:", brief(probe(pod, "jwt", "https://api.example.com", "RS256")[0])[:300])


def trail() -> None:
    st = state()
    cloudtrail = session.client("cloudtrail")
    since = datetime.now(timezone.utc) - timedelta(hours=3)
    for event_name in ("IssueWorkloadIdentityContext", "AssumeRole", "GetWebIdentityToken"):
        events = []
        for page in cloudtrail.get_paginator("lookup_events").paginate(LookupAttributes=[{"AttributeKey": "EventName", "AttributeValue": event_name}], StartTime=since):
            events += [json.loads(e["CloudTrailEvent"]) for e in page["Events"]]
        ours = [e for e in events if st["name"] in json.dumps(e)]
        say(f"## {event_name}: {len(ours)} events mention this lab")
        seen = set()
        for e in sorted(ours, key=lambda e: e["eventTime"]):
            identity = e.get("userIdentity", {})
            behalf = identity.get("onBehalfOf")
            line = json.dumps({"type": identity.get("type"), "invokedBy": identity.get("invokedBy"), "onBehalfOf": behalf,
                               "role": (e.get("requestParameters") or {}).get("roleArn", "").split("/")[-1] or None,
                               "errorCode": e.get("errorCode"), "additionalEventData": e.get("additionalEventData")})
            shape = json.dumps({"s": (behalf or {}).get("subject"), "r": (e.get("requestParameters") or {}).get("roleArn"), "e": e.get("errorCode"), "t": identity.get("type")})
            if shape not in seen:
                seen.add(shape)
                say("  ", line[:900])
        if ours and event_name == "AssumeRole":
            sample = next((e for e in ours if (e.get("userIdentity") or {}).get("onBehalfOf")), ours[0])
            say("  top-level keys of one event:", sorted(sample), "| userIdentity keys:", sorted(sample.get("userIdentity", {})), "| requestParameters keys:", sorted(sample.get("requestParameters") or {}))


# ---------------------------------------------------------------- teardown

def attempt(label: str, call, tries: int = 20) -> None:
    last = ""
    for _ in range(tries):
        try:
            call()
            return
        except ClientError as error:
            code = error.response["Error"]["Code"]
            if "NotFound" in code or code in ("NoSuchEntity", "NoSuchBucket", "ResourceNotFoundException", "Gateway.NotAttached"):
                return
            last = problem(error)[:200]
            time.sleep(10)
    print(f"teardown step failed, {label}:", mask(last))


def drop_role(role: str | None) -> None:
    if not role:
        return
    try:
        for p in iam.list_attached_role_policies(RoleName=role)["AttachedPolicies"]:
            iam.detach_role_policy(RoleName=role, PolicyArn=p["PolicyArn"])
        for p in iam.list_role_policies(RoleName=role)["PolicyNames"]:
            iam.delete_role_policy(RoleName=role, PolicyName=p)
        for p in iam.list_instance_profiles_for_role(RoleName=role)["InstanceProfiles"]:
            iam.remove_role_from_instance_profile(InstanceProfileName=p["InstanceProfileName"], RoleName=role)
    except ClientError as error:
        if error.response["Error"]["Code"] != "NoSuchEntity":
            print("role cleanup:", mask(problem(error)))
    attempt(f"role {role}", lambda: iam.delete_role(RoleName=role), 6)


def teardown() -> None:
    st = state()
    if st.get("cluster"):
        for association in (st.get("associations") or {}).values():
            attempt("association", lambda association=association: eks.delete_pod_identity_association(clusterName=st["cluster"], associationId=association), 2)
        attempt("cluster", lambda: eks.delete_cluster(name=st["cluster"]), 3)
        try:
            eks.get_waiter("cluster_deleted").wait(name=st["cluster"], WaiterConfig={"Delay": 20, "MaxAttempts": 90})
        except Exception as error:
            print("waiting for the cluster:", mask(problem(error)))
    if st.get("bucket"):
        def empty() -> None:
            for page in s3.get_paginator("list_objects_v2").paginate(Bucket=st["bucket"]):
                for obj in page.get("Contents", []):
                    s3.delete_object(Bucket=st["bucket"], Key=obj["Key"])
            s3.delete_bucket(Bucket=st["bucket"])
        attempt("bucket", empty, 3)
    for key in ("pod_template_arn", "template_arn"):
        if st.get(key):
            attempt("template", lambda key=key: iam.delete_workload_identity_template(WorkloadIdentityTemplateArn=st[key]), 6)
    if st.get("provider_arn"):
        attempt("provider", lambda: iam.delete_workload_identity_provider(WorkloadIdentityProviderArn=st["provider_arn"]), 6)
    for key in ("chained_role", "shared_role", "node_role", "cluster_role"):
        drop_role(st.get(key))
    if st.get("vpc"):
        for _ in range(30):                          # Auto Mode nodes and their network interfaces go a little after the cluster
            left = ec2.describe_network_interfaces(Filters=[{"Name": "vpc-id", "Values": [st["vpc"]]}])["NetworkInterfaces"]
            if not left:
                break
            time.sleep(10)
        for group in ec2.describe_security_groups(Filters=[{"Name": "vpc-id", "Values": [st["vpc"]]}])["SecurityGroups"]:
            if group["GroupName"] != "default":
                attempt("security group", lambda group=group: ec2.delete_security_group(GroupId=group["GroupId"]), 6)
        for subnet in st.get("subnets", []):
            attempt("subnet", lambda subnet=subnet: ec2.delete_subnet(SubnetId=subnet))
        if st.get("igw"):
            attempt("gateway detach", lambda: ec2.detach_internet_gateway(InternetGatewayId=st["igw"], VpcId=st["vpc"]), 3)
            attempt("gateway", lambda: ec2.delete_internet_gateway(InternetGatewayId=st["igw"]))
        attempt("VPC", lambda: ec2.delete_vpc(VpcId=st["vpc"]))
    left = {
        "clusters": len([c for c in eks.list_clusters()["clusters"] if c.startswith("agent-id-lab-")]),
        "roles": len([r for page in iam.get_paginator("list_roles").paginate() for r in page["Roles"] if r["RoleName"].startswith("agent-id-lab-")]),
        "workload identity providers": json.dumps(iam.list_workload_identity_providers(), default=str).count("workload-identity-provider/agent-id-lab-"),
        "buckets": len([b for b in s3.list_buckets()["Buckets"] if b["Name"].startswith("agent-id-lab-")]),
        "VPCs": len(ec2.describe_vpcs(Filters=[{"Name": "tag:Name", "Values": ["agent-id-lab-*"]}])["Vpcs"]),
        "instances": len([i for r in ec2.describe_instances(Filters=[{"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]},
                                                                      {"Name": "tag:aws:eks:cluster-name", "Values": [st.get("cluster", "-")]}])["Reservations"] for i in r["Instances"]])}
    print("teardown done; what remains:", left)
    if not any(left.values()):
        STATE.unlink(missing_ok=True)


if __name__ == "__main__":
    {"setup": setup, "identities": identities, "podtemplate": podtemplate, "recheck": recheck, "test": test, "disable": disable, "trail": trail, "teardown": teardown}[sys.argv[1]]()
