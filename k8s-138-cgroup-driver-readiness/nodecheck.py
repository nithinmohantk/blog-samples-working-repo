#!/usr/bin/env python3
"""Per-node check: does the container runtime report its cgroup driver to the kubelet over the CRI?

For every node the script reads, through the API server:

  * the kubelet and container runtime versions from the Node object,
  * the kubelet metric ``kubelet_cri_losing_support``, which a kubelet from v1.34 on registers only
    when the runtime answered ``Unimplemented`` to the CRI ``RuntimeConfig`` call and the kubelet
    fell back to the ``cgroupDriver`` value in its own configuration,
  * the kubelet's effective ``cgroupDriver`` from its ``configz`` endpoint.

It only reads. It needs ``get`` on ``nodes`` and ``nodes/proxy``. Standard library only.

    python3 nodecheck.py                      # current kubectl context
    python3 nodecheck.py --context prod --format json
    python3 nodecheck.py --from-dir tests/fixtures/mixed   # offline, from saved files

Exit code 0: no node is on the fallback. 1: at least one node is. 2: the check could not run.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys
from dataclasses import asdict, dataclass

METRIC = "kubelet_cri_losing_support"
# The kubelet asks the runtime only when KubeletCgroupDriverFromCRI is on: beta and on by default
# from v1.31, alpha and off by default in v1.28 to v1.30.
GATE_DEFAULT_ON = (1, 31)
# The fallback metric exists from v1.34. A v1.31 to v1.33 kubelet falls back with a log line only,
# so on those versions a missing metric proves nothing.
METRIC_SINCE = (1, 34)
# First release of each runtime that answers RuntimeConfig. containerd: 2.0 (1.6 and 1.7 answered
# Unimplemented in this sample's lab). CRI-O: 1.28, from the Kubernetes container runtime docs.
RUNTIME_SUPPORT = {"containerd": (2, 0), "cri-o": (1, 28)}

FALLBACK, OK, LIKELY_FALLBACK, LIKELY_OK, UNKNOWN = "FALLBACK", "OK", "LIKELY-FALLBACK", "LIKELY-OK", "UNKNOWN"


@dataclass
class NodeResult:
    node: str
    kubelet: str
    runtime: str
    cgroup_driver: str
    metric: str          # "absent", "not read" or the version label, for example "1.38.0"
    verdict: str
    reason: str


def parse_version(text: str) -> tuple[int, int] | None:
    """'v1.31.4' -> (1, 31); 'containerd://2.3.4' -> (2, 3). None when there is no major.minor."""
    match = re.search(r"(\d+)\.(\d+)", text or "")
    return (int(match.group(1)), int(match.group(2))) if match else None


def parse_runtime(text: str) -> tuple[str, tuple[int, int] | None]:
    """'containerd://1.7.27' -> ('containerd', (1, 7))."""
    name, _, version = (text or "").partition("://")
    return name, parse_version(version)


def losing_support_label(metrics_text: str | None) -> str | None:
    """The version label of kubelet_cri_losing_support if the series is present with a value above 0."""
    if metrics_text is None:
        return None
    for line in metrics_text.splitlines():
        if not line.startswith(METRIC + "{"):
            continue
        match = re.match(METRIC + r'\{[^}]*version="([^"]*)"[^}]*\}\s+([0-9.eE+-]+)', line)
        if match and float(match.group(2)) > 0:
            return match.group(1)
    return None


def judge(kubelet: str, runtime: str, metrics_text: str | None, cgroup_driver: str | None) -> NodeResult:
    """Decide one node. ``metrics_text`` is None when the metrics endpoint could not be read."""
    kubelet_version = parse_version(kubelet)
    runtime_name, runtime_version = parse_runtime(runtime)
    label = losing_support_label(metrics_text)
    driver = cgroup_driver or "not read"

    def result(metric: str, verdict: str, reason: str) -> NodeResult:
        return NodeResult("", kubelet, runtime, driver, metric, verdict, reason)

    if label is not None:
        return result(label, FALLBACK,
                      f"the runtime does not answer RuntimeConfig; the kubelet uses its own cgroupDriver ({driver}). "
                      f"The metric says support for this ends with Kubernetes {label}.")

    metric_seen = "absent" if metrics_text is not None else "not read"
    has_metric = kubelet_version is not None and kubelet_version >= METRIC_SINCE
    if metrics_text is not None and has_metric:
        return result(metric_seen, OK, "the kubelet asked the runtime and did not fall back")

    # No direct evidence: the metrics could not be read, or this kubelet is too old to report a fallback.
    if metrics_text is None:
        why = "the kubelet metrics could not be read"
    elif kubelet_version is not None and kubelet_version >= GATE_DEFAULT_ON:
        why = f"kubelet {kubelet} asks the runtime but has no fallback metric (added in v1.34)"
    else:
        why = f"kubelet {kubelet} does not ask the runtime by default (before v1.31)"
    first = RUNTIME_SUPPORT.get(runtime_name)
    if first is None or runtime_version is None:
        return result(metric_seen, UNKNOWN,
                      f"{why}, and the node reports runtime '{runtime}', whose CRI version cannot be read from the Node object")
    if runtime_version >= first:
        return result(metric_seen, LIKELY_OK,
                      f"{why}; {runtime_name} {first[0]}.{first[1]} and later answer RuntimeConfig")
    return result(metric_seen, LIKELY_FALLBACK,
                  f"{why}; {runtime_name} before {first[0]}.{first[1]} does not answer RuntimeConfig")


# ---------------------------------------------------------------- data sources

class Kubectl:
    def __init__(self, binary: str, context: str | None):
        self.base = [binary] + (["--context", context] if context else [])

    def _run(self, *args: str, timeout: int = 30) -> str | None:
        try:
            done = subprocess.run(self.base + list(args), capture_output=True, text=True, timeout=timeout)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return done.stdout if done.returncode == 0 else None

    def nodes(self) -> dict | None:
        text = self._run("get", "nodes", "-o", "json")
        return json.loads(text) if text else None

    def metrics(self, node: str) -> str | None:
        return self._run("get", "--raw", f"/api/v1/nodes/{node}/proxy/metrics")

    def configz(self, node: str) -> str | None:
        return self._run("get", "--raw", f"/api/v1/nodes/{node}/proxy/configz")


class SavedFiles:
    """nodes.json, metrics-<node>.txt and configz-<node>.json in one folder (what --save-dir writes)."""

    def __init__(self, folder: str):
        self.folder = pathlib.Path(folder)

    def _read(self, name: str) -> str | None:
        path = self.folder / name
        return path.read_text(encoding="utf-8") if path.is_file() else None

    def nodes(self) -> dict | None:
        text = self._read("nodes.json")
        return json.loads(text) if text else None

    def metrics(self, node: str) -> str | None:
        return self._read(f"metrics-{node}.txt")

    def configz(self, node: str) -> str | None:
        return self._read(f"configz-{node}.json")


def cgroup_driver_from_configz(text: str | None) -> str | None:
    try:
        return json.loads(text)["kubeletconfig"].get("cgroupDriver") if text else None
    except (ValueError, KeyError, TypeError):
        return None


def check(source, save_dir: str | None = None) -> list[NodeResult]:
    nodes = source.nodes()
    if nodes is None:
        raise RuntimeError("could not list nodes")
    save = pathlib.Path(save_dir) if save_dir else None
    if save:
        save.mkdir(parents=True, exist_ok=True)
        # Keep only what the check uses, so a saved folder holds no addresses, labels or annotations.
        slim = {"items": [{"metadata": {"name": i["metadata"]["name"]},
                           "status": {"nodeInfo": {k: i["status"]["nodeInfo"].get(k) for k in ("kubeletVersion", "containerRuntimeVersion")}}}
                          for i in nodes.get("items", [])]}
        (save / "nodes.json").write_text(json.dumps(slim, indent=1), encoding="utf-8")
    results = []
    for item in nodes.get("items", []):
        name = item["metadata"]["name"]
        info = item.get("status", {}).get("nodeInfo", {})
        metrics, configz = source.metrics(name), source.configz(name)
        if save:
            if metrics is not None:
                kept = [line for line in metrics.splitlines() if METRIC in line]
                (save / f"metrics-{name}.txt").write_text("\n".join(kept) + "\n", encoding="utf-8")
            driver = cgroup_driver_from_configz(configz)
            if driver:
                (save / f"configz-{name}.json").write_text(json.dumps({"kubeletconfig": {"cgroupDriver": driver}}), encoding="utf-8")
        one = judge(info.get("kubeletVersion", ""), info.get("containerRuntimeVersion", ""), metrics, cgroup_driver_from_configz(configz))
        one.node = name
        results.append(one)
    return results


def render(results: list[NodeResult]) -> str:
    head = ("NODE", "KUBELET", "RUNTIME", "CGROUP DRIVER", "METRIC", "VERDICT")
    rows = [(r.node, r.kubelet, r.runtime, r.cgroup_driver, r.metric, r.verdict) for r in results]
    widths = [max(len(str(c)) for c in col) for col in zip(head, *rows)] if rows else [len(h) for h in head]
    lines = ["  ".join(str(c).ljust(w) for c, w in zip(row, widths)).rstrip() for row in [head] + rows]
    notes = [f"{r.node}: {r.reason}" for r in results if r.verdict != OK]
    counts = {}
    for r in results:
        counts[r.verdict] = counts.get(r.verdict, 0) + 1
    tail = ", ".join(f"{n} {v}" for v, n in sorted(counts.items()))
    return "\n".join(lines + ([""] + notes if notes else []) + ["", f"{len(results)} nodes: {tail}"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--kubectl", default="kubectl")
    parser.add_argument("--context")
    parser.add_argument("--from-dir", help="read saved files in place of a cluster")
    parser.add_argument("--save-dir", help="also save the node list and the one metric per node here")
    parser.add_argument("--format", choices=("table", "json"), default="table")
    args = parser.parse_args(argv)
    source = SavedFiles(args.from_dir) if args.from_dir else Kubectl(args.kubectl, args.context)
    try:
        results = check(source, args.save_dir)
    except (RuntimeError, ValueError) as error:
        print(f"nodecheck: {error}", file=sys.stderr)
        return 2
    print(json.dumps([asdict(r) for r in results], indent=1) if args.format == "json" else render(results))
    return 1 if any(r.verdict in (FALLBACK, LIKELY_FALLBACK) for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
