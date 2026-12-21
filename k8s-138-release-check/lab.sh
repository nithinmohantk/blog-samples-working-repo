#!/usr/bin/env bash
# Checks against a real Kubernetes v1.38.0 control plane and node (kind), with the last v1.37 kubectl and
# the v1.38.0 kubectl. Every step writes a file under the output directory and the script carries on after
# a failed step, so one surprise does not hide the rest.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
out="${1:?usage: lab.sh <output-dir>}"; mkdir -p "$out"
k_new="${KUBECTL_NEW:?path to kubectl v1.38.0}"; k_old="${KUBECTL_OLD:?path to the last v1.37 kubectl}"
prev="$here/../k8s-138-upgrade-readiness"
record() { local file="$out/$1"; shift; { echo "\$ $*"; "$@" 2>&1; echo "exit=$?"; } > "$file"; }

# 1. Static checks: this folder's scanner and the preview scanner, unchanged, on its own fixtures
( cd "$here" && python -m pytest -q tests ) > "$out/pytest-relcheck.txt" 2>&1
python "$here/relcheck.py" "$here/fixtures/before" > "$out/relcheck-before.txt" 2>&1; echo "exit=$?" >> "$out/relcheck-before.txt"
python "$here/relcheck.py" "$here/fixtures/after"  > "$out/relcheck-after.txt" 2>&1;  echo "exit=$?" >> "$out/relcheck-after.txt"
( cd "$prev" && python -m pytest -q ) > "$out/pytest-k138check.txt" 2>&1
( cd "$prev" && python -m k138check fixtures/before ) > "$out/k138check-before.txt" 2>&1; echo "exit=$?" >> "$out/k138check-before.txt"

# 2. A v1.38.0 node image: the published one if it exists, otherwise built from the release binaries
image="kindest/node:v1.38.0"
if docker pull -q "$image" > "$out/node-image.txt" 2>&1; then
  echo "source: published $image" >> "$out/node-image.txt"
else
  kind build node-image --type release v1.38.0 --image "$image" >> "$out/node-image.txt" 2>&1
  echo "source: built with kind build node-image --type release v1.38.0 (exit $?)" >> "$out/node-image.txt"
fi
docker image inspect "$image" --format '{{.Id}} {{.Created}}' >> "$out/node-image.txt" 2>&1

kind create cluster --name k138 --image "$image" --wait 240s > "$out/kind-create.txt" 2>&1 || { echo "kind failed" >> "$out/kind-create.txt"; kind export logs "$out/kind-logs" --name k138 > /dev/null 2>&1; exit 1; }
{
  kind version
  echo "--- new client"; "$k_new" version --client
  echo "--- old client"; "$k_old" version --client
  echo "--- server"; "$k_new" version -o json | python -c 'import json,sys; v=json.load(sys.stdin)["serverVersion"]; print(v["gitVersion"], v["gitCommit"], v["buildDate"])'
  echo "--- nodes"; "$k_new" get nodes -o wide
  echo "--- runtime"; docker exec k138-control-plane containerd --version
} > "$out/versions.txt" 2>&1

# 3. Feature gates as the API server reports them, and the ones the release removed
"$k_new" get --raw /metrics 2>/dev/null | grep '^kubernetes_feature_enabled' > "$out/feature-gates-all.txt"
grep -E 'name="(PodLevelResources|InPlacePodLevelResourcesVerticalScaling|ExcludeAdmissionWebhookVirtualResources|KubeletCgroupDriverFromCRI|LegacyCgroupDriverFallback|EvictionRequestAPI|DRAPartitionableDevices|DRADeviceTaints|WatchList|ExtendWebSocketsToKubelet|GenericWorkload|NodeSwap|PodSchedulingReadiness|DynamicResourceAllocation|CRDValidationRatcheting|KubeletTracing)"' "$out/feature-gates-all.txt" > "$out/feature-gates.txt"
wc -l < "$out/feature-gates-all.txt" > "$out/feature-gates-count.txt"

# 4. Kubelet: cgroup driver in use, and whether it is on the fallback
node="$("$k_new" get nodes -o jsonpath='{.items[0].metadata.name}')"
"$k_new" get --raw "/api/v1/nodes/$node/proxy/configz" \
  | python -c 'import json,sys; c=json.load(sys.stdin)["kubeletconfig"]; print(json.dumps({k: c.get(k) for k in ("cgroupDriver","failCgroupV1","memorySwap","failSwapOn")}, indent=1))' > "$out/kubelet-configz.txt" 2>&1
{ "$k_new" get --raw "/api/v1/nodes/$node/proxy/metrics" | grep -E '^kubelet_cri_losing_support' || echo "kubelet_cri_losing_support: not exposed (the runtime answers RuntimeConfig)"; } > "$out/kubelet-cri-metric.txt" 2>&1
docker exec k138-control-plane journalctl -u kubelet --no-pager 2>/dev/null | grep -i -m 3 -E 'RuntimeConfig|cgroup driver' | cut -c1-260 > "$out/kubelet-cgroup-log.txt"
docker exec k138-control-plane crictl runtime-config > "$out/crictl-runtime-config.txt" 2>&1

# 5. kuberc: beta file, stable file, and a stable file that keeps the old key
sed '0,/command: aws/s//name: aws/' "$prev/fixtures/after/kuberc" > "$out/kuberc-v1-with-name"
for client in new old; do
  bin="$k_new"; [ "$client" = old ] && bin="$k_old"
  record "kuberc-$client-v1beta1-name.txt" "$bin" --kuberc "$prev/fixtures/before/kuberc" get namespaces default
  record "kuberc-$client-v1-command.txt"   "$bin" --kuberc "$prev/fixtures/after/kuberc"  get namespaces default
  record "kuberc-$client-v1-name.txt"      "$bin" --kuberc "$out/kuberc-v1-with-name" get namespaces default
done

# 6. Removed environment variables: which protocol does exec use?
"$k_new" run shell --image=busybox:1.37.0 --restart=Never --command -- sleep 3600 > /dev/null 2>&1
"$k_new" wait --for=condition=Ready pod/shell --timeout=180s > /dev/null 2>&1
for client in new old; do
  bin="$k_new"; [ "$client" = old ] && bin="$k_old"
  for setting in unset false; do
    file="$out/exec-$client-websockets-$setting.txt"
    if [ "$setting" = false ]; then KUBECTL_REMOTE_COMMAND_WEBSOCKETS=false "$bin" exec shell -v=8 -- echo ok > "$file.raw" 2>&1; code=$?
    else "$bin" exec shell -v=8 -- echo ok > "$file.raw" 2>&1; code=$?; fi
    { echo "exit=$code"; echo "lines mentioning websocket: $(grep -ci 'websocket' "$file.raw")"; echo "lines mentioning spdy: $(grep -ci 'spdy' "$file.raw")"; grep -i -m 6 -E 'websocket|spdy' "$file.raw" | cut -c1-240; } > "$file"
    rm -f "$file.raw"
  done
done

# 7. Webhook rules that name review resources
record "webhooks-dry-run.txt" "$k_new" apply --dry-run=server -f "$prev/fixtures/before/webhooks.yaml"

# 8. Pod-level resources and in-place pod-level resize
"$k_new" create namespace reporting > /dev/null 2>&1
record "pod-level-apply.txt" "$k_new" apply -f "$prev/fixtures/before/report-worker.yaml"
"$k_new" apply -f "$here/manifests/resize-pod.yaml" > "$out/resize-apply.txt" 2>&1
"$k_new" wait --for=condition=Ready pod/resize-demo --timeout=180s >> "$out/resize-apply.txt" 2>&1
uid="$("$k_new" get pod resize-demo -o jsonpath='{.metadata.uid}')"
podcg() { docker exec k138-control-plane sh -c "d=\$(find /sys/fs/cgroup -maxdepth 6 -type d -name '*pod$(echo "$uid" | tr - _)*' | head -1); echo \"cpu.max=\$(cat \$d/cpu.max) memory.max=\$(cat \$d/memory.max)\""; }
state() { "$k_new" get pod resize-demo -o jsonpath='{"spec.resources="}{.spec.resources}{" status.resources="}{.status.resources}{" qos="}{.status.qosClass}{" restarts="}{.status.containerStatuses[*].restartCount}{" generation="}{.metadata.generation}{" observed="}{.status.observedGeneration}{"\n"}'; }
{
  echo "before: $(state)"; echo "before cgroup: $(podcg)"
  echo "\$ kubectl patch pod resize-demo --subresource resize (cpu limit 400m -> 800m, memory limit 128Mi -> 256Mi)"
  "$k_new" patch pod resize-demo --subresource resize --type merge -p '{"spec":{"resources":{"requests":{"cpu":"200m","memory":"96Mi"},"limits":{"cpu":"800m","memory":"256Mi"}}}}' 2>&1
  for i in 1 2 3 4 5 6; do sleep 5; echo "after ${i}x5s: $(state)"; echo "after ${i}x5s cgroup: $(podcg)"; done
  echo "conditions: $("$k_new" get pod resize-demo -o jsonpath='{range .status.conditions[*]}{.type}={.status}({.reason}) {end}')"
  echo "old client patch:"; "$k_old" patch pod resize-demo --subresource resize --type merge -p '{"spec":{"resources":{"requests":{"cpu":"200m","memory":"96Mi"},"limits":{"cpu":"600m","memory":"256Mi"}}}}' 2>&1
  sleep 10; echo "after old client: $(state)"; echo "cgroup: $(podcg)"
} > "$out/resize.txt" 2>&1
sleep 5
"$k_new" get pods -n reporting -o jsonpath='{range .items[*]}{.metadata.name}{" qosClass="}{.status.qosClass}{" podResources="}{.spec.resources}{"\n"}{end}' > "$out/pod-level-qos.txt" 2>&1

# 9. IP and CIDR validation: what the API server says about non-canonical values
record "ip-validation-dry-run.txt" "$k_new" apply --dry-run=server -f "$here/fixtures/before/workload.yaml"
record "ip-validation-canonical.txt" "$k_new" apply --dry-run=server -f "$here/fixtures/after/workload.yaml"

# 10. Removed discovery version and the OpenAPI v2 explain output
"$k_new" proxy --port=8765 > /dev/null 2>&1 & proxy=$!
sleep 3
for v in v2 v2beta1; do
  { echo "Accept: application/json;g=apidiscovery.k8s.io;v=$v;as=APIGroupDiscoveryList"; curl -s -o /dev/null -D - -H "Accept: application/json;g=apidiscovery.k8s.io;v=$v;as=APIGroupDiscoveryList" http://127.0.0.1:8765/apis | grep -i -E '^HTTP|^content-type'; } > "$out/discovery-$v.txt" 2>&1
done
kill "$proxy" 2>/dev/null
"$k_new" explain pod.spec.resources --output=plaintext-openapiv2 > "$out/explain-openapiv2.raw" 2>&1; { echo "exit=$?"; head -4 "$out/explain-openapiv2.raw" | cut -c1-240; } > "$out/explain-openapiv2.txt"; rm -f "$out/explain-openapiv2.raw"
"$k_new" get --raw /apis/metrics.k8s.io > "$out/metrics-api-group.txt" 2>&1; echo "exit=$?" >> "$out/metrics-api-group.txt"
"$k_new" api-versions | grep -E 'resource.k8s.io|scheduling.k8s.io|apidiscovery|coordination' > "$out/api-versions.txt" 2>&1

kind delete cluster --name k138 > /dev/null 2>&1

# 11. A removed feature gate: does a v1.38.0 control plane start with it?
start=$(date +%s)
timeout 420 kind create cluster --name gate --image "$image" --config "$here/manifests/gate-cluster.yaml" --retain --wait 30s > "$out/removed-gate-create.raw" 2>&1; code=$?
{
  echo "kind create exit=$code after $(( $(date +%s) - start )) s"
  grep -i -m 4 -E 'unrecognized feature gate|unknown feature|error' "$out/removed-gate-create.raw" | cut -c1-260
  echo "--- kubelet journal"; docker exec gate-control-plane journalctl -u kubelet --no-pager 2>/dev/null | grep -i -m 2 'unrecognized feature gate' | cut -c1-260
  echo "--- kube-apiserver log"; docker exec gate-control-plane sh -c 'cat /var/log/pods/kube-system_kube-apiserver-*/kube-apiserver/*.log 2>/dev/null' | grep -i -m 2 'feature gate' | cut -c1-260
} > "$out/removed-gate.txt" 2>&1
rm -f "$out/removed-gate-create.raw"
kind delete cluster --name gate > /dev/null 2>&1
ls "$out" | wc -l > "$out/file-count.txt"
exit 0
