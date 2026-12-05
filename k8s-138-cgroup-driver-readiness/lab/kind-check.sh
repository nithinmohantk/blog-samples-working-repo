#!/usr/bin/env bash
# Runs nodecheck.py against two kind clusters: one made with the current kind release and one made
# with an older kind release whose node image still ships containerd 1.7.
#   ./kind-check.sh <output-dir>
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
out="${1:?usage: kind-check.sh <output-dir>}"
OLD_KIND="${OLD_KIND:-v0.26.0}"
mkdir -p "$out" "$HOME/bin"
curl -fsSLo "$HOME/bin/kind-new" https://github.com/kubernetes-sigs/kind/releases/latest/download/kind-linux-amd64
curl -fsSLo "$HOME/bin/kind-old" "https://github.com/kubernetes-sigs/kind/releases/download/${OLD_KIND}/kind-linux-amd64"
chmod +x "$HOME/bin/kind-new" "$HOME/bin/kind-old"

for which in new old; do
  kind="$HOME/bin/kind-$which"; name="cg-$which"; dir="$out/kind-$which"; mkdir -p "$dir"
  "$kind" version > "$dir/kind-version.txt" 2>&1
  if ! "$kind" create cluster --name "$name" --wait 180s > "$dir/create.txt" 2>&1; then echo "create failed" >> "$dir/create.txt"; continue; fi
  ctx="kind-$name"
  kubectl --context "$ctx" get nodes -o wide > "$dir/nodes.txt" 2>&1
  node="$(kubectl --context "$ctx" get nodes -o jsonpath='{.items[0].metadata.name}')"
  kubectl --context "$ctx" get --raw "/api/v1/nodes/$node/proxy/metrics" | grep kubelet_cri_losing_support > "$dir/metric.txt" 2>&1
  docker exec "$node" sh -c 'grep -n -A3 "cgroupDriver\|SystemdCgroup" /var/lib/kubelet/config.yaml /etc/containerd/config.toml 2>/dev/null | head -20; journalctl -u kubelet --no-pager 2>/dev/null | grep -m3 -i -E "RuntimeConfig|cgroup driver setting"' | cut -c1-400 > "$dir/node-config-and-log.txt" 2>&1
  python3 "$here/nodecheck.py" --context "$ctx" --save-dir "$dir/saved" > "$dir/nodecheck.txt" 2>&1
  echo "exit=$?" >> "$dir/nodecheck.txt"
  python3 "$here/nodecheck.py" --context "$ctx" --format json > "$dir/nodecheck.json" 2>&1
  cat "$dir/nodecheck.txt"
  "$kind" delete cluster --name "$name" > /dev/null 2>&1
done
