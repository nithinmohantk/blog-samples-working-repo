#!/usr/bin/env python3
"""A Mixture-of-Experts feed-forward layer in NumPy, in the shape Qwen4-35B-A3B uses.

It is a reference for reading, not a fast implementation. Two forward passes are given: one that loops
over tokens, which is the definition, and one that groups tokens by expert, which is how runtimes
execute it. The test at the bottom checks that they agree.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


def silu(x: np.ndarray) -> np.ndarray:
    return x / (1.0 + np.exp(-x))


@dataclass
class MoELayer:
    router: np.ndarray        # [n_expert, d]            one row of scores per expert
    gate: np.ndarray          # [n_expert, d_ff, d]      SwiGLU gate projection of each expert
    up: np.ndarray            # [n_expert, d_ff, d]
    down: np.ndarray          # [n_expert, d, d_ff]
    shared_gate: np.ndarray   # [d_ff, d]                the shared expert, same shape as one routed expert
    shared_up: np.ndarray     # [d_ff, d]
    shared_down: np.ndarray   # [d, d_ff]
    shared_scale: np.ndarray  # [d]                      one sigmoid gate value per token for the shared expert
    top_k: int

    @classmethod
    def random(cls, d: int, d_ff: int, n_expert: int, top_k: int, seed: int = 0) -> "MoELayer":
        rng = np.random.default_rng(seed)
        s = 1.0 / np.sqrt(d)
        return cls(rng.normal(0, s, (n_expert, d)), rng.normal(0, s, (n_expert, d_ff, d)),
                   rng.normal(0, s, (n_expert, d_ff, d)), rng.normal(0, s, (n_expert, d, d_ff)),
                   rng.normal(0, s, (d_ff, d)), rng.normal(0, s, (d_ff, d)), rng.normal(0, s, (d, d_ff)),
                   rng.normal(0, s, d), top_k)

    def route(self, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """x: [n_tokens, d]. Returns expert ids [n_tokens, k] and their weights, which sum to 1 per token."""
        logits = x @ self.router.T
        logits -= logits.max(axis=1, keepdims=True)
        probs = np.exp(logits)
        probs /= probs.sum(axis=1, keepdims=True)                        # softmax over all experts
        ids = np.argsort(-probs, axis=1, kind="stable")[:, : self.top_k]  # the k most probable experts
        w = np.take_along_axis(probs, ids, axis=1)
        return ids, w / w.sum(axis=1, keepdims=True)                     # renormalise over the selected k

    def _expert(self, e: int, x: np.ndarray) -> np.ndarray:
        return (silu(x @ self.gate[e].T) * (x @ self.up[e].T)) @ self.down[e].T

    def _shared(self, x: np.ndarray) -> np.ndarray:
        y = (silu(x @ self.shared_gate.T) * (x @ self.shared_up.T)) @ self.shared_down.T
        scale = 1.0 / (1.0 + np.exp(-(x @ self.shared_scale)))           # sigmoid, one value per token
        return y * scale[:, None]

    def forward_per_token(self, x: np.ndarray) -> np.ndarray:
        """The definition: every token visits its k experts."""
        ids, w = self.route(x)
        out = np.zeros_like(x)
        for t in range(x.shape[0]):
            for j in range(self.top_k):
                out[t] += w[t, j] * self._expert(int(ids[t, j]), x[t : t + 1])[0]
        return out + self._shared(x)

    def forward_grouped(self, x: np.ndarray) -> tuple[np.ndarray, int]:
        """What a runtime does: one matrix product per expert that at least one token selected.

        Returns the output and the number of experts that ran, which is the quantity that decides
        how much weight data the layer reads for this batch.
        """
        ids, w = self.route(x)
        out = np.zeros_like(x)
        active = np.unique(ids)
        for e in active:
            tok, slot = np.nonzero(ids == e)
            out[tok] += w[tok, slot, None] * self._expert(int(e), x[tok])
        return out + self._shared(x), int(active.size)


def test() -> None:
    layer = MoELayer.random(d=64, d_ff=16, n_expert=256, top_k=8, seed=1)
    x = np.random.default_rng(2).normal(size=(40, 64))
    a = layer.forward_per_token(x)
    b, active = layer.forward_grouped(x)
    assert np.allclose(a, b, atol=1e-9), float(np.abs(a - b).max())
    ids, w = layer.route(x)
    assert ids.shape == (40, 8) and np.allclose(w.sum(axis=1), 1.0)
    assert all(len(set(row)) == 8 for row in ids.tolist())
    one, active_one = layer.forward_grouped(x[:1])
    assert active_one == 8 and np.allclose(one, a[:1], atol=1e-9)
    print(f"ok: per-token and grouped passes agree; {active} of 256 experts ran for 40 tokens, 8 for one token")


if __name__ == "__main__":
    test()
