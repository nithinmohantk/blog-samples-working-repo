#!/usr/bin/env python3
"""Static checks for changes that shipped in Kubernetes v1.38.0 and were not in the preview scanner.

Reads files only; standard library only. It complements `k138check` in ../k8s-138-upgrade-readiness.

Checks
  R138-GATE     a feature gate removed in v1.38 is still named (a component given it refuses to start)
  R138-LOCKED   a gate locked on in v1.38 is set to false
  R138-API      an API version removed in v1.38 is referenced
  R138-IP       an IPv4 address with leading zeros, or an IPv4-mapped IPv6 address (rejected on create in v1.38)
  R138-ENVFILE  an env-file line with a hash straight after a closing single quote (kubelet now rejects it)

Exit code: 0 nothing at or above --fail-on, 1 at least one finding, 2 nothing could be scanned.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

REMOVED_GATES = (
    "DynamicResourceAllocation", "NodeSwap", "SeparateTaintEvictionController", "PodSchedulingReadiness",
    "MatchLabelKeysInPodAffinity", "RelaxedEnvironmentVariableValidation", "CustomResourceFieldSelectors",
    "CRDValidationRatcheting", "ExecProbeTimeout", "SystemdWatchdog", "KubeletTracing",
    "SupplementalGroupsPolicy", "AggregatedDiscoveryRemoveBetaType",
)
LOCKED_ON_GATES = (
    "PodLevelResources", "InPlacePodLevelResourcesVerticalScaling", "DRAPartitionableDevices",
    "DRADeviceTaints", "DRADeviceTaintRules", "ExtendWebSocketsToKubelet",
)
REMOVED_APIS = {
    "metrics.k8s.io/v1alpha1": "metrics.k8s.io/v1",
    "apidiscovery.k8s.io/v2beta1": "apidiscovery.k8s.io/v2",
}
SEVERITIES = {"info": 10, "warn": 20, "action": 30}
SKIP_DIRS = {".git", "node_modules", ".terraform", ".venv", "venv", "__pycache__", "vendor"}
MAX_BYTES = 2 * 1024 * 1024

_GATE_ASSIGN = re.compile(r"\b([A-Z][A-Za-z0-9]+)\s*[=:]\s*\"?(true|false)\"?", re.IGNORECASE)
_IPV4 = re.compile(r"(?<![\w.])(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?![\w.]*\w)")
_MAPPED = re.compile(r"::ffff:\d{1,3}(?:\.\d{1,3}){3}", re.IGNORECASE)
_IP_FIELDS = re.compile(r"\b(nameservers|hostAliases|ip|ips|loadBalancerSourceRanges|clusterIP|clusterIPs|externalIPs|podCIDR|cidr|ipBlock|loadBalancerIP)\b")
_ENVFILE = re.compile(r"^\s*(?:export\s+)?[A-Za-z_][A-Za-z0-9_]*='[^']*'#")


@dataclass(frozen=True)
class Finding:
    check: str
    severity: str
    path: str
    line: int
    message: str
    action: str


def scan_text(path: str, text: str) -> list[Finding]:
    out: list[Finding] = []
    is_env = path.endswith(".env") or os.path.basename(path).startswith(".env") or path.endswith(".envfile")
    ip_context = 0  # lines left in which a bare list item still belongs to an IP field
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("#") and not is_env:
            continue
        for name, value in _GATE_ASSIGN.findall(line):
            if name in REMOVED_GATES:
                out.append(Finding("R138-GATE", "action", path, number,
                                   f"Feature gate {name} was removed in v1.38. A v1.38 component given it reports an unrecognized feature gate.",
                                   f"Delete {name} from --feature-gates and from component configuration before upgrading that component."))
            elif name in LOCKED_ON_GATES and value.lower() == "false":
                out.append(Finding("R138-LOCKED", "action", path, number,
                                   f"Feature gate {name} is locked on in v1.38 and cannot be set to false.",
                                   f"Remove the {name}=false setting. If a workload depended on the feature being off, test it on v1.38 first."))
        for old, new in REMOVED_APIS.items():
            if old in line:
                out.append(Finding("R138-API", "action", path, number,
                                   f"{old} is not served by v1.38.", f"Use {new}."))
        if _IP_FIELDS.search(line):
            ip_context = 6
        if ip_context:
            for match in _IPV4.finditer(line):
                if any(len(octet) > 1 and octet.startswith("0") for octet in match.groups()):
                    canonical = ".".join(str(int(octet)) for octet in match.groups())
                    out.append(Finding("R138-IP", "action", path, number,
                                       f"IPv4 address {match.group(0)} has leading zeros. A v1.38 API server rejects it when the object is created.",
                                       f"Write it in canonical form: {canonical}."))
            for match in _MAPPED.finditer(line):
                out.append(Finding("R138-IP", "action", path, number,
                                   f"IPv4-mapped IPv6 address {match.group(0)}. A v1.38 API server rejects it when the object is created.",
                                   f"Write the plain IPv4 address: {match.group(0).split(':')[-1]}."))
            ip_context -= 1
        if is_env and _ENVFILE.match(line):
            out.append(Finding("R138-ENVFILE", "action", path, number,
                               "Env-file entry has a hash immediately after a closing single quote. The v1.38 kubelet rejects the entry instead of ignoring the suffix.",
                               "Put a space before an intended comment, or move an intended literal suffix inside the quotes."))
    return out


def iter_files(roots: list[Path]):
    for root in roots:
        if root.is_file():
            yield root
            continue
        for directory, subdirs, names in os.walk(root, followlinks=False):
            subdirs[:] = sorted(d for d in subdirs if d not in SKIP_DIRS)
            for name in sorted(names):
                candidate = Path(directory, name)
                if candidate.is_file() and not candidate.is_symlink():
                    yield candidate


def scan(roots: list[Path]) -> tuple[list[Finding], int]:
    findings: list[Finding] = []
    files = 0
    for path in iter_files(roots):
        try:
            if path.stat().st_size > MAX_BYTES:
                continue
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue  # unreadable or binary: not a manifest
        files += 1
        findings.extend(scan_text(path.as_posix(), text))
    return findings, files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--fail-on", choices=tuple(SEVERITIES), default="action")
    args = parser.parse_args(argv)
    missing = [p for p in args.paths if not p.exists()]
    if missing:
        print(f"relcheck: no such path: {missing[0]}", file=sys.stderr)
        return 2
    findings, files = scan(args.paths)
    if files == 0:
        print("relcheck: nothing to scan", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps([asdict(f) for f in findings], indent=1))
    else:
        for f in findings:
            print(f"{f.severity.upper():6} {f.check:12} {f.path}:{f.line}\n       {f.message}\n       -> {f.action}")
        counts = {s: sum(1 for f in findings if f.severity == s) for s in SEVERITIES}
        print(f"{files} files scanned: {counts['action']} action, {counts['warn']} warn, {counts['info']} info")
    threshold = SEVERITIES[args.fail_on]
    return 1 if any(SEVERITIES[f.severity] >= threshold for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
