"""python -m tgwpbr: compare the three designs and lint the policy-based one (and its broken variant)."""
import json
import sys

from .designs import FLOWS, compare, policy_based, policy_based_forward_only
from .lint import lint_gateway


def main() -> int:
    rows = compare()
    print("design                attachments  route tables  policy entries  delivered  symmetric  inspected when required  inspected unnecessarily")
    for r in rows:
        print(f"{r['design']:<22}{r['attachments']:>10}{r['route_tables']:>14}{r['policy_entries']:>16}"
              f"{r['delivered']:>8}/{len(FLOWS)}{r['symmetric']:>8}/{len(FLOWS)}{r['inspected_when_required']:>20}/{r['required']}{r['inspected_unnecessarily']:>22}")
    print()
    for r in rows:
        print(r["design"])
        for f in r["flows"]:
            mark = "inspected" if f["forward"] else "direct"
            wanted = "required" if f["required"] else "not required"
            print(f"  {f['flow']:<48} {mark:<10} ({wanted})  {f['path']}")
    probes = [packet for _, packet, _ in FLOWS]
    print()
    for name, gateway in (("policy-based", policy_based()), ("policy-based, reverse rules missing", policy_based_forward_only())):
        findings = lint_gateway(gateway, probes)
        print(f"lint {name}: {len([f for f in findings if f.severity == 'error'])} errors, {len(findings)} findings")
        for f in findings:
            print(f"  {f.code} {f.severity:<7} {f.where}: {f.message}")
    if "--json" in sys.argv:
        json.dump(rows, open("comparison.json", "w"), indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
