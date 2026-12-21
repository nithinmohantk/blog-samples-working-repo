#!/usr/bin/env python3
"""Sum the tensors of a (split) GGUF model by kind, to see how much of the file the experts are.

Usage: tensor_inventory.py out.csv model-00001-of-00002.gguf [model-00002-of-00002.gguf ...]
Needs the gguf package (pip install gguf, or gguf-py from the llama.cpp tree on PYTHONPATH).
"""
import csv
import re
import sys
from collections import defaultdict

from gguf import GGUFReader


def kind(name: str) -> str:
    base = re.sub(r"^blk\.\d+\.", "blk.N.", name)
    if "_exps" in base:
        return "routed experts"
    if "shexp" in base:
        return "shared expert"
    if "ffn_gate_inp" in base:
        return "router"
    if base.startswith("blk.N."):
        return "other layer weights (attention, norms, state)"
    if "embd" in base or "embed" in base or "ngram" in base or "ple" in base:
        return "embeddings and n-gram tables"
    return "other"


def main() -> None:
    out, files = sys.argv[1], sys.argv[2:]
    by_kind = defaultdict(lambda: [0, 0, 0])
    by_name = defaultdict(lambda: [0, 0, 0, ""])
    for f in files:
        for t in GGUFReader(f).tensors:
            n_el = int(t.n_elements)
            n_b = int(t.n_bytes)
            k = kind(t.name)
            by_kind[k][0] += 1; by_kind[k][1] += n_el; by_kind[k][2] += n_b
            base = re.sub(r"^blk\.\d+\.", "blk.N.", t.name)
            by_name[base][0] += 1; by_name[base][1] += n_el; by_name[base][2] += n_b
            by_name[base][3] = "x".join(str(int(d)) for d in t.shape) + " " + t.tensor_type.name
    tot_el = sum(v[1] for v in by_kind.values())
    tot_b = sum(v[2] for v in by_kind.values())
    with open(out, "w", newline="") as fh:
        wr = csv.writer(fh)
        wr.writerow(["kind", "tensors", "parameters", "share_of_parameters", "MiB", "share_of_bytes", "bits_per_weight"])
        for k, (n, el, b) in sorted(by_kind.items(), key=lambda kv: -kv[1][2]):
            wr.writerow([k, n, el, f"{el / tot_el:.4f}", f"{b / 2**20:.1f}", f"{b / tot_b:.4f}", f"{8 * b / el:.2f}"])
        wr.writerow(["total", sum(v[0] for v in by_kind.values()), tot_el, "1.0000", f"{tot_b / 2**20:.1f}", "1.0000", f"{8 * tot_b / tot_el:.2f}"])
        wr.writerow([])
        wr.writerow(["tensor (per layer name)", "count", "parameters", "MiB", "last shape and type"])
        for name, (n, el, b, shape) in sorted(by_name.items(), key=lambda kv: -kv[1][2])[:40]:
            wr.writerow([name, n, el, f"{b / 2**20:.1f}", shape])


if __name__ == "__main__":
    main()
