#!/usr/bin/env bash
# Builds llama-moe-trace against a llama.cpp tag, traces expert routing for the prompt files on the CPU,
# and compares generation speed with the router's own choices against random expert ids.
set -uo pipefail
TAG="${1:-b13435}"; QUANT="${2:-UD-IQ2_XXS}"; OUT="$GITHUB_WORKSPACE/${3:-out}"; NGEN="${4:-600}"
HERE="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$OUT/logs" "$OUT/text"
sudo apt-get install -y -qq aria2 >/dev/null 2>&1
W="$RUNNER_TEMP/w"; mkdir -p "$W/model" && cd "$W"

# 1. the tool, built from source at the same tag as the prebuilt binaries
git clone -q --depth 1 --branch "$TAG" https://github.com/ggml-org/llama.cpp.git src
mkdir -p src/examples/moe-trace && cp "$HERE"/tool/* src/examples/moe-trace/
sed -i 's/^    add_subdirectory(eval-callback)/    add_subdirectory(eval-callback)\n    add_subdirectory(moe-trace)/' src/examples/CMakeLists.txt
t0=$(date +%s)
cmake -S src -B build -DCMAKE_BUILD_TYPE=Release -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_TOOLS=OFF -DLLAMA_BUILD_SERVER=OFF -DLLAMA_BUILD_APP=OFF -DLLAMA_OPENSSL=OFF > "$OUT/logs/cmake.log" 2>&1
cmake --build build --target llama-moe-trace -j"$(nproc)" > "$OUT/logs/build.log" 2>&1; echo "build exit: $? in $(( $(date +%s) - t0 )) s" | tee "$OUT/setup.txt"
TRACE="$W/build/bin/llama-moe-trace"
tail -5 "$OUT/logs/build.log" > "$OUT/logs/build-tail.log"; rm -f "$OUT/logs/build.log"

# 2. prebuilt binaries for the timing comparison
gh release download "$TAG" --repo ggml-org/llama.cpp -p "llama-$TAG-bin-ubuntu-x64.tar.gz" && tar xzf "llama-$TAG-bin-ubuntu-x64.tar.gz"
BIN="$W/llama-$TAG"

# 3. the model
t0=$(date +%s)
for n in 1 2; do
  f="Qwen4-35B-A3B-$QUANT-0000$n-of-00002.gguf"
  aria2c -q -x 8 -s 8 -d "$W/model" -o "$f" "https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/resolve/main/$QUANT/$f" || echo "download failed: $f"
done
M="$W/model/Qwen4-35B-A3B-$QUANT-00001-of-00002.gguf"
{ echo "download seconds: $(( $(date +%s) - t0 ))"; ls -l "$W/model" | awk '{print $5, $9}'; free -m | head -2; nproc; grep -m1 'model name' /proc/cpuinfo; ls -l "$TRACE" | awk '{print $5, "llama-moe-trace"}'; } >> "$OUT/setup.txt"

# 4. what the file is made of
python3 -m pip -q install numpy >/dev/null 2>&1
PYTHONPATH="$W/src/gguf-py" python3 "$HERE/tensor_inventory.py" "$OUT/tensor-inventory.csv" "$W"/model/*.gguf > "$OUT/logs/inventory.log" 2>&1 || echo "inventory failed" >> "$OUT/setup.txt"

# 5. traces, one process per document
for p in "$HERE"/prompts/*.txt; do
  doc="$(basename "$p" .txt)"
  MOE_TRACE_OUT="$W/trace-$doc.csv" MOE_TRACE_DOC="$doc" MOE_TRACE_TEXT="$OUT/text/$doc.txt" \
    timeout 1500 "$TRACE" -m "$M" -t "$(nproc)" -c 4096 -b 2048 -ub 2048 -n "$NGEN" -f "$p" -lm mmap -lzm on > "$OUT/logs/trace-$doc.log" 2>&1
  rc=$?
  echo "$doc exit $rc: $(grep -h 'moe-trace:' "$OUT/logs/trace-$doc.log" | tail -1)" | tee -a "$OUT/setup.txt"
  if [ "$rc" = 0 ]; then cat "$W/trace-$doc.csv" >> "$OUT/trace.csv"; else tail -15 "$OUT/logs/trace-$doc.log" | cut -c1-300 > "$OUT/logs/trace-$doc-tail.txt"; fi
  grep -h -E 'moe-trace:|error|n_expert|expert' "$OUT/logs/trace-$doc.log" | cut -c1-240 | head -30 > "$OUT/logs/trace-$doc-lines.txt"
  rm -f "$OUT/logs/trace-$doc.log"
done
wc -l "$OUT/trace.csv" | awk '{print "trace rows:", $1}' >> "$OUT/setup.txt"
gzip -9 "$OUT/trace.csv"
E="$(grep -h -o 'expert_count=[0-9]*' "$OUT"/logs/trace-*-lines.txt | head -1 | cut -d= -f2)"
python3 "$HERE/analyze.py" --experts "${E:-256}" --out "$OUT/metrics" \
  --groups "01-prose-architecture=prose,06-prose-german=prose,05-reasoning-maths=prose,02-code-python=code,03-code-csharp=code,04-fhir-json=structured,07-sql-logs=structured" \
  "$OUT/trace.csv.gz" > "$OUT/logs/analyze.log" 2>&1 || echo "analyze failed" >> "$OUT/setup.txt"

# 6. generation speed: the router's experts against random experts (the build's benchmark switch), page cache warm
export LD_LIBRARY_PATH="$BIN"
PROMPT="$(head -c 1200 "$HERE/prompts/01-prose-architecture.txt")"
COMMON=(-m "$M" -t "$(nproc)" -c 4096 -n 160 --temp 0 --seed 1 -no-cnv --no-warmup --no-display-prompt -lm mmap -lzm on -p "$PROMPT")
for i in 1 2 3; do
  for mode in router random; do
    if [ "$mode" = random ]; then export LLAMA_MOE_RANDOM_ROUTING=1; else unset LLAMA_MOE_RANDOM_ROUTING; fi
    timeout 900 "$BIN/llama-completion" "${COMMON[@]}" > "$OUT/logs/speed-$mode-$i.log" 2>&1
    echo "$mode $i exit $?: $(grep -h -E '(^|[^t] )eval time' "$OUT/logs/speed-$mode-$i.log" | grep -v 'prompt eval' | tail -1 | cut -c1-160)" | tee -a "$OUT/speed.txt"
    grep -h -E 'random routing|prompt eval time|eval time|total time' "$OUT/logs/speed-$mode-$i.log" | cut -c1-200 > "$OUT/logs/speed-$mode-$i-lines.txt"
    rm -f "$OUT/logs/speed-$mode-$i.log"
  done
done
unset LLAMA_MOE_RANDOM_ROUTING
free -m | head -2 >> "$OUT/speed.txt"
sed -i "s#$W/##g" "$OUT"/setup.txt "$OUT"/logs/*.txt 2>/dev/null
exit 0
