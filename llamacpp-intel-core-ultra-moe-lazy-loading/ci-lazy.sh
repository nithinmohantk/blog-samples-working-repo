#!/usr/bin/env bash
# CPU-only check of --lazy-mode on a machine whose RAM is smaller than the model files.
# It does not measure GPU behaviour; it shows what the per-layer embedding table costs in memory and disk reads.
set -uo pipefail
TAG="${1:-b13435}"; QUANT="${2:-UD-IQ2_XXS}"; OUT="$GITHUB_WORKSPACE/${3:-out/lazy}"; mkdir -p "$OUT"
HERE="$(cd "$(dirname "$0")" && pwd)"
sudo apt-get install -y -qq aria2 >/dev/null 2>&1
W="$RUNNER_TEMP/w"; mkdir -p "$W/model" && cd "$W"
gh release download "$TAG" --repo ggml-org/llama.cpp -p "llama-$TAG-bin-ubuntu-x64.tar.gz" && tar xzf "llama-$TAG-bin-ubuntu-x64.tar.gz"
BIN="$W/llama-$TAG"; export LD_LIBRARY_PATH="$BIN"
t0=$(date +%s)
for n in 1 2; do
  f="Qwen4-35B-A3B-$QUANT-0000$n-of-00002.gguf"
  aria2c -q -x 8 -s 8 -d "$W/model" -o "$f" "https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/resolve/main/$QUANT/$f" || echo "download failed: $f"
done
{ echo "download seconds: $(( $(date +%s) - t0 ))"; ls -l "$W/model" | awk '{print $5, $9}' | sed "s#$W/##"; free -m | head -2; nproc; grep -m1 'model name' /proc/cpuinfo; "$BIN/llama-cli" --version 2>&1 | head -2; } > "$OUT/setup.txt"
M="$W/model/Qwen4-35B-A3B-$QUANT-00001-of-00002.gguf"
PROMPT="Explain in three sentences why memory-mapped files help when a model is larger than the available RAM."
COMMON=(-m "$M" -t 4 -c 2048 -n 128 --temp 0 --seed 1 -no-cnv --no-warmup --no-display-prompt -p "$PROMPT")
run() { # label, timeout, extra args
  local label="$1" limit="$2"; shift 2
  sync; echo 3 | sudo tee /proc/sys/vm/drop_caches >/dev/null
  python3 "$HERE/measure.py" "$label" "$OUT" "$limit" -- "$BIN/llama-completion" "${COMMON[@]}" "$@"
  grep -n -i -E 'lazy|per_layer|on demand|mmap|load_tensors|moe|engram|prompt eval time|eval time|total time|error|fail|killed' "$OUT/$label.log" | cut -c1-260 | head -60 > "$OUT/$label-lines.txt"
  sed -i "s#$W/##g" "$OUT/$label.log" "$OUT/$label-lines.txt"
}
run lazy-on-cold   900 -lm mmap -lzm on
# second run without dropping the page cache: how much of the first run's reading is reused
python3 "$HERE/measure.py" lazy-on-warm "$OUT" 900 -- "$BIN/llama-completion" "${COMMON[@]}" -lm mmap -lzm on
grep -n -i -E 'prompt eval time|eval time|total time' "$OUT/lazy-on-warm.log" | cut -c1-200 > "$OUT/lazy-on-warm-lines.txt"
run lazy-auto-cold 900 -lm mmap
run lazy-off-cold  900 -lm mmap -lzm off
run lazy-on-no-mmap 300 -lm none -lzm on
exit 0
