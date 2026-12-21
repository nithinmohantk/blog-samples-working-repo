# MoE expert routing traces

Sample for the dataa.dev article [Mixture of Experts in Large Language Models: Routing, 2026 Designs and Measured Expert Use in Qwen4-35B](https://www.dataa.dev/2026/12/21/mixture-of-experts-llm-routing-2026-designs-measured-expert-use-qwen4-35b/).

It records which experts the router of a Mixture-of-Experts model selects for every token in every layer, using llama.cpp's scheduler callback, and computes statistics over the result: load balance, how fast one token stream spreads over the experts, token-to-token locality, a cache simulation, differences between kinds of content, router weights and the effect of batching.

## Contents

| Path | What it is |
|---|---|
| `tool/moe-trace.cpp`, `tool/CMakeLists.txt` | `llama-moe-trace`, built as an extra example inside a llama.cpp checkout (written against tag `b13435`) |
| `prompts/` | Seven hand-written prompt documents: English and German prose, Python, C#, synthetic FHIR JSON, a worked arithmetic problem, SQL with a query plan |
| `analyze.py` | Statistics over one or more trace files (NumPy only) |
| `make_synthetic_trace.py` | Writes a made-up trace so `analyze.py` can be tried without a model |
| `reference_moe.py` | A readable NumPy MoE layer in the shape Qwen4 uses, with a test that the per-token and grouped forward passes agree |
| `tensor_inventory.py` | Sums the tensors of a GGUF by kind (routed experts, shared expert, router, attention, embeddings) |
| `ci.sh` | The whole run as GitHub Actions executes it |
| `results/qwen4-35b-a3b-ud-iq2-xxs/` | Output of the run on 21 December 2026: the full trace, metrics, tensor inventory, generated text and timing lines |

## Run it

```bash
# 1. build the tool inside a llama.cpp checkout of the same tag as your model support
git clone --depth 1 --branch b13435 https://github.com/ggml-org/llama.cpp.git
mkdir llama.cpp/examples/moe-trace && cp tool/* llama.cpp/examples/moe-trace/
echo 'add_subdirectory(moe-trace)' >> llama.cpp/examples/CMakeLists.txt
cmake -S llama.cpp -B build -DCMAKE_BUILD_TYPE=Release -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_TOOLS=OFF \
  -DLLAMA_BUILD_SERVER=OFF -DLLAMA_BUILD_APP=OFF -DLLAMA_OPENSSL=OFF
cmake --build build --target llama-moe-trace -j

# 2. one trace per document
for p in prompts/*.txt; do
  d=$(basename "$p" .txt)
  MOE_TRACE_OUT="trace-$d.csv" MOE_TRACE_DOC="$d" MOE_TRACE_TEXT="text-$d.txt" \
    ./build/bin/llama-moe-trace -m /path/to/model.gguf -f "$p" -n 600 -c 4096 -b 2048 -ub 2048 -t 4
done

# 3. statistics
python3 -m pip install numpy
python3 analyze.py --experts 256 --out metrics trace-*.csv

# without a model
python3 make_synthetic_trace.py synthetic.csv.gz && python3 analyze.py --experts 64 --out metrics-synthetic synthetic.csv.gz
python3 reference_moe.py
```

`--experts` is the model's expert count per layer; the tool prints it as `expert_count` when it starts. Keep `-b` and `-ub` at least as large as the longest prompt so that each prompt is one batch.

### Trace format

One CSV row per token and layer:

```
doc,phase,pos,layer,token_id,shared_gate,mass,id_0..id_{k-1},w_0..w_{k-1}
```

`phase` is `prompt` or `gen`. `mass` is the share of router probability held by the k selected experts before the weights are rescaled; `w_*` are the rescaled weights. `shared_gate` is the sigmoid gate of the shared expert, or -1 when the model has none.

## What was run

- GitHub Actions, hosted `ubuntu-latest` runner (4 vCPU, 16 GB, no GPU), 21 December 2026: <https://github.com/nithinmohantk/blog-samples-working-repo/actions/runs/50872384220>
- llama.cpp `b13435`, the tool built from source at that tag; prebuilt `b13435` binaries for the timing comparison
- Model: `unsloth/Qwen4-35B-A3B-GGUF`, `UD-IQ2_XXS` (two files, 21.8 GiB), loaded with `-lm mmap -lzm on`
- 6,323 tokens in seven documents (2,971 prompt, 3,352 generated), greedy decoding, plain completion without a chat template: 252,920 routing decisions

Headline figures (all in `results/.../metrics/metrics.json`):

| Measure | Value |
|---|---|
| Experts one token uses | 320 of 10,240 (3.1%) |
| Experts touched after 128 / 512 / 1,024 tokens of one document | 45.8% / 66.6% / 81.7% |
| Share of a token's experts also used by the previous token | 42.5% (uniform random: 3.1%) |
| Busiest expert in the median layer | 8.0x an even share |
| LRU cache hit rate at 5% / 20% / 50% of all experts | 46.9% / 81.4% / 96.3% |
| Router probability on the 8 selected experts | 10.1% |
| Prompt processing, router's experts against random expert ids | 31.9 against 22.2 tokens/s |
| Generation, router's experts against random expert ids | 8.00 against 7.90 tokens/s |

## Limits

- One model, one 2-bit quantisation, seven documents written for this test. Enough to show the shape of the behaviour, not to characterise rare experts or long sessions.
- The cache figures are a simulation of a plain least-recently-used policy over the traces. The expert cache in llama.cpp, which uses a more elaborate policy, was not run.
- Timing ran on shared cloud runners; compare ratios, not absolute speeds. `LLAMA_MOE_RANDOM_ROUTING=1` is a benchmark switch in the llama.cpp build and produces invalid output.
- The first run failed for two documents and left gaps in the last layer; both causes are fixed in the tool (every prompt token is marked as an output, and each document writes its own file).
- All prompts are hand-written. The FHIR resource is synthetic and describes no real person.
