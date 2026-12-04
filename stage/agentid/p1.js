(()=>{const G=window.G,P=window.PARTS=[];
const FOLDER='iam-agent-workload-identity-eks-tested';
const IM=(k,alt,cap)=>'<!-- wp:image {"sizeSlug":"full","linkDestination":"none"} -->\n<figure class="wp-block-image size-full"><img src="IMG'+k+'_URL" alt="'+alt+'"/><figcaption class="wp-element-caption">'+cap+'</figcaption></figure>\n<!-- /wp:image -->';
const A=(u,t)=>'<a href="'+u+'" target="_blank" rel="noopener">'+t+'</a>';
const c=t=>'<code>'+t+'</code>';
const IAM='https://docs.aws.amazon.com/IAM/latest/UserGuide/';
const EKS='https://docs.aws.amazon.com/eks/latest/userguide/pod-identity-workload-identity.html';
P.push(G.p('On 1 December 2026 AWS announced a preview of '+A('https://aws.amazon.com/about-aws/whats-new/2026/12/aws-iam-agent-workload-identity/','agent and workload identity in IAM')+', with '+A('https://aws.amazon.com/about-aws/whats-new/2026/12/eks-supports-iam-for-agents-preview/','Amazon EKS support')+' on the same day. Until now, what AWS knew about a pod was the IAM role it had assumed. Ten agents sharing a role were one principal in every policy and one name in every audit record, so teams that needed to tell them apart created a role per workload. The preview adds a second fact to the session: a SPIFFE identifier that IAM issues to the workload after EKS has attested which pod is asking. The role still decides what the session may do. The identifier says which workload is doing it.'));
P.push(G.p('I ran it on an EKS Auto Mode cluster in Ireland with four workloads on one IAM role. A bucket policy that named one workload let that workload read and refused the other three, although all four had the same role. The identity survived a role assumption. A custom template gave each replica of a deployment its own identifier. CloudTrail named the workload on every STS call. The preview has no notion of a sub-agent, and the last third of this article covers what you can build in its place.'));
P.push(IM(1,'IAM agent and workload identity on Amazon EKS tested in eu-west-1: four workloads on one role, access decided by SPIFFE identity, role chaining, per-pod identity and CloudTrail records','One cluster, one morning, eu-west-1, 4 December 2026.'));

P.push(G.h2('Test Setup'));
P.push(G.p('One script, run in steps from AWS CloudShell in eu-west-1 with boto3 1.44.18. It creates a VPC, an EKS Auto Mode cluster (Kubernetes 1.37, active 526 seconds after the create call), a workload identity provider, two templates, two IAM roles, a bucket with one object, and four deployments in a namespace called '+c('agents')+'. Each pod runs a Python 3.13 image with boto3 and a small probe script that the lab calls through '+c('kubectl exec')+'.'));
P.push(G.table(['Service account','Pod Identity association','Purpose'],[
[c('agent-a'),'Shared role, workload identity on, default EKS template','The workload the bucket policy names'],
[c('agent-b'),'Shared role, workload identity on, default EKS template','Same role, different identity'],
[c('agent-pod')+' (2 replicas)','Shared role, workload identity on, custom template ending in the pod name','One identity per pod'],
[c('agent-plain'),'Shared role, no workload identity','Pod Identity as it worked before the preview']]));
P.push(G.p('The shared role has no S3 permissions. Its only policy allows the calls a workload needs for its own external credentials, plus '+c('sts:AssumeRole')+' on a second role used for the chaining test. Whatever S3 access a pod gets in this test comes from the bucket policy.'));

P.push(G.h2('Provider, Template and Association'));
P.push(G.p('Three objects sit between a pod and its identifier. A '+A(IAM+'workload-identity-getting-started.html','workload identity provider')+' owns a trust domain and the signing keys. A template holds a path pattern, built from facts the compute service attests, and an attestation policy that says who may ask for an identity from it. The Pod Identity association then points at both.'));
P.push(G.p('Creating the provider with the SPIFFE scheme and account scope returned the trust domain '+c('111122223333.aws.internal')+' (the account ID followed by a fixed suffix), two JWT signers, RS256 and ES384, and no X.509 signer. The template came from the EKS template definition that AWS publishes, and its path pattern is '+c('{aws:RequestedRegion}/eks/{ClusterName}/ns/{Namespace}/sa/{ServiceAccount}')+'. The association carries the new block:'));
P.push(G.code('python',`eks.create_pod_identity_association(
    clusterName=name, namespace="agents", serviceAccount="agent-a", roleArn=shared_role_arn,
    workloadIdentityConfig={"enabled": True, "templateArn": template_arn, "providerArn": provider_arn},
)`));
P.push(G.p('Two IAM changes go with it, both from the '+A(EKS,'EKS User Guide')+'. The role trust policy for '+c('pods.eks.amazonaws.com')+' needs '+c('sts:SetContext')+' next to '+c('sts:AssumeRole')+' and '+c('sts:TagSession')+', and the node role needs '+c('sts:GetTrustBundles')+'. On Auto Mode there was nothing to install: the node that Auto Mode started ran a recent enough image, and the five pods were ready 58 seconds after the manifest was applied. Outside Auto Mode the guide asks for version v1.5.0-eksbuild.3 or later of the Pod Identity agent add-on.'));
P.push(G.p('The attestation policy that the EKS definition generated is worth reading before production use. It allows the principal '+c('pods.eks.amazonaws.com')+' to call '+c('sts:IssueWorkloadIdentityContext')+' with one condition, '+c('aws:SourceAccount')+' equal to my account. Nothing in it names the cluster. Any cluster in the account whose administrator can create an association with this template gets identities from it, and only the cluster name inside the path tells them apart. The cluster ARN is an attested fact that an attestation policy can test, so a stricter policy can admit one cluster only; the IAM guide has a page on admitting specific clusters or namespaces.'));
P.push(G.mer(G.MS+`
sequenceDiagram
    participant P as Pod (agent-a)
    participant E as EKS Pod Identity
    participant S as AWS STS
    participant B as Amazon S3
    P->>E: Credential request with service account token
    E->>S: IssueWorkloadIdentityContext with attested facts
    S-->>E: Subject and issuer for this pod
    E->>S: AssumeRole on the shared role with that context
    S-->>E: Role session that carries the identity
    E-->>P: Temporary credentials
    P->>B: GetObject
    Note over B: Bucket policy tests subject and issuer
    B-->>P: Object, or AccessDenied
`));

P.push(G.h2('Role Session with an Identity'));
P.push(G.p('From inside the pods, '+c('GetCallerIdentity')+' shows no sign of the new identity. All three single-replica workloads report the same role, and their ARNs differ only in the session name that Pod Identity generates:'));
P.push(G.code('text',`agent-a:     arn:aws:sts::111122223333:assumed-role/agent-id-lab-shared/eks-agent-id-l-agent-a-7f-35b6d763-...
agent-b:     arn:aws:sts::111122223333:assumed-role/agent-id-lab-shared/eks-agent-id-l-agent-b-7c-1c5bd491-...
agent-plain: arn:aws:sts::111122223333:assumed-role/agent-id-lab-shared/eks-agent-id-l-agent-plai-56b1b42c-...`));
P.push(G.p('The identifier travels as session context, which is why it appears in policy condition keys and in CloudTrail and nowhere in the principal ARN. The IAM guide puts it plainly: the identity is not an IAM principal, and you name it in the '+c('Condition')+' element, never in '+c('Principal')+'.'));

P.push(G.h2('Resource Policy by Workload Identity'));
P.push(G.p('The bucket policy allows '+c('s3:GetObject')+' to any principal in the account whose session carries agent-a\'s subject and my provider as the issuer. The '+A(IAM+'workload-identity-control-access.html','guide')+' asks for both keys in every resource policy, because a subject is unique only within its provider, and for string operators on both, although the issuer is an ARN.'));
P.push(G.code('json',`{
  "Version": "2012-10-17",
  "Statement": [{
    "Sid": "OnlyAgentA",
    "Effect": "Allow",
    "Principal": "*",
    "Action": "s3:GetObject",
    "Resource": "arn:aws:s3:::amzn-s3-demo-bucket/*",
    "Condition": {
      "StringEquals": {
        "aws:PrincipalAccount": "111122223333",
        "aws:OriginIdentity/Subject": "spiffe://111122223333.aws.internal/eu-west-1/eks/agent-id-lab/ns/agents/sa/agent-a",
        "aws:OriginIdentity/Issuer": "arn:aws:iam::111122223333:workload-identity-provider/agent-id-lab"
      }
    }
  }]
}`));
P.push(G.table(['Workload','Policy names agent-a exactly','Policy uses StringLike on <code>.../ns/agents/sa/*</code>'],[
[c('agent-a'),'Read the object','Read the object'],
[c('agent-b'),'AccessDenied','Read the object'],
[c('agent-pod')+' (either replica)','AccessDenied','Read the object'],
[c('agent-plain'),'AccessDenied','AccessDenied']]));
P.push(G.p('The wildcard column took effect within the 15 seconds the script waits after changing a bucket policy. The pod without a workload identity stayed locked out under both policies, which is the behaviour you want from a condition on a key that is absent from its session.'));
P.push(G.callout('warning','UNCHANGED ACCESS DENIED MESSAGE','The error that agent-b received reads "is not authorized to perform: s3:GetObject on resource ... because no identity-based policy allows the s3:GetObject action". It names the role session and says nothing about a workload identity or a failed condition. Someone debugging this from the application log will look at the role first. CloudTrail is where the subject is visible.'));

P.push(G.h2('JWT-SVID for External Services'));
P.push(G.p('The same identity can be handed to something outside AWS. A workload calls '+c('sts:GetWebIdentityToken')+' with the token type '+c('JWT_SVID')+' and receives a signed token whose subject is its SPIFFE ID. The probe requests one, fetches the provider\'s published keys from the issuer\'s OpenID configuration, and verifies signature, audience and issuer inside the pod. The token is never printed.'));
P.push(G.code('python',`token = sts.get_web_identity_token(TokenType="JWT_SVID", Audience=[audience], SigningAlgorithm=algorithm,
                                   DurationSeconds=300)["WebIdentityToken"]
header = jwt.get_unverified_header(token)
issuer = jwt.decode(token, options={"verify_signature": False})["iss"]
discovery = json.load(urllib.request.urlopen(issuer + "/.well-known/openid-configuration", timeout=15))
key = jwt.PyJWKClient(discovery["jwks_uri"]).get_signing_key_from_jwt(token)
claims = jwt.decode(token, key.key, algorithms=[header["alg"]], audience=audience, issuer=issuer)  # raises on any mismatch`));
P.push(G.table(['Workload','Algorithm','Result'],[
[c('agent-a'),'RS256','Verified; 828 characters; subject ends '+c('/sa/agent-a')],
[c('agent-a'),'ES384','Verified; 614 characters; same subject'],
[c('agent-b'),'RS256','Verified; subject ends '+c('/sa/agent-b')],
[c('agent-plain'),'RS256','AccessDenied on '+c('sts:GetWebIdentityToken')]]));
P.push(G.p('Each token carried six claims: '+c('sub')+', '+c('aud')+', '+c('iss')+', '+c('iat')+', '+c('exp')+' and '+c('jti')+', with the 300-second lifetime I asked for. The issuer is an HTTPS address under '+c('workloads.tokens.sts.global.api.aws')+' that is specific to the provider. There are no claims for the namespace, pod or role: a relying party gets the subject string and has to parse the path if it wants the parts. The denial for agent-plain comes from my role policy, which allows the call only where '+c('aws:OriginIdentity/Subject')+' matches the cluster\'s prefix, as the EKS guide recommends.'));

P.push(G.h2('Role Chaining'));
P.push(G.p('Agents commonly assume a second role for a task. The probe has each pod assume a role named '+c('chained')+', which trusts the shared role, and read the object with the new credentials. agent-a read it. agent-b assumed the role and was refused. The bucket policy saw agent-a\'s subject on a session of a different role, which matches the '+A(IAM+'workload-identity-control-access.html','documented rule')+': the identity stays on the session when the workload assumes another role in the same account or the same organization, and STS drops it when the role is in a different organization.'));
P.push(G.p('This has a design consequence. A resource policy written against a subject follows the workload through every role it can assume inside the organization. That is the point of the feature, and it also means a broad '+c('sts:AssumeRole')+' permission no longer changes who the caller is in those policies.'));

P.push(G.h2('Per-Pod Identity from a Custom Template'));
P.push(G.p('The second template adds the pod name to the path: '+c('.../sa/{ServiceAccount}/pod/{PodName}')+'. With it, the two replicas of '+c('agent-pod')+' received different subjects, each ending in its own pod name, from one service account, one association and one role. The exact-match bucket policy refused both, and the namespace wildcard admitted both.'));
P.push(G.p('One detail cost me a run. '+c('get_workload_identity_template_attestation_policy')+' in boto3 1.44.18 returns the policy as a parsed document, while '+c('create_workload_identity_template')+' accepts '+c('AttestationPolicy')+' only as a JSON string, so copying one template\'s policy into another needs a '+c('json.dumps')+' in between.'));
P.push(G.p('A subject that contains a pod name changes at every rollout. Policies should match such identities by prefix, and the EKS guide warns that policies naming a pod exactly stop matching after a replacement. The pod UID and node name are available as path facts too. The container image is not an attested fact, so an identity cannot be tied to an image digest.'));

P.push(G.h2('Sub-Agent Identity'));
P.push(G.p('I set out to give a sub-agent its own identity derived from its parent\'s. The preview has no way to express that. A workload cannot mint a child identifier, narrow its own, or record that it acts for another workload. Every identity comes from a template evaluated against facts that the compute service attests, so a sub-agent is identified by where it runs. In the announcement and in the pages I read there is no delegation chain and no "on behalf of a user" for a workload identity; the '+c('onBehalfOf')+' block in CloudTrail has one level, the workload itself.'));
P.push(G.p('Three patterns are available with what exists today:'));
P.push(G.ul([
'<strong>A sub-agent in its own pod.</strong> Give it a service account, or use the per-pod template. It gets a distinct subject and distinct audit records. The parent relationship is yours to encode, for example in the namespace or service account name, because the path is the only place it can live.',
'<strong>A sub-agent as a thread or process inside the parent\'s pod.</strong> It shares the pod\'s credentials and is the parent to AWS. Nothing in the preview separates them.',
'<strong>A parent that narrows a sub-agent by role.</strong> The parent assumes a smaller role and passes those credentials on. Permissions shrink, but the subject stays the parent\'s, as the chaining test showed.']));
P.push(G.p('For agent platforms where one process plans and several short-lived workers act, the first pattern with a path convention such as '+c('ns/&lt;team&gt;/sa/&lt;agent&gt;-worker')+' and a '+c('StringLike')+' condition is the closest fit. Amazon Bedrock AgentCore Runtime and Gateway are the other supported hosts, and I did not test them.'));

P.push(G.h2('Identity Removal on a Running Workload'));
P.push(G.p('Setting '+c('enabled')+' to '+c('false')+' on agent-a\'s association is the off switch, and it does not act on running pods. Thirty seconds after the change, the existing pod still read the object. A pod created after the change assumed the same role, was refused by the bucket, and was refused a JWT-SVID. The guide says identity is applied when a pod is created, and the '+c('IssueWorkloadIdentityContext')+' record for each pod asks for a session of 21,600 seconds, so a pod that is left alone holds an identity-bearing session for some time.'));
P.push(G.callout('warning','NO IMMEDIATE REVOCATION','Disabling workload identity on an association stops new pods from getting one. A running pod keeps its identity until it is replaced. To cut off a workload now, delete its pods, or change the resource policies that name it. I did not measure how long an untouched pod would keep the identity.'));

P.push(G.h2('CloudTrail Records'));
P.push(G.p('The STS events were in CloudTrail event history within five minutes. Three event types matter.'));
P.push(G.table(['Event','Count','Content'],[
[c('IssueWorkloadIdentityContext'),'4','Called by '+c('pods.eks.amazonaws.com')+' once per pod with an identity. Request parameters hold the attested facts (cluster name and ARN, namespace, service account, pod name, pod UID, node name), the template ARN, the target role and the session duration.'],
[c('AssumeRole'),'31 for the whole lab','For pods with an identity, '+c('userIdentity.onBehalfOf')+' holds '+c('subject')+', '+c('issuer')+', '+c('workloadIdentityTemplateArn')+' and '+c('subjectType')+' "workload". The chained assumption carries the same block, with the role session as the caller.'],
[c('GetWebIdentityToken'),'7','Carries '+c('onBehalfOf')+' for agent-a and agent-b. The refused call from agent-plain is recorded with '+c('AccessDenied')+' and no '+c('onBehalfOf')+'.']]));
P.push(G.code('json',`"userIdentity": {
  "type": "AssumedRole",
  "invokedBy": "pods.eks.amazonaws.com",
  "onBehalfOf": {
    "subject": "spiffe://111122223333.aws.internal/eu-west-1/eks/agent-id-lab/ns/agents/sa/agent-a",
    "issuer": "arn:aws:iam::111122223333:workload-identity-provider/agent-id-lab",
    "workloadIdentityTemplateArn": "arn:aws:iam::111122223333:workload-identity-template/agent-id-lab-sa",
    "subjectType": "workload"
  }
}`));
P.push(G.p('The block above is assembled from the fields the lab printed, with the account ID replaced and the lab\'s name suffix removed. Because the per-pod identity puts the pod name in the subject, an auditor can go from an API call to a pod, and from the issue event to its UID and node, without joining against Kubernetes audit logs. S3 object reads are data events, which my account does not record, so I did not confirm that the block appears on the '+c('GetObject')+' records themselves.'));

P.push(G.h2('Design Guidance'));
P.push(G.mer(G.MF+`
flowchart TD
    A["Workload needs access<br>to an AWS resource"] --> B{"Does the resource support<br>resource-based policies?"}
    B -->|Yes| C["Keep a shared role per trust tier;<br>name subject and issuer<br>in the resource policy"]
    B -->|No| D["Keep a dedicated role,<br>or condition identity policies<br>on the subject"]
    C --> E{"Replicas need<br>separate audit trails?"}
    D --> E
    E -->|Yes| F["Custom template with pod name;<br>match by prefix"]
    E -->|No| G["Default template:<br>one identity per service account"]
    F --> H["Pin the attestation policy<br>to the cluster ARN"]
    G --> H
    classDef compute fill:#FFF3E0,stroke:#FF9900,stroke-width:2px,color:#232F3E
    classDef db fill:#EBF8FF,stroke:#0073BB,stroke-width:2px,color:#004C74
    classDef store fill:#F0FFF4,stroke:#1D8102,stroke-width:2px,color:#145202
    classDef mesh fill:#F3E8FF,stroke:#7C3AED,stroke-width:2px,color:#4C1D95
    class A,B,E compute
    class C,D db
    class F,G store
    class H mesh
`));
P.push(G.ul([
'<strong>Path design is the access model.</strong> Region, cluster, namespace and service account become the hierarchy that every '+c('StringLike')+' condition matches against. Namespaces and service account names now carry security meaning, so who may create them matters more than before.',
'<strong>One service account per workload.</strong> The default template stops at the service account. Two deployments sharing one are one identity.',
'<strong>Subject and issuer together, with an account or organization key.</strong> A policy with '+c('"Principal": "*"')+' and only a subject condition trusts any provider that can produce that string.',
'<strong>Role count can fall, policy count rises.</strong> The shared role in this test had no data permissions at all. The access decisions moved into resource policies, which need the same review and testing that role policies had.',
'<strong>Plan removal around pod lifetime.</strong> Offboarding a workload means deleting its pods and its association, and removing its subject from resource policies.']));

P.push(G.h2('Recommendation'));
P.push(G.p('Try it now on a non-production cluster if you run many agents or services on shared roles and your audit findings say "which pod did this?". The model is small, the EKS setup is one block on an association, and the CloudTrail records alone justify the effort. Hold production use for general availability: this is a preview, the API shapes can change, and immediate revocation and sub-agent delegation are absent. Design the namespace and service account naming you would want as an identity path now, because that part will carry over.'));

P.push('<!-- wp:paragraph -->\n<p><em>A note on testing: I ran one script from AWS CloudShell in eu-west-1 on 4 December 2026, with boto3 1.44.18, against an EKS Auto Mode cluster on Kubernetes 1.37 with one node. Every result is from a single run. The first setup run stopped at the attestation policy type difference described above, and I resumed it from that step. My first reading after disabling workload identity came from the old pod while it was terminating, because the script picked it by mistake; I corrected the script and the result reported here is from a pod created after the change. I did not test X.509-SVIDs (they need AWS Private CA), mutual TLS between workloads, Amazon Bedrock AgentCore, organization-scoped providers, role assumption across accounts or organizations, identity-based policies conditioned on the subject, S3 data events in CloudTrail, the Pod Identity agent add-on on self-managed nodes, or how long a running pod keeps an identity after it is disabled. The account ID, bucket name and lab name suffix are replaced in everything shown. The cluster, VPC, roles, provider, templates and bucket were deleted afterwards.</em></p>\n<!-- /wp:paragraph -->');
P.push('<!-- wp:html -->\n<div class="callout callout-tip sample-code-link" style="background: #e8f5e9; border-left: 4px solid #4caf50; padding: 16px 20px; margin: 20px 0; border-radius: 4px;"><div style="display: flex; align-items: start;"><span style="font-size: 24px; margin-right: 12px;">💡</span><div><strong style="color: #388e3c; display: block; margin-bottom: 8px;">GET THE CODE</strong><p style="margin: 0; color: #333;">The complete sample for this article is on GitHub: <a href="https://github.com/nithinmohantk/blog-samples-working-repo/tree/main/'+FOLDER+'" target="_blank" rel="noopener">nithinmohantk/blog-samples-working-repo/'+FOLDER+'</a>. Clone it with <code>git clone https://github.com/nithinmohantk/blog-samples-working-repo.git</code> and open the <code>'+FOLDER+'</code> folder. Its README says how to run it and what has been verified.</p></div></div></div>\n<!-- /wp:html -->');
P.push(G.h2('References &amp; Further Reading'));
P.push(G.box([
G.ref('https://aws.amazon.com/about-aws/whats-new/2026/12/aws-iam-agent-workload-identity/','AWS IAM announces support for agent and workload identity (preview)','The AWS announcement, 1 December 2026'),
G.ref('https://aws.amazon.com/about-aws/whats-new/2026/12/eks-supports-iam-for-agents-preview/','Amazon EKS announces support for agent and workload identity (Preview)','The EKS announcement, with Regions and pricing'),
G.ref(EKS,'Give agents and workloads in EKS a verifiable identity','EKS User Guide: prerequisites, trust policy, attested facts and limits'),
G.ref(IAM+'workload-identity-getting-started.html','Getting started with agent and workload identity','IAM User Guide: providers and templates'),
G.ref(IAM+'workload-identity-control-access.html','Control access with agent and workload identity','IAM User Guide: condition keys, subject with issuer, and role chaining'),
G.ref('https://github.com/nithinmohantk/blog-samples-working-repo/tree/main/'+FOLDER,'Sample code for this article','The lab script and its recorded output')]));
window.HTML=P.join('\n\n');
})();
