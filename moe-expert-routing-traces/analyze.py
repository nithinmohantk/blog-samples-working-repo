#!/usr/bin/env python3
"""Statistics over expert routing traces written by llama-moe-trace.

Input rows: doc,phase,pos,layer,token_id,shared_gate,mass,id_0..id_{k-1},w_0..w_{k-1}
Usage: analyze.py --experts 256 --out results/qwen4 trace.csv.gz [more traces]

Everything here is counting. Nothing is fitted, and no figure depends on a random seed except the
batch-union estimate and the shuffled baselines, which use a fixed seed.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
import random
from collections import OrderedDict, defaultdict
from pathlib import Path

import numpy as np


def read_traces(paths: list[str]):
    """Return {doc: {"phase": [...], "sel": int array [tokens, layers, k], "w": ..., "mass": ..., "gate": ...}}."""
    raw: dict[str, dict[tuple[int, int], tuple]] = defaultdict(dict)
    k = None
    for p in paths:
        opener = gzip.open if p.endswith(".gz") else open
        with opener(p, "rt", newline="") as fh:
            for row in csv.reader(fh):
                if not row or row[0] == "doc":
                    continue
                n = (len(row) - 7) // 2
                k = n if k is None else k
                if n != k:
                    raise ValueError(f"row with {n} experts, expected {k}")
                doc, phase, pos, layer = row[0], row[1], int(row[2]), int(row[3])
                ids = tuple(int(x) for x in row[7:7 + k])
                w = tuple(float(x) for x in row[7 + k:7 + 2 * k])
                raw[doc][(pos, layer)] = (phase, float(row[5]), float(row[6]), ids, w)
    docs = {}
    layers = sorted({l for d in raw.values() for (_, l) in d})
    for doc, cells in raw.items():
        n_pos = 1 + max(p for (p, _) in cells)
        sel = np.full((n_pos, len(layers), k), -1, dtype=np.int32)
        w = np.zeros((n_pos, len(layers), k), dtype=np.float32)
        mass = np.zeros((n_pos, len(layers)), dtype=np.float32)
        gate = np.full((n_pos, len(layers)), -1.0, dtype=np.float32)
        phase = ["?"] * n_pos
        for (pos, layer), (ph, g, m, ids, ws) in cells.items():
            li = layers.index(layer)
            sel[pos, li] = ids
            w[pos, li] = ws
            mass[pos, li] = m
            gate[pos, li] = g
            phase[pos] = ph
        if (sel < 0).any():
            raise ValueError(f"{doc}: incomplete trace")
        docs[doc] = {"phase": phase, "sel": sel, "w": w, "mass": mass, "gate": gate}
    return docs, layers, k


def entropy_norm(counts: np.ndarray) -> float:
    p = counts / counts.sum()
    p = p[p > 0]
    return float(-(p * np.log(p)).sum() / math.log(len(counts)))


def jsd(a: np.ndarray, b: np.ndarray) -> float:
    """Jensen-Shannon divergence in bits, between 0 and 1."""
    p, q = a / a.sum(), b / b.sum()
    m = (p + q) / 2

    def kl(x, y):
        nz = x > 0
        return float((x[nz] * np.log2(x[nz] / y[nz])).sum())

    return 0.5 * kl(p, m) + 0.5 * kl(q, m)


def lru_hit_rate(stream, capacity: int, count_from: int = 0) -> tuple[float, float]:
    """stream: list of per-token lists of keys. Returns (hit rate, mean misses per token) from token count_from on."""
    cache: OrderedDict = OrderedDict()
    hits = misses = tokens = 0
    for t, keys in enumerate(stream):
        for key in keys:
            if key in cache:
                cache.move_to_end(key)
                if t >= count_from:
                    hits += 1
            else:
                if t >= count_from:
                    misses += 1
                cache[key] = True
                if len(cache) > capacity:
                    cache.popitem(last=False)
        if t >= count_from:
            tokens += 1
    total = hits + misses
    return (hits / total if total else 0.0, misses / tokens if tokens else 0.0)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("traces", nargs="+")
    ap.add_argument("--experts", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--groups", default="", help="doc=group pairs, comma separated, for the domain comparison")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    docs, layers, k = read_traces(args.traces)
    E, L = args.experts, len(layers)
    rng = random.Random(20261221)
    nprng = np.random.default_rng(20261221)
    names = sorted(docs)
    m: dict = {"experts": E, "routed_per_token": k, "moe_layers": L, "docs": {}}
    for d in names:
        ph = docs[d]["phase"]
        m["docs"][d] = {"tokens": len(ph), "prompt": ph.count("prompt"), "generated": ph.count("gen")}
    total_tokens = sum(v["tokens"] for v in m["docs"].values())
    m["tokens_total"] = total_tokens
    m["uniform_share_per_token"] = k / E

    # 1. load balance per layer
    counts = np.zeros((L, E), dtype=np.int64)
    per_doc = {d: np.zeros((L, E), dtype=np.int64) for d in names}
    for d in names:
        sel = docs[d]["sel"]
        for li in range(L):
            c = np.bincount(sel[:, li].ravel(), minlength=E)
            per_doc[d][li] = c
            counts[li] += c
    rows = []
    for li, layer in enumerate(layers):
        c = counts[li]
        share = c / c.sum()
        srt = np.sort(share)[::-1]
        rows.append({
            "layer": layer,
            "entropy_norm": round(entropy_norm(c), 4),
            "hottest_x_uniform": round(float(share.max() * E), 2),
            "coldest_x_uniform": round(float(share.min() * E), 3),
            "unused_experts": int((c == 0).sum()),
            "top10pct_share": round(float(srt[: max(1, E // 10)].sum()), 4),
            "experts_for_half_load": int(np.searchsorted(np.cumsum(srt), 0.5) + 1),
        })
    with open(out / "layer_balance.csv", "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)

    def spread(key):
        v = [r[key] for r in rows]
        return {"min": min(v), "median": float(np.median(v)), "max": max(v)}

    m["balance"] = {key: spread(key) for key in rows[0] if key != "layer"}

    # 2. coverage: distinct (layer, expert) pairs touched after n tokens of one stream
    steps = [1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024]
    cov = {n: [] for n in steps}
    for d in names:
        sel = docs[d]["sel"]
        seen = np.zeros((L, E), dtype=bool)
        for t in range(sel.shape[0]):
            for li in range(L):
                seen[li, sel[t, li]] = True
            if (t + 1) in cov:
                cov[t + 1].append(float(seen.mean()))
    m["coverage"] = [
        {"tokens": n, "measured": round(float(np.mean(v)), 4), "docs": len(v),
         "uniform_random": round(1 - (1 - k / E) ** n, 4)}
        for n, v in cov.items() if v
    ]
    seen_all = counts > 0
    m["coverage_all_docs"] = {"tokens": total_tokens, "measured": round(float(seen_all.mean()), 4)}

    # 3. temporal locality
    overlap, reuse8, reuse32 = [], [], []
    for d in names:
        sel = docs[d]["sel"]
        T = sel.shape[0]
        for li in range(L):
            sets = [set(sel[t, li].tolist()) for t in range(T)]
            for t in range(1, T):
                overlap.append(len(sets[t] & sets[t - 1]) / k)
            for win, acc in ((8, reuse8), (32, reuse32)):
                for t in range(win, T):
                    recent = set().union(*sets[t - win:t])
                    acc.append(len(sets[t] & recent) / k)
    m["locality"] = {
        "overlap_with_previous_token": round(float(np.mean(overlap)), 4),
        "uniform_random_previous_token": round(k / E, 4),
        "reused_from_last_8_tokens": round(float(np.mean(reuse8)), 4),
        "uniform_random_last_8": round(1 - (1 - k / E) ** 8, 4),
        "reused_from_last_32_tokens": round(float(np.mean(reuse32)), 4),
        "uniform_random_last_32": round(1 - (1 - k / E) ** 32, 4),
    }

    # 4. cache simulation: one LRU over all (layer, expert) pairs, one stream per document
    fractions = [0.02, 0.05, 0.10, 0.20, 0.30, 0.50, 0.75]
    cache_rows = []
    order = np.argsort(counts.ravel())[::-1]
    for f in fractions:
        cap = max(1, int(round(f * L * E)))
        hot = set(order[:cap].tolist())
        lru_hits, lru_miss, shuf_hits, static_hits, n = [], [], [], [], []
        for d in names:
            sel = docs[d]["sel"]
            T = sel.shape[0]
            stream = [[li * E + int(e) for li in range(L) for e in sel[t, li]] for t in range(T)]
            warm = min(32, T // 4)  # the first tokens fill the cache and are not counted
            h, miss = lru_hit_rate(stream, cap, warm)
            idx = list(range(T))
            rng.shuffle(idx)  # same experts, token order destroyed
            hs, _ = lru_hit_rate([stream[i] for i in idx], cap, warm)
            st = np.mean([key in hot for keys in stream[warm:] for key in keys])
            lru_hits.append(h); lru_miss.append(miss); shuf_hits.append(hs); static_hits.append(float(st)); n.append(T - warm)
        wts = np.array(n) / sum(n)
        cache_rows.append({
            "cache_fraction_of_experts": f,
            "slots": cap,
            "lru_hit_rate": round(float(np.dot(lru_hits, wts)), 4),
            "lru_misses_per_token": round(float(np.dot(lru_miss, wts)), 1),
            "lru_hit_rate_shuffled_order": round(float(np.dot(shuf_hits, wts)), 4),
            "static_hottest_hit_rate": round(float(np.dot(static_hits, wts)), 4),
        })
    m["cache"] = cache_rows
    m["cache_lookups_per_token"] = L * k
    with open(out / "cache.csv", "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=list(cache_rows[0]))
        wr.writeheader()
        wr.writerows(cache_rows)

    # 5. domain specialisation: JSD between documents, against a split-half noise floor
    def doc_jsd(a, b):
        return float(np.mean([jsd(a[li] + 1e-9, b[li] + 1e-9) for li in range(L)]))

    pair = {}
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            pair[f"{a}|{b}"] = round(doc_jsd(per_doc[a], per_doc[b]), 4)
    floor = {}
    for d in names:
        sel = docs[d]["sel"]
        half = [np.zeros((L, E)), np.zeros((L, E))]
        for t in range(sel.shape[0]):
            for li in range(L):
                np.add.at(half[t % 2][li], sel[t, li], 1)
        floor[d] = round(doc_jsd(half[0], half[1]), 4)
    m["domain"] = {"jsd_between_docs": pair, "jsd_split_half_same_doc": floor,
                   "jsd_between_docs_mean": round(float(np.mean(list(pair.values()))), 4),
                   "jsd_split_half_mean": round(float(np.mean(list(floor.values()))), 4)}
    groups = dict(x.split("=") for x in args.groups.split(",") if "=" in x)
    if groups:
        same = [v for key, v in pair.items() if groups.get(key.split("|")[0]) == groups.get(key.split("|")[1])]
        diff = [v for key, v in pair.items() if groups.get(key.split("|")[0]) != groups.get(key.split("|")[1])]
        m["domain"]["jsd_same_group_mean"] = round(float(np.mean(same)), 4) if same else None
        m["domain"]["jsd_other_group_mean"] = round(float(np.mean(diff)), 4) if diff else None
        by_group = defaultdict(lambda: np.zeros((L, E)))
        for d in names:
            by_group[groups.get(d, d)] += per_doc[d]
        gnames = sorted(by_group)
        tot = sum(by_group.values())
        shares = {g: by_group[g].sum() / tot.sum() for g in gnames}
        # an expert is a specialist for a group when that group supplies more than twice its fair share of the expert's load
        spec = {}
        busy = tot >= 20
        for g in gnames:
            frac = np.divide(by_group[g], tot, out=np.zeros_like(tot), where=tot > 0)
            spec[g] = {"token_share": round(float(shares[g]), 3),
                       "experts_over_2x_fair_share": round(float(((frac > 2 * shares[g]) & busy).sum() / busy.sum()), 4),
                       "experts_over_80pct_of_load": round(float(((frac > 0.8) & busy).sum() / busy.sum()), 4)}
        m["domain"]["groups"] = spec
        m["domain"]["experts_with_20_or_more_selections"] = int(busy.sum())
        third = max(1, L // 3)
        depth = {}
        for label, sl in (("first_third", slice(0, third)), ("middle_third", slice(third, L - third)), ("last_third", slice(L - third, L))):
            vals = []
            for i, a in enumerate(gnames):
                for b in gnames[i + 1:]:
                    vals += [jsd(by_group[a][li] + 1e-9, by_group[b][li] + 1e-9) for li in range(L)[sl]]
            depth[label] = round(float(np.mean(vals)), 4)
        m["domain"]["jsd_between_groups_by_depth"] = depth

    # 6. router weights and the shared expert gate
    w = np.concatenate([docs[d]["w"].reshape(-1, k) for d in names])
    mass = np.concatenate([docs[d]["mass"].ravel() for d in names])
    gate = np.concatenate([docs[d]["gate"].ravel() for d in names])
    m["weights"] = {
        "top1_share_of_selected": round(float(w[:, 0].mean()), 4),
        "top2_share_of_selected": round(float(w[:, :2].sum(axis=1).mean()), 4),
        "last_share_of_selected": round(float(w[:, -1].mean()), 4),
        "router_mass_on_selected": round(float(mass.mean()), 4),
        "router_mass_on_selected_p10": round(float(np.percentile(mass, 10)), 4),
        "uniform_mass_on_selected": round(k / E, 4),
    }
    if (gate >= 0).any():
        g2 = np.stack([np.concatenate([docs[d]["gate"][:, li] for d in names]) for li in range(L)])
        m["shared_gate"] = {"mean": round(float(g2.mean()), 4),
                            "by_layer_min": round(float(g2.mean(axis=1).min()), 4),
                            "by_layer_max": round(float(g2.mean(axis=1).max()), 4)}

    # 7. batch union: distinct experts one layer needs for B tokens from different requests
    pool = np.concatenate([docs[d]["sel"] for d in names])  # [tokens, L, k]
    batch = []
    for B in (1, 2, 4, 8, 16, 32, 64, 128):
        vals = []
        for _ in range(400):
            pick = nprng.choice(pool.shape[0], size=B, replace=False)
            li = int(nprng.integers(L))
            vals.append(len(np.unique(pool[pick, li])) / E)
        batch.append({"batch": B, "experts_active_share": round(float(np.mean(vals)), 4),
                      "uniform_random": round(1 - (1 - k / E) ** B, 4),
                      "tokens_per_active_expert": round(B * k / (float(np.mean(vals)) * E), 2)})
    m["batch_union"] = batch

    (out / "metrics.json").write_text(json.dumps(m, indent=2) + "\n")

    # readable summary
    lines = [f"# Routing trace summary\n",
             f"Experts per layer: {E}, routed per token: {k}, MoE layers: {L}, tokens: {total_tokens}\n",
             "## Coverage of one stream\n", "| Tokens | Measured | Uniform random |", "|---:|---:|---:|"]
    lines += [f"| {c['tokens']} | {c['measured']:.1%} | {c['uniform_random']:.1%} |" for c in m["coverage"]]
    lines += ["", "## Cache simulation\n", "| Cache (share of experts) | LRU hit rate | Misses per token | LRU, shuffled order | Static hottest |", "|---:|---:|---:|---:|---:|"]
    lines += [f"| {c['cache_fraction_of_experts']:.0%} | {c['lru_hit_rate']:.1%} | {c['lru_misses_per_token']} of {L * k} | {c['lru_hit_rate_shuffled_order']:.1%} | {c['static_hottest_hit_rate']:.1%} |" for c in cache_rows]
    lines += ["", "## Batch union\n", "| Batch | Experts active | Uniform random | Tokens per active expert |", "|---:|---:|---:|---:|"]
    lines += [f"| {b['batch']} | {b['experts_active_share']:.1%} | {b['uniform_random']:.1%} | {b['tokens_per_active_expert']} |" for b in batch]
    (out / "summary.md").write_text("\n".join(lines) + "\n")
    print(json.dumps({key: m[key] for key in ("balance", "locality", "weights", "domain") if key in m}, indent=1)[:3000])


if __name__ == "__main__":
    main()
