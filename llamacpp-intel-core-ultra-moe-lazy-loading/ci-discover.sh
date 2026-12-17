#!/usr/bin/env bash
# Records what a given llama.cpp build really offers: release assets, the help text for the memory-placement
# flags, and the size of the model files. Nothing here needs a GPU.
set -uo pipefail
TAG="${1:-b13435}"; OUT="${2:-out}"; mkdir -p "$OUT"
gh release view "$TAG" --repo ggml-org/llama.cpp --json tagName,publishedAt,isPrerelease,assets \
  --jq '{tag:.tagName,published:.publishedAt,prerelease:.isPrerelease,assets:[.assets[]|{name,size}]}' > "$OUT/release.json" || echo "release lookup failed" > "$OUT/release.json"
asset=$(jq -r '.assets[].name' "$OUT/release.json" | grep -E 'bin-ubuntu-x64\.(tar\.gz|zip)$' | grep -v -E 'vulkan|cuda|sycl|openvino|rocm' | head -1)
echo "linux asset: $asset" | tee "$OUT/linux.txt"
mkdir -p "$RUNNER_TEMP/llama" && cd "$RUNNER_TEMP/llama"
gh release download "$TAG" --repo ggml-org/llama.cpp -p "$asset" && { case "$asset" in *.zip) unzip -q "$asset";; *) tar xzf "$asset";; esac; }
find . -maxdepth 3 -type f \( -name 'llama' -o -name 'llama-*' \) -perm -u+x | sort | head -40 > "$GITHUB_WORKSPACE/$OUT/binaries.txt"
BIN=$(find . -maxdepth 3 -type f -name 'llama-cli' | head -1); UNI=$(find . -maxdepth 3 -type f -name 'llama' | head -1)
cd "$GITHUB_WORKSPACE"
echo "llama-cli: $BIN  unified: $UNI" >> "$OUT/linux.txt"
D="$RUNNER_TEMP/llama"
if [ -n "$BIN" ]; then (cd "$D" && LD_LIBRARY_PATH="$(dirname "$BIN")" "$BIN" --version) > "$OUT/version.txt" 2>&1; (cd "$D" && LD_LIBRARY_PATH="$(dirname "$BIN")" "$BIN" --help) > "$OUT/help-cli.txt" 2>&1; fi
if [ -n "$UNI" ]; then (cd "$D" && LD_LIBRARY_PATH="$(dirname "$UNI")" "$UNI" --help) > "$OUT/help-unified.txt" 2>&1; (cd "$D" && LD_LIBRARY_PATH="$(dirname "$UNI")" "$UNI" cli --help) > "$OUT/help-unified-cli.txt" 2>&1; (cd "$D" && LD_LIBRARY_PATH="$(dirname "$UNI")" "$UNI" cli --list-devices) > "$OUT/list-devices.txt" 2>&1; fi
for f in "$OUT"/help-*.txt; do grep -n -A6 -E -- '--(load-mode|lazy-mode|cpu-moe|n-cpu-moe|n-cpu-ffn|moe-cache|override-tensor|fit|ple|shard|list-devices|device|gpu-layers|flash-attn|show-timings|perf|mmproj-auto|cache-type-k)' "$f" > "${f%.txt}-flags.txt" 2>/dev/null; done
git clone -q --depth 1 --branch "$TAG" https://github.com/ggml-org/llama.cpp "$RUNNER_TEMP/src" && { mkdir -p "$OUT/upstream"; cp "$RUNNER_TEMP/src/docs/moe-cache.md" "$OUT/upstream/" 2>/dev/null; ls "$RUNNER_TEMP/src/docs" "$RUNNER_TEMP/src/docs/backend" > "$OUT/upstream/docs-list.txt"; grep -n -i -E 'moe.cache|lazy|vulkan|sycl|cuda|mmap|pinned' "$RUNNER_TEMP/src/docs/moe-cache.md" | head -80 > "$OUT/upstream/moe-cache-grep.txt"; (cd "$RUNNER_TEMP/src" && git log -1 --format='%H %cI %s') > "$OUT/upstream/commit.txt"; }
for repo in unsloth/Qwen4-35B-A3B-GGUF ggml-org/Qwen3.8-Flash-Next-GGUF; do
  curl -sL "https://huggingface.co/api/models/$repo/tree/main?recursive=true" | jq -r '.[]|select(.type=="file")|"\(.size)\t\(.path)"' | sort -k2 > "$OUT/hf-$(echo $repo | tr / _).tsv" || true
done
{ nproc; free -g | head -2; df -h / /mnt 2>/dev/null; } > "$OUT/runner.txt"
