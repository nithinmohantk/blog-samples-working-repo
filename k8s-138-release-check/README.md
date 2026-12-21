# k8s-138-release-check

Sample code for the dataa.dev article [Kubernetes 1.38 Released: The Preview Checked Against v1.38.0, Removed Feature Gates and Stricter Address Validation](https://www.dataa.dev/2026/12/19/kubernetes-1-38-released-preview-checked-removed-feature-gates-address-validation/).

It follows two earlier samples, [`k8s-138-upgrade-readiness`](../k8s-138-upgrade-readiness) (the November preview scanner) and [`k8s-138-cgroup-driver-readiness`](../k8s-138-cgroup-driver-readiness), and checks what they said against the released v1.38.0.

## Contents

| Path | What it is |
| --- | --- |
| `relcheck.py` | Static scanner for changes that shipped in v1.38.0 and were not in the preview scanner. Standard library only. |
| `tests/test_relcheck.py` | 12 tests. |
| `fixtures/before`, `fixtures/after` | Made-up configuration and manifests: 12 findings before the fixes, none after. |
| `manifests/resize-pod.yaml` | Two-container Pod with pod-level resources, used for the in-place resize test. |
| `manifests/gate-cluster.yaml` | kind configuration that sets a removed feature gate; the cluster is expected to fail. |
| `lab.sh` | Everything that ran against a real v1.38.0 cluster. |

## relcheck

| Check | Finds |
| --- | --- |
| `R138-GATE` | One of the 13 feature gates removed in v1.38, set to any value |
| `R138-LOCKED` | A gate locked on in v1.38 that is set to false |
| `R138-API` | `metrics.k8s.io/v1alpha1`, `apidiscovery.k8s.io/v2beta1` |
| `R138-IP` | IPv4 with leading zeros, or an IPv4-mapped IPv6 address, within six lines of a known address field |
| `R138-ENVFILE` | `KEY='value'#suffix` in `.env` files |

```bash
python3 -m pytest -q tests
python3 relcheck.py fixtures/before          # exit 1, 12 action findings
python3 relcheck.py fixtures/after           # exit 0
python3 relcheck.py path/to/manifests path/to/node-config --format json --fail-on action
```

The scanner reads files as text. It does not render Helm templates, and the address check only looks near known address fields.

## Lab

```bash
KUBECTL_NEW=/path/to/kubectl-v1.38.0 KUBECTL_OLD=/path/to/kubectl-v1.37.4 ./lab.sh out
```

Needs Docker, kind and Python 3 with `pyyaml` and `pytest` (for the preview scanner's tests). It creates and deletes two kind clusters named `k138` and `gate`.

## What was verified

GitHub Actions run of 21 December 2026: <https://github.com/nithinmohantk/blog-samples-working-repo/actions/runs/50887325335> (results on the `ci-results-k8s-138-release-check` branch). Kubernetes v1.38.0 (commit bc998a1c), kind v0.33.0, node image built with `kind build node-image --type release v1.38.0` because `kindest/node:v1.38.0` was not published, containerd 2.3.4, kubectl v1.38.0 and v1.37.4.

| Check | Result |
| --- | --- |
| Feature gates on the API server | 260 reported. `PodLevelResources`, `InPlacePodLevelResourcesVerticalScaling`, `DRAPartitionableDevices`, `DRADeviceTaints`, `WatchList`, `ExtendWebSocketsToKubelet` locked on; `ExcludeAdmissionWebhookVirtualResources` beta, on; `GenericWorkload` beta, off; `EvictionRequestAPI` alpha, off; no `LegacyCgroupDriverFallback` |
| Kubelet cgroup driver | `Using cgroup driver setting received from the CRI runtime`, `systemd`; `kubelet_cri_losing_support` not exposed; `failCgroupV1: true` |
| Source at the v1.38.0 tag | Fallback still present; metric label is `1.39.0` (`cmd/kubelet/app/server.go`); kubeadm still defaults `cgroupDriver: systemd`; changelog deprecation entry for pull request 144484 |
| `KUBECTL_REMOTE_COMMAND_WEBSOCKETS=false` | v1.37.4: `Upgrade: SPDY/3.1`. v1.38.0: ignored, `v5.channel.k8s.io` over WebSocket |
| kuberc | v1.38.0 reads `v1beta1` with `name` and `v1` with `command`; fails on `v1` with `name` (`empty allowlist entry #1`). v1.37.4 fails on any `v1` file (`no valid preferences found`) |
| Webhook rules naming review resources | Accepted in a server dry run with one warning per resource |
| In-place pod-level resize | CPU limit 400m to 800m and memory limit 128Mi to 256Mi: pod cgroup `cpu.max` 40000 to 80000 and `memory.max` 134217728 to 268435456 within the first 5-second sample, no restarts. A second patch from kubectl v1.37.4 also applied |
| Non-canonical addresses | Server dry run rejected `010.20.030.4`, `::ffff:10.0.0.53` and `010.0.0.0/8` as Invalid; canonical forms accepted |
| Discovery | `Accept: ...v=v2beta1...` gets HTTP 406; `v2` gets 200 |
| `kubectl explain --output=plaintext-openapiv2` | Works, prints a deprecation warning |
| Removed gate `PodSchedulingReadiness: true` in the kind cluster configuration | Kubelet panics: `unrecognized feature gate: PodSchedulingReadiness`; cluster creation failed after 64 s |
| Scanners | `relcheck` 12 tests, `k138check` 43 tests pass |

Not tested: swap sizing on `LimitedSwap` nodes (no swap on the runner), the env-file change, the user namespace ID range, Windows metrics, `metrics.k8s.io/v1alpha1`, a rolling upgrade from v1.37, any managed service.

Note on the preview scanner: its `K138-CGROUPDRIVER` finding describes a change that did not ship in v1.38.0. Read it as preparation for v1.39.
