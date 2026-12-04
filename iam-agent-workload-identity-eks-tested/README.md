# IAM agent and workload identity on Amazon EKS, tested

Sample for the article **IAM Agent and Workload Identity on EKS: One Identity per Agent, Tested** on [dataa.dev](https://www.dataa.dev/).

`lab.py` builds a small lab for the IAM agent and workload identity preview (announced 1 December 2026): one EKS Auto Mode
cluster, one IAM role shared by four workloads, and a bucket whose policy names a single workload by its SPIFFE identifier.

## What it creates

- A VPC (10.78.0.0/16) with two public subnets, and an EKS Auto Mode cluster
- A workload identity provider (SPIFFE scheme, account scope) and two templates: the EKS default (one identity per
  service account) and a custom one that ends in the pod name
- Two IAM roles for the workloads (`-shared`, with no S3 permissions, and `-chained`), plus the cluster and node roles
- A bucket with one object and a bucket policy conditioned on `aws:OriginIdentity/Subject` and `aws:OriginIdentity/Issuer`
- Namespace `agents` with four deployments: `agent-a`, `agent-b`, `agent-pod` (2 replicas) and `agent-plain` (Pod Identity
  without workload identity)

This costs money while it runs (an EKS cluster and one node). My run lasted about 25 minutes. Run `teardown` when you finish.

## Running it

From AWS CloudShell, or any shell with `kubectl`, Python 3.11+ and credentials that may create IAM roles, EKS clusters,
VPCs and S3 buckets:

```
pip install -q -U boto3            # the workload identity APIs need a recent boto3; I used 1.44.18
python3 lab.py setup               # about 10 minutes, most of it the cluster
python3 lab.py test                # whoami, S3 by identity, JWT-SVID, role chaining, per-pod identity, wildcard policy
python3 lab.py disable             # turn workload identity off for agent-a, check the running pod, restart it
python3 lab.py recheck             # what a pod created after the change gets
python3 lab.py trail               # CloudTrail: IssueWorkloadIdentityContext, AssumeRole, GetWebIdentityToken
python3 lab.py teardown            # deletes everything and prints what remains
```

`identities` and `podtemplate` are the two halves of `setup` after the cluster exists; they are there so a run that stops
part-way can be resumed. State is kept in `agent-identity-state.json` next to the script.

The JWT-SVID test verifies each token inside the pod against the provider's published keys and prints only its claims and
its length. The token itself is never printed.

## What was verified

One run in eu-west-1 on 4 December 2026; the output is in `examples/run-2026-12-04.txt`.

- Four workloads on one role; only the workload named in the bucket policy could read the object
- The identity stayed on the session after `AssumeRole` into a second role in the same account
- JWT-SVIDs signed with RS256 and ES384 verified; a pod without a workload identity was refused one
- Two replicas received different identifiers from the pod-name template
- Disabling workload identity did not affect the running pod; a pod created afterwards had no identity
- CloudTrail `userIdentity.onBehalfOf` named the workload on `AssumeRole` and `GetWebIdentityToken`

## What was not verified

X.509-SVIDs (they need AWS Private CA), mutual TLS between workloads, Amazon Bedrock AgentCore, organization-scoped
providers, cross-account and cross-organization role assumption, identity-based policies conditioned on the subject,
S3 data events in CloudTrail, self-managed nodes with the Pod Identity agent add-on, and how long a running pod keeps
its identity after it is disabled. The preview has no sub-agent or delegation feature to test.

Two things changed during the run and are in the script as it stands: the attestation policy is returned as a parsed
document but must be passed back as a JSON string, and pods that are being deleted are skipped when choosing a pod to test.
The feature is a preview; API shapes may change.
