"""gp3 against gp3a: a monthly cost model with the missing baseline priced in.

    python3 cost.py                      # the break-even table used in the article
    python3 cost.py 1000 400             # one volume: 1,000 GB provisioned, 400 GB used, gp3 baseline performance
    python3 cost.py 1000 400 6000 250    # the same with 6,000 IOPS and 250 MB/s

Rates are the ones in the worked examples on the Amazon EBS pricing page on 2 December 2026. The page names no
Region for them, so put your Region's rates in RATES before trusting a result.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class Rates:
    gb_month: float = 0.08            # gp3, and gp3a for the first 500 GB of data on a volume
    gb_month_over_tier: float = 0.06  # gp3a, data above 500 GB on a volume
    tier_gb: float = 500.0
    iops_month: float = 0.005
    mbps_month: float = 0.06
    gp3_free_iops: int = 3000
    gp3_free_mbps: int = 125
    gp3a_min_iops: int = 1000
    gp3a_min_mbps: int = 125


RATES = Rates()


def gp3_month(provisioned_gb: float, iops: int = 3000, mbps: int = 125, r: Rates = RATES) -> float:
    """gp3 bills the provisioned size; 3,000 IOPS and 125 MB/s come with it."""
    if provisioned_gb <= 0:
        raise ValueError("provisioned_gb must be positive")
    return (provisioned_gb * r.gb_month
            + max(iops - r.gp3_free_iops, 0) * r.iops_month
            + max(mbps - r.gp3_free_mbps, 0) * r.mbps_month)


def gp3a_month(used_gb: float, iops: int = 3000, mbps: int = 125, r: Rates = RATES) -> float:
    """gp3a bills the data on the volume in two tiers, and every IOPS and MB/s provisioned."""
    if used_gb < 0:
        raise ValueError("used_gb cannot be negative")
    if iops < r.gp3a_min_iops or mbps < r.gp3a_min_mbps:
        raise ValueError(f"gp3a needs at least {r.gp3a_min_iops} IOPS and {r.gp3a_min_mbps} MB/s")
    storage = min(used_gb, r.tier_gb) * r.gb_month + max(used_gb - r.tier_gb, 0) * r.gb_month_over_tier
    return storage + iops * r.iops_month + mbps * r.mbps_month


def break_even_used_gb(provisioned_gb: float, iops: int = 3000, mbps: int = 125, r: Rates = RATES) -> float | None:
    """The most data a volume of this size can hold and still cost less on gp3a. None when gp3a never wins."""
    target = gp3_month(provisioned_gb, iops, mbps, r)
    performance = iops * r.iops_month + mbps * r.mbps_month
    budget = target - performance                      # what is left for storage on gp3a
    if budget <= 0:
        return None
    if budget <= r.tier_gb * r.gb_month:
        used = budget / r.gb_month
    else:
        used = r.tier_gb + (budget - r.tier_gb * r.gb_month) / r.gb_month_over_tier
    return min(used, provisioned_gb) if used > 0 else None


def table() -> None:
    print("Monthly cost at gp3 baseline performance (3,000 IOPS, 125 MB/s), $")
    print(f"{'size GB':>8} {'gp3':>9} | " + " ".join(f"{int(p * 100):>3}% full" for p in (0.25, 0.5, 0.75, 1.0)) + " | gp3a cheaper below")
    for size in (100, 250, 500, 1000, 1500, 2000, 4000, 8000, 16000):
        row = [gp3a_month(size * p) for p in (0.25, 0.5, 0.75, 1.0)]
        edge = break_even_used_gb(size)
        note = "never" if edge is None else ("always" if edge >= size else f"{edge:,.0f} GB used ({edge / size:.0%})")
        print(f"{size:>8,} {gp3_month(size):>9,.2f} | " + " ".join(f"{c:>8,.2f}" for c in row) + f" | {note}")
    fixed = RATES.gp3_free_iops * RATES.iops_month + RATES.gp3_free_mbps * RATES.mbps_month
    floor = RATES.gp3a_min_iops * RATES.iops_month + RATES.gp3a_min_mbps * RATES.mbps_month
    print(f"\nbaseline that gp3 includes and gp3a bills: ${fixed:.2f} a month = {fixed / RATES.gb_month:.0f} GB of gp3 storage")
    print(f"least performance gp3a allows (1,000 IOPS, 125 MB/s): ${floor:.2f} a month = {floor / RATES.gb_month:.0f} GB of gp3 storage")
    full = RATES.tier_gb + fixed / (RATES.gb_month - RATES.gb_month_over_tier)
    print(f"a completely full volume is cheaper on gp3a above {full:,.0f} GB")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        table()
    else:
        size, used = float(sys.argv[1]), float(sys.argv[2])
        iops = int(sys.argv[3]) if len(sys.argv) > 3 else 3000
        mbps = int(sys.argv[4]) if len(sys.argv) > 4 else 125
        a, b = gp3_month(size, iops, mbps), gp3a_month(used, iops, mbps)
        print(f"gp3 ${a:,.2f}  gp3a ${b:,.2f}  difference ${a - b:,.2f} a month ({'gp3a' if b < a else 'gp3'} is cheaper)")
