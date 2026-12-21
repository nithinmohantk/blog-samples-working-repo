#!/usr/bin/env python3
"""Write a synthetic trace in the llama-moe-trace format, to try analyze.py without a model.

The router here is made up: a Zipf-like popularity per layer plus a per-document preference and a
tendency to repeat the previous token's experts. It says nothing about any real model.
"""
import csv
import gzip
import sys

import numpy as np

E, K, L, T = 64, 4, 6, 300
rng = np.random.default_rng(7)
path = sys.argv[1] if len(sys.argv) > 1 else "synthetic.csv.gz"
with gzip.open(path, "wt", newline="") as fh:
    wr = csv.writer(fh)
    base = [1.0 / np.arange(1, E + 1) ** 0.6 for _ in range(L)]
    for li in range(L):
        rng.shuffle(base[li])
    for d, doc in enumerate(["doc-a", "doc-b", "doc-c"]):
        pref = [b * rng.uniform(0.3, 3.0, E) for b in base]
        prev = [None] * L
        for t in range(T):
            for li in range(L):
                p = pref[li].copy()
                if prev[li] is not None:
                    p[prev[li]] *= 4.0
                p /= p.sum()
                ids = rng.choice(E, size=K, replace=False, p=p)
                w = np.sort(rng.dirichlet(np.ones(K)))[::-1]
                prev[li] = ids
                wr.writerow([doc, "prompt" if t < 100 else "gen", t, li, 0, "0.5000", "0.6000", *ids.tolist(), *[f"{x:.5f}" for x in w]])
print(path)
