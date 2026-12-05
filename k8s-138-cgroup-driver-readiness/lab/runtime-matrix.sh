#!/usr/bin/env bash
# Starts one container runtime at a time on this machine, asks it for its cgroup driver over the CRI,
# then starts a standalone kubelet against it and records what the kubelet does:
# the log line, the kubelet_cri_losing_support metric, the cgroup driver it ends up with, and
# (for containerd) whether a static pod starts.
#
# Needs root, systemd, cgroup v2, runc on PATH and internet access. Written for a throwaway CI runner:
# it uses its own sockets and directories under /run/lab and /var/lib/lab and does not touch the
# machine's own Docker or containerd, but it is not something to run on a workstation you care about.
#
#   sudo KUBELET=/path/to/kubelet ./runtime-matrix.sh <output-dir> [case-filter-regex]
set -uo pipefail

out="${1:?usage: runtime-matrix.sh <output-dir> [case-filter]}"
filter="${2:-.}"
KUBELET="${KUBELET:?path to the kubelet binary to test}"
CRICTL_VERSION="${CRICTL_VERSION:-v1.37.0}"
PAUSE_IMAGE="registry.k8s.io/pause:3.10"
dl=/var/lib/lab/dl
mkdir -p "$out" "$dl" /run/lab
summary="$out/summary.tsv"
[ -f "$summary" ] || printf 'case\truntime\truntime_cgroup_setting\tkubelet_cgroupDriver_setting\tfeature_gates\truntime_config_rpc\tkubelet\tkubelet_log\teffective_cgroupDriver\tcri_losing_support_metric\tstatic_pod\n' > "$summary"

fetch() { # fetch <url> <file>
  [ -s "$2" ] || curl -fsSL --retry 3 -o "$2" "$1"
}

if [ ! -x "$dl/crictl" ]; then
  fetch "https://github.com/kubernetes-sigs/cri-tools/releases/download/${CRICTL_VERSION}/crictl-${CRICTL_VERSION}-linux-amd64.tar.gz" "$dl/crictl.tgz"
  tar -xzf "$dl/crictl.tgz" -C "$dl" crictl
fi
crictl() { "$dl/crictl" --runtime-endpoint "unix://$sock" --timeout 20s "$@"; }

runtime_pid=""; kubelet_pid=""; sock=""

stop_all() {
  if [ -n "$kubelet_pid" ]; then kill "$kubelet_pid" 2>/dev/null; wait "$kubelet_pid" 2>/dev/null; kubelet_pid=""; fi
  if [ -n "$sock" ] && [ -S "$sock" ]; then
    for p in $(crictl pods -q 2>/dev/null); do crictl stopp "$p" >/dev/null 2>&1; crictl rmp -f "$p" >/dev/null 2>&1; done
  fi
  if [ -n "$runtime_pid" ]; then kill "$runtime_pid" 2>/dev/null; wait "$runtime_pid" 2>/dev/null; runtime_pid=""; fi
  pkill -f containerd-shim-runc-v2.*lab 2>/dev/null
  grep -E ' /var/lib/lab/| /run/lab/' /proc/mounts | awk '{print $2}' | sort -r | xargs -r -n1 umount -l 2>/dev/null
  rm -rf /var/lib/lab/kubelet /var/lib/lab/manifests /var/lib/lab/rt /run/lab/rt
}
trap stop_all EXIT

start_containerd() { # <version> <SystemdCgroup true|false>
  local v="$1" systemd="$2" dir="$dl/containerd-$1"
  if [ ! -x "$dir/bin/containerd" ]; then
    fetch "https://github.com/containerd/containerd/releases/download/v${v}/containerd-${v}-linux-amd64.tar.gz" "$dl/containerd-$v.tgz"
    mkdir -p "$dir" && tar -xzf "$dl/containerd-$v.tgz" -C "$dir"
  fi
  mkdir -p /var/lib/lab/rt /run/lab/rt
  sock=/run/lab/rt/containerd.sock
  cat > /run/lab/rt/config.toml <<TOML
version = 2
root = "/var/lib/lab/rt"
state = "/run/lab/rt/state"
[grpc]
  address = "$sock"
[plugins."io.containerd.grpc.v1.cri"]
  sandbox_image = "$PAUSE_IMAGE"
  [plugins."io.containerd.grpc.v1.cri".containerd.runtimes.runc]
    runtime_type = "io.containerd.runc.v2"
    [plugins."io.containerd.grpc.v1.cri".containerd.runtimes.runc.options]
      SystemdCgroup = $systemd
TOML
  PATH="$dir/bin:$PATH" "$dir/bin/containerd" --config /run/lab/rt/config.toml > "$cdir/runtime.log" 2>&1 &
  runtime_pid=$!
}

start_crio() { # <version> <cgroup_manager systemd|cgroupfs>
  local v="$1" mgr="$2" dir="$dl/crio-$1"
  if [ ! -x "$dir/cri-o/bin/crio" ]; then
    fetch "https://storage.googleapis.com/cri-o/artifacts/cri-o.amd64.v${v}.tar.gz" "$dl/crio-$v.tgz"
    mkdir -p "$dir" && tar -xzf "$dl/crio-$v.tgz" -C "$dir"
  fi
  local b="$dir/cri-o/bin" conmon_cgroup="system.slice"
  [ "$mgr" = cgroupfs ] && conmon_cgroup="pod"
  mkdir -p /var/lib/lab/rt /run/lab/rt/cni /run/lab/rt/conf.d
  sock=/run/lab/rt/crio.sock
  echo '{"default":[{"type":"insecureAcceptAnything"}]}' > /run/lab/rt/policy.json
  cat > /run/lab/rt/crio.conf <<TOML
[crio]
root = "/var/lib/lab/rt/storage"
runroot = "/run/lab/rt/storage"
[crio.api]
listen = "$sock"
[crio.runtime]
cgroup_manager = "$mgr"
conmon_cgroup = "$conmon_cgroup"
default_runtime = "crun"
pinns_path = "$b/pinns"
[crio.runtime.runtimes.crun]
runtime_path = "$b/crun"
monitor_path = "$b/conmon"
[crio.image]
signature_policy = "/run/lab/rt/policy.json"
pause_image = "$PAUSE_IMAGE"
[crio.network]
network_dir = "/run/lab/rt/cni"
plugin_dirs = ["/opt/cni/bin"]
TOML
  PATH="$b:$PATH" "$b/crio" --config /run/lab/rt/crio.conf --config-dir /run/lab/rt/conf.d > "$cdir/runtime.log" 2>&1 &
  runtime_pid=$!
}

start_cri_dockerd() { # <version>   (uses the machine's Docker engine)
  local v="$1" dir="$dl/cri-dockerd-$1"
  if [ ! -x "$dir/cri-dockerd/cri-dockerd" ]; then
    fetch "https://github.com/Mirantis/cri-dockerd/releases/download/v${v}/cri-dockerd-${v}.amd64.tgz" "$dl/cri-dockerd-$v.tgz"
    mkdir -p "$dir" && tar -xzf "$dl/cri-dockerd-$v.tgz" -C "$dir"
  fi
  mkdir -p /run/lab/rt
  sock=/run/lab/rt/cri-dockerd.sock
  "$dir/cri-dockerd/cri-dockerd" --container-runtime-endpoint "unix://$sock" --pod-infra-container-image "$PAUSE_IMAGE" > "$cdir/runtime.log" 2>&1 &
  runtime_pid=$!
}

# run_case <name> <runtime> <version> <runtime cgroup setting> <kubelet cgroupDriver setting|unset> <pod yes|no> [feature gate]
run_case() {
  local name="$1" rt="$2" ver="$3" rtdriver="$4" kdriver="$5" pod="$6" gate="${7:-}"
  [[ "$name" =~ $filter ]] || return 0
  cdir="$out/$name"; mkdir -p "$cdir"
  echo "=== $name: $rt $ver (runtime: $rtdriver, kubelet config: $kdriver)"
  stop_all

  case "$rt" in
    containerd) start_containerd "$ver" "$([ "$rtdriver" = systemd ] && echo true || echo false)" ;;
    cri-o)      start_crio "$ver" "$rtdriver" ;;
    cri-dockerd) start_cri_dockerd "$ver"; rtdriver="$(docker info -f '{{.CgroupDriver}}' 2>/dev/null) (docker)" ;;
  esac
  local i; for i in $(seq 1 30); do crictl version > "$cdir/crictl-version.txt" 2>&1 && break; sleep 1; done

  # 1. Ask the runtime directly: does it implement the RuntimeConfig call?
  local rpc
  crictl runtime-config > "$cdir/crictl-runtime-config.txt" 2>&1
  if [ $? -eq 0 ]; then rpc="answered: $(grep -i 'cgroup driver' "$cdir/crictl-runtime-config.txt" | tr -s ' ' | cut -c1-60)"
  elif grep -qi unimplemented "$cdir/crictl-runtime-config.txt"; then rpc="Unimplemented"
  else rpc="error (see file)"; fi

  # 2. Standalone kubelet with a deliberately chosen cgroupDriver in its configuration.
  mkdir -p /var/lib/lab/kubelet /var/lib/lab/manifests
  cat > "$cdir/kubelet-config.yaml" <<YAML
apiVersion: kubelet.config.k8s.io/v1beta1
kind: KubeletConfiguration
containerRuntimeEndpoint: unix://$sock
staticPodPath: /var/lib/lab/manifests
address: 127.0.0.1
failSwapOn: false
authentication:
  anonymous:
    enabled: true
  webhook:
    enabled: false
authorization:
  mode: AlwaysAllow
YAML
  [ "$kdriver" = unset ] || echo "cgroupDriver: $kdriver" >> "$cdir/kubelet-config.yaml"
  [ -z "$gate" ] || printf 'featureGates:\n  %s: %s\n' "${gate%%=*}" "${gate##*=}" >> "$cdir/kubelet-config.yaml"
  if [ "$pod" = yes ]; then
    cat > /var/lib/lab/manifests/probe.yaml <<YAML
apiVersion: v1
kind: Pod
metadata:
  name: probe
  namespace: default
spec:
  hostNetwork: true
  containers:
  - name: pause
    image: $PAUSE_IMAGE
YAML
  fi
  "$KUBELET" --config "$cdir/kubelet-config.yaml" --root-dir /var/lib/lab/kubelet --cert-dir /var/lib/lab/kubelet/pki --v=2 > "$cdir/kubelet.log" 2>&1 &
  kubelet_pid=$!

  local state="not healthy after 60 s"
  for i in $(seq 1 60); do
    if ! kill -0 "$kubelet_pid" 2>/dev/null; then wait "$kubelet_pid"; state="exited with code $?"; kubelet_pid=""; break; fi
    if curl -fsS -m 2 http://127.0.0.1:10248/healthz >/dev/null 2>&1; then state="running"; break; fi
    sleep 1
  done

  local logline effective="-" metric="-" podstate="-"
  logline="$(grep -o -E 'Using cgroup driver setting received from the CRI runtime|CRI implementation should be updated to support RuntimeConfig[^"]*' "$cdir/kubelet.log" | head -1)"
  if [ "$state" != running ]; then
    logline="$(grep '"command failed"' "$cdir/kubelet.log" | tail -1 | grep -o 'err="[^"]*' | cut -c6- | sed 's/, path: .*//' | cut -c1-200)"
  fi
  grep -i -E 'RuntimeConfig|cgroup driver|cgroupDriver' "$cdir/kubelet.log" | cut -c1-400 | head -20 > "$cdir/kubelet-cgroup-lines.txt"
  tail -5 "$cdir/kubelet.log" | cut -c1-500 > "$cdir/kubelet-last-lines.txt"

  if [ "$state" = running ]; then
    sleep 3
    curl -fsSk -m 10 https://127.0.0.1:10250/metrics > "$cdir/metrics.txt" 2>"$cdir/metrics.err"
    metric="$(grep '^kubelet_cri_losing_support' "$cdir/metrics.txt" | head -1)"; [ -n "$metric" ] || metric="absent"
    grep -E '^(# (HELP|TYPE) )?kubelet_cri_losing_support' "$cdir/metrics.txt" > "$cdir/metric-cri-losing-support.txt"
    effective="$(curl -fsSk -m 10 https://127.0.0.1:10250/configz | python3 -c 'import json,sys; print(json.load(sys.stdin)["kubeletconfig"].get("cgroupDriver"))' 2>/dev/null)"
    if [ "$pod" = yes ]; then
      podstate="no sandbox after 90 s"
      for i in $(seq 1 45); do
        if crictl ps --name pause --state Running -q 2>/dev/null | grep -q .; then podstate="container running"; break; fi
        sleep 2
      done
      crictl pods > "$cdir/crictl-pods.txt" 2>&1; crictl ps -a > "$cdir/crictl-ps.txt" 2>&1
      grep -i -E 'cgroupsPath|cgroup.*(invalid|expected|mismatch)|CreatePodSandbox.*fail|RunPodSandbox.*fail' "$cdir/kubelet.log" | cut -c1-600 | head -5 > "$cdir/pod-errors.txt"
      if [ "$podstate" != "container running" ] && [ -s "$cdir/pod-errors.txt" ]; then
        podstate="sandbox failed: runc rejected the cgroup path"
      fi
    fi
  fi
  printf '%s\t%s %s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$name" "$rt" "$ver" "$rtdriver" "$kdriver" "${gate:-none}" "$rpc" "$state" "${logline:-none}" "$effective" "$metric" "$podstate" >> "$summary"
  tail -1 "$summary"
  stop_all
}

{
  uname -r; grep PRETTY_NAME /etc/os-release
  echo "cgroup: $(stat -fc %T /sys/fs/cgroup)"
  "$KUBELET" --version; "$dl/crictl" --version; runc --version | head -1
  docker version -f 'docker {{.Server.Version}}' 2>/dev/null
} > "$out/host.txt" 2>&1

if [ "${CASESET:-rc}" = pr ]; then
  # A kubelet built from the pull request that turns the fallback off (LegacyCgroupDriverFallback).
  #        name                          runtime      version  runtime-driver kubelet-setting pod  gate
  run_case pr-containerd-2.4-driver-set  containerd   2.4.3    systemd        systemd         no
  run_case pr-containerd-2.4-unset       containerd   2.4.3    systemd        unset           yes
  run_case pr-containerd-1.7-unset       containerd   1.7.36   systemd        unset           no
  run_case pr-containerd-1.7-gate-on     containerd   1.7.36   systemd        systemd         yes  LegacyCgroupDriverFallback=true
  run_case pr-containerd-2.4-gate-on     containerd   2.4.3    systemd        cgroupfs        yes  LegacyCgroupDriverFallback=true
else
  #        name                          runtime      version  runtime-driver kubelet-setting pod
  run_case containerd-1.6-mismatch       containerd   1.6.39   systemd        cgroupfs        yes
  run_case containerd-1.7-mismatch       containerd   1.7.36   systemd        cgroupfs        yes
  run_case containerd-1.7-matching       containerd   1.7.36   systemd        systemd         yes
  run_case containerd-1.7-unset          containerd   1.7.36   systemd        unset           yes
  run_case containerd-2.0-mismatch       containerd   2.0.14   systemd        cgroupfs        yes
  run_case containerd-2.4-mismatch       containerd   2.4.3    systemd        cgroupfs        yes
  run_case containerd-2.4-cgroupfs       containerd   2.4.3    cgroupfs       systemd         yes
  run_case containerd-2.4-unset          containerd   2.4.3    systemd        unset           yes
  run_case crio-1.37-mismatch            cri-o        1.37.5   systemd        cgroupfs        no
  run_case cri-dockerd-0.3-mismatch      cri-dockerd  0.3.26   systemd        cgroupfs        no
  run_case cri-dockerd-0.4-mismatch      cri-dockerd  0.4.11   systemd        cgroupfs        no
fi

echo; column -t -s $'\t' "$summary" 2>/dev/null || cat "$summary"
