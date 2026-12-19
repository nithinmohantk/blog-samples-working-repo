# Policy-based routing on AWS Transit Gateway: selective inspection

Sample for the article [Policy-Based Routing on AWS Transit Gateway: Selective Inspection Without Extra VPCs](https://www.dataa.dev/2026/08/04/policy-based-routing-aws-transit-gateway-selective-inspection-without-extra-vpcs/).

**No AWS account is used and no transit gateway is created.** The sample is an offline model of the documented
evaluation rules plus a boto3 applier that is checked against the EC2 API definition with botocore's Stubber.

| Path | Purpose |
|---|---|
| `tgwpbr/model.py` | Policy tables, route tables, attachments and a path tracer (system entries first, lowest rule number wins, implicit deny, longest-prefix route lookup) |
| `tgwpbr/designs.py` | The scenario in three designs (policy-based, inspect everything, split VPCs) and eight test flows |
| `tgwpbr/lint.py` | Design checks: shadowed rules, missing catch-all, ports without TCP or UDP, quotas, VPN and Connect attachments, asymmetric inspection |
| `tgwpbr/apply.py` | Creates a policy table and swaps an attachment from a route table to it, restoring the route table on failure |
| `tests/` | 29 tests: 22 on the model and linter, 7 on the applier |

## Run

```bash
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 -m tgwpbr          # comparison table, per-flow paths and lint output
```

## Results

Python 3.13.18, boto3 and botocore 1.43.62 (released 31 July 2026), run on GitHub Actions on 19 December 2026:
https://github.com/nithinmohantk/blog-samples-working-repo/actions/runs/50553513848 (29 passed).

| Design | Attachments | Policy entries | Required flows inspected | Other flows inspected | Symmetric |
|---|---|---|---|---|---|
| Policy-based routing | 3 | 6 | 4 of 4 | 0 of 4 | 8 of 8 |
| Inspect everything | 3 | 0 | 4 of 4 | 4 of 4 | 8 of 8 |
| Split VPCs | 5 | 0 | 4 of 4 | 1 of 4 | 8 of 8 |

With the reverse rules removed from spoke B, the linter reports four `PBR072` asymmetric-inspection errors.

## Limits

The model follows the launch documentation; it does not prove how the service behaves. Appliance mode, IPv6 on a
real gateway, Direct Connect, VPN and Cloud WAN attachments, the length of the cutover gap and throughput are not
covered. The Stubber confirms that requests and responses fit the API definition of the pinned release, nothing more.
