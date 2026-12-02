# EBS multi-AZ volumes: write latency and failover

Sample for the article [EBS Multi-AZ Volumes: What Synchronous Replication Costs in Write Latency](https://www.dataa.dev/2026/12/02/ebs-multi-az-volumes-write-latency-failover-tested/).

One script, `lab.py`, run from AWS CloudShell.

```bash
pip install -q -U boto3
python3 lab.py run        # about 20 minutes; removes what it created when it ends
python3 lab.py teardown   # only needed if a run was interrupted
```

What a run does:

1. Creates four 100 GiB volumes in one Availability Zone: gp3 and io2, each as a single-AZ and as a multi-AZ volume with its standby in a second zone. All four have 3,000 IOPS.
2. Launches two `c7i.large` instances, one in each zone, and attaches all four volumes to the first and the multi-AZ gp3 volume to both.
3. On the first instance, measures the round trip to the second with `ping`, then runs `fio` on each volume: 4 KiB and 16 KiB writes and 4 KiB reads at queue depth 1, and 4 KiB writes at queue depth 16.
4. Starts a writer that sends one 4 KiB record after another to the multi-AZ gp3 volume, each acknowledged before the next. The second instance polls the same volume for readability.
5. Calls `FailoverVolumes`, waits, and calls it again to go back, recording when writes stopped, when the other side could read, and which record was last on the volume.
6. Deletes the instances, the volumes, the security group and, if it made one, the VPC.

The instances report through the EC2 serial console, so the script needs no key pair, no SSH and no IAM role. The security group lets the two instances reach each other and nothing in from outside. If the Region has no default VPC the script makes a small one and removes it.

It costs money to run: two instances and four volumes, two of them io2, for about twenty minutes.

## What has been verified

`examples/run-2026-12-02.txt` is the output of one run in eu-west-1 on 2 December 2026, with volume IDs masked and repeated lines shortened. Not verified: any other pair of zones or Region, larger volumes or higher IOPS, io2 failover, a failover during a real zone impairment, instance-level failover of several volumes, boot volumes, and file systems (the test writes to the raw device). There is no CI for this sample because it needs an AWS account.
