# EBS Adaptive Volumes: gp3a cost model and a live conversion

Sample for the article [EBS Adaptive Volumes: When gp3a Is Cheaper Than gp3 and When It Is Not](https://www.dataa.dev/2026/12/02/ebs-adaptive-volumes-gp3a-cost-model-live-conversion/).

## The cost model

`cost.py` needs nothing but Python 3.10 or later.

```bash
python3 cost.py                      # the break-even table
python3 cost.py 1000 400             # 1,000 GB provisioned, 400 GB of data, gp3 baseline performance
python3 cost.py 1000 400 6000 250    # the same with 6,000 IOPS and 250 MB/s
pip install pytest && pytest -q      # eight tests, one of them the gp3a example on the AWS pricing page
```

The rates in `RATES` are the ones in the worked examples on the Amazon EBS pricing page on 2 December 2026. That page names no Region for them. Put in your Region's rates before you rely on a result.

## The conversion lab

`lab.py` runs from AWS CloudShell and needs a boto3 that knows `TrimOnAttach` (1.44.17 was used).

```bash
pip install -q -U boto3
python3 lab.py run        # about 8 minutes; removes what it created when it ends
python3 lab.py probe      # under a minute, no instance
python3 lab.py metric     # an hour or two later: the hourly VolumeConsumedBytes readings of the lab volumes
python3 lab.py teardown   # only needed if a run was interrupted
```

What `run` does:

1. Creates gp3a volumes with no performance given, with 500 IOPS, and with 100 MiB/s, and prints what each one really got.
2. Creates a 100 GiB gp3 volume and a `c7i.large` with Amazon Linux 2023. The instance makes an XFS file system, writes 20 GiB of random data, deletes 15 GiB, tries `fstrim`, and starts a small writer.
3. Calls `ModifyVolume` to change the type to gp3a, times it, and prints `TrimOnAttach` and `TrimState`. The instance tries `fstrim` again.
4. Unmounts, detaches and attaches the volume. The instance mounts it, prints the discard granularity and runs `fstrim`.
5. Asks for further changes straight away and prints whether they are accepted.
6. Deletes the instance, the volumes, the security group and, if it made one, the VPC.

`probe` converts an empty, unattached gp3 volume to gp3a with 1,000 IOPS in the same call, then asks to go back to gp3.

The instance has no key pair, no SSH, no IAM role and no route to the internet. It reports through the EC2 serial console and moves from step to step when the script changes an instance tag, which it reads from the instance metadata service.

It costs little to run: one `c7i.large` for eight minutes and a few 100 GiB volumes for the same time.

## What has been verified

`examples/run-2026-12-02.txt` is the output of the second run and of the probe in eu-west-1 on 2 December 2026, with the lines from the first run that differ. It ends with the hourly `VolumeConsumedBytes` readings for the lab volumes: 20.07 GiB before the trim and 5.06 GiB in the hour after it. `cost.py` passes its tests.

Not verified: any Region's real rate table, a bill (nothing ran long enough to appear on one), io2a, volumes larger than 100 GiB, how long the optimizing state lasts as data grows, whether an instance stop and start enables TRIM the way a detach does, ext4 and Windows guests, boot volumes, snapshots of trimmed volumes, and Compute Optimizer recommendations. There is no CI for the lab because it needs an AWS account.
