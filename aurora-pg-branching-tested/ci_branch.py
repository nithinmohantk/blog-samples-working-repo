#!/usr/bin/env python3
"""One Aurora PostgreSQL branch per pull request: create (idempotent), wait, print the endpoint; delete on close.

    ci_branch.py create --cluster prod-cluster --name pr-1423 --ttl-hours 8 --max-acu 4
    ci_branch.py delete --cluster prod-cluster --name pr-1423

`create` prints only the endpoint on stdout, so a pipeline can capture it; everything else goes to stderr.
Exit codes: 0 done, 2 the cluster cannot be branched, 3 timed out, 4 quota reached.
"""
from __future__ import annotations

import argparse
import logging
import sys
import time

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

log = logging.getLogger("ci_branch")
BRANCHES_PER_CLUSTER = 50          # preview quota; 10 on the Free Tier
TERMINAL_FAILURES = {"failed", "incompatible-network", "incompatible-parameters"}


def client(region: str | None):
    return boto3.client("rds", region_name=region, config=Config(
        connect_timeout=5, read_timeout=30, retries={"max_attempts": 8, "mode": "adaptive"}))


def find(rds, cluster: str, name: str) -> dict | None:
    try:
        found = rds.describe_branches(DBClusterIdentifier=cluster, BranchName=name).get("Branches", [])
    except ClientError as error:
        if error.response["Error"]["Code"] in ("BranchNotFound", "BranchNotFoundFault"):
            return None
        raise
    return found[0] if found else None


def preflight(rds, cluster: str) -> None:
    info = rds.describe_db_clusters(DBClusterIdentifier=cluster)["DBClusters"][0]
    if info.get("StorageEncryptionType") == "sse-kms" or info.get("KmsKeyId"):
        log.error("%s is encrypted with a KMS key (customer managed or aws/rds). In the preview only clusters on "
                  "the default AWS owned key can be branched.", cluster)
        sys.exit(2)
    if not info["EngineVersion"].split(".")[0].isdigit() or int(info["EngineVersion"].split(".")[0]) < 17:
        log.error("%s runs PostgreSQL %s; branching needs 17 or later.", cluster, info["EngineVersion"])
        sys.exit(2)
    existing = rds.describe_branches(DBClusterIdentifier=cluster).get("Branches", [])
    if len(existing) >= BRANCHES_PER_CLUSTER:
        log.error("%s already has %d branches.", cluster, len(existing))
        sys.exit(4)


def create(rds, args) -> None:
    branch = find(rds, args.cluster, args.name)
    if branch is None:
        preflight(rds, args.cluster)
        try:
            rds.create_branch(BranchName=args.name, SourceDBClusterIdentifier=args.cluster,
                              TtlSeconds=int(args.ttl_hours * 3600),
                              ScalingConfiguration={"MaxCapacity": args.max_acu, "SecondsUntilAutoPause": args.auto_pause},
                              Tags=[{"Key": "created-by", "Value": "ci"}, {"Key": "ref", "Value": args.name}])
            log.info("branch %s requested", args.name)
        except ClientError as error:
            if error.response["Error"]["Code"] != "BranchAlreadyExists":   # a concurrent job won the race
                raise
    else:
        log.info("branch %s already exists (%s); reusing it", args.name, branch.get("Status"))
    deadline = time.monotonic() + args.timeout
    while time.monotonic() < deadline:
        branch = find(rds, args.cluster, args.name) or {}
        status = branch.get("Status", "absent")
        if status == "available" and branch.get("Endpoint"):
            log.info("branch %s available, expires %s", args.name, branch.get("BranchExpiryTime"))
            print(branch["Endpoint"])
            return
        if status in TERMINAL_FAILURES:
            log.error("branch %s ended in status %s", args.name, status)
            sys.exit(2)
        time.sleep(5)
    log.error("branch %s not available after %d s", args.name, args.timeout)
    sys.exit(3)


def delete(rds, args) -> None:
    try:
        rds.delete_branch(BranchName=args.name, DBClusterIdentifier=args.cluster)
    except ClientError as error:
        if error.response["Error"]["Code"] in ("BranchNotFound", "BranchNotFoundFault"):
            log.info("branch %s is already gone", args.name)
            return
        raise
    deadline = time.monotonic() + args.timeout
    while time.monotonic() < deadline:
        if find(rds, args.cluster, args.name) is None:
            log.info("branch %s deleted", args.name)
            return
        time.sleep(5)
    log.error("branch %s still present after %d s", args.name, args.timeout)
    sys.exit(3)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("create", "delete"))
    parser.add_argument("--cluster", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--region")
    parser.add_argument("--ttl-hours", type=float, default=8, help="1 to 2160; the branch is deleted when it ends")
    parser.add_argument("--max-acu", type=float, default=4, help="1 to 64")
    parser.add_argument("--auto-pause", type=int, default=300, help="idle seconds before the branch pauses")
    parser.add_argument("--timeout", type=int, default=600)
    args = parser.parse_args()
    if not 1 <= args.ttl_hours <= 2160:
        parser.error("--ttl-hours must be between 1 and 2160")
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(asctime)s %(message)s")
    rds = client(args.region)
    (create if args.action == "create" else delete)(rds, args)


if __name__ == "__main__":
    main()
