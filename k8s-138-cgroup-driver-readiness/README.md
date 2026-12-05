# k8s-138-cgroup-driver-readiness

Sample for the dataa.dev article
"Kubernetes 1.38 and the Cgroup Driver Fallback: What the Release Candidate Does, and a Per-Node Check".

The kubelet can ask the container runtime which cgroup driver to use (the CRI `RuntimeConfig` call, KEP-4033).
A runtime that does not implement the call makes the kubelet fall back to the `cgroupDriver` value in its own
configuration. The v1.38 sneak peek announced that this fallback would be switched off. This sample checks which
nodes depend on the fallback, and records what a v1.38 release candidate kubelet does on old and new runtimes.

| Path | What it is |
| :--- | :--- |
| `nodecheck.py` | Read-only check of every node through the API server. Standard library only. |
| `tests/` | 10 unit tests and an offline fixture of five nodes. |
| `lab/runtime-matrix.sh` | Starts one runtime at a time and a standalone kubelet against it; records the log line, the metric, the effective driver and whether a static pod starts. |
| `lab/kind-check.sh` | Runs `nodecheck.py` against two kind clusters (current kind, and kind v0.26.0 whose node image has containerd 1.7). |
| `lab/pr-kubelet.sh` | Builds the kubelet from kubernetes/kubernetes#136731, the pull request that turns the fallback off. |

## Run the node check

```bash
python3 nodecheck.py                          # current kubectl context
python3 nodecheck.py --context prod --format json
python3 nodecheck.py --save-dir ./snapshot    # also save the node list and the one metric per node
python3 nodecheck.py --from-dir tests/fixtures/mixed
python3 -m pytest -q tests
```

It needs `get` on `nodes` and `nodes/proxy` and changes nothing. Exit code 0: no node is on the fallback.
1: at least one node is, or probably is. 2: the check could not run.

| Verdict | Meaning |
| :--- | :--- |
| `FALLBACK` | The kubelet exposes `kubelet_cri_losing_support`: the runtime answered `Unimplemented`. |
| `OK` | Kubelet v1.34 or later and the metric is absent: the kubelet asked and got an answer. |
| `LIKELY-FALLBACK` / `LIKELY-OK` | No direct evidence (kubelet older than v1.34, or metrics not readable); judged from the runtime version on the Node object. |
| `UNKNOWN` | No direct evidence and the runtime version says nothing (for example `docker://`, where the cri-dockerd version is not visible). |

## Run the lab

The lab scripts are written for a throwaway CI runner (root, systemd, cgroup v2, Docker, internet access).
`.github/workflows/k8s-138-cgroup-driver.yml` runs them and publishes every output file to the
`ci-results-k8s-138-cgroup-driver` branch.

## What was verified

Run of 5 December 2026: <https://github.com/nithinmohantk/blog-samples-working-repo/actions/runs/47536971273>
(code commit 7538579). GitHub-hosted runner, Ubuntu 26.04.1, kernel 7.0, cgroup v2, runc 1.5.3, Docker 29.4.2,
crictl v1.37.0, kubelet v1.38.0-rc.0.

Standalone kubelet v1.38.0-rc.0, eleven cases:

- containerd 1.6.39 and 1.7.36 answer `Unimplemented`. The kubelet starts, logs the fallback, exposes
  `kubelet_cri_losing_support{version="1.38.0"} 1` and uses its own `cgroupDriver`. With the wrong value
  (`cgroupfs`, also the default when the field is unset, against a runtime on `systemd`) the static pod's sandbox
  fails in runc. With the matching value the pod runs.
- containerd 2.0.14 and 2.4.3, CRI-O 1.37.5, and cri-dockerd 0.3.26 and 0.4.11 answer. The kubelet uses the
  runtime's driver and ignores the configured one, in both directions; the metric is absent.

Kubelet built from pull request 136731 at fcadb0e (6 November 2026, not merged), five cases:

- `cgroupDriver` set in the configuration: the kubelet exits at validation, on containerd 2.4.3 as well.
- `cgroupDriver` unset: runs on containerd 2.4.3; on containerd 1.7.36 it exits with
  "the container runtime does not implement RuntimeConfig".
- `LegacyCgroupDriverFallback=true`: runs on containerd 1.7.36 with the configured driver and exposes the metric.
- With this build `configz` shows the configured value (or nothing), not the driver in use.

Node check on kind: kind v0.33.0 (Kubernetes v1.37.0, containerd 2.3.4) gives `OK`; kind v0.26.0
(Kubernetes v1.32.0, containerd 1.7.24) gives `LIKELY-FALLBACK`, and that node's kubelet log shows the fallback
while it exposes no metric. The metric first appears in the kubelet source at v1.34.0.

Source read at tags: no `LegacyCgroupDriverFallback` gate at `v1.38.0-rc.0` or on `release-1.38` (5 December 2026).
Metric label by kubelet version: v1.34.0 and v1.35.0 `1.36.0`, v1.36.0 `1.37.0`, v1.37.0 and v1.38.0-rc.0 `1.38.0`.

## Limits

- Kubernetes v1.38.0 is not released (planned for 16 December 2026). The pull request may still change or merge.
- The kubelet ran standalone, with no API server, one static pod and no CNI. No kubeadm upgrade was run.
- The `FALLBACK` verdict through the API server proxy was exercised with the fixture only: no kind node image
  combines a v1.34 or later kubelet with containerd 1.7. The metric itself was read from the standalone kubelet.
- Not tested: cgroup v1 hosts, Windows nodes, managed services, CRI-O before 1.37, cri-dockerd before 0.3.26.
- The runtime thresholds in `nodecheck.py` (containerd 2.0, CRI-O 1.28) are the ones KEP-4033 names. The lab
  confirms the containerd one; CRI-O was run at 1.37.5 only.
