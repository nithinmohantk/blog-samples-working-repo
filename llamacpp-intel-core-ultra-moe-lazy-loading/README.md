# llama.cpp on an Intel Core Ultra 7 268V: expert offload and SSD-backed embeddings

Sample for the article [Beyond VRAM: Qwen4-35B on an Intel Core Ultra 7 268V with llama.cpp, Expert Offload and SSD-Backed Embeddings](https://www.dataa.dev/2026/12/17/beyond-vram-qwen4-35b-intel-core-ultra-7-268v-llama-cpp-expert-offload-ssd-backed-embeddings/).

| Path | Purpose |
|---|---|
| `Invoke-PlacementBench.ps1` | Windows: runs one model through eight placement configurations and records speed, working set, GPU shared memory and disk reads |
| `measure.py` | Linux: runs a command and samples its resident memory (anonymous and file-backed), disk reads and major faults from `/proc` |
| `ci-lazy.sh` | Linux, CPU only: `--lazy-mode` on, auto and off with a model larger than the machine's RAM |
| `ci-discover.sh` | Records the release assets, the help text of the placement flags and the model file sizes |
| `results/` | What those scripts recorded, and the first run on the 268V |

## Run the benchmark on Windows

Download a llama.cpp Windows package (Vulkan, SYCL or CPU) and the model, then:

```powershell
.\Invoke-PlacementBench.ps1 `
  -LlamaDir C:\dev\llama-vulkan `
  -Model C:\models\qwen4\UD-IQ3_XXS\Qwen4-35B-A3B-UD-IQ3_XXS-00001-of-00002.gguf `
  -Repeat 3
```

`-DryRun` prints the commands without running them, and `-Only 'C-gpu-all-cpu-moe','E-ncmoe-20'` runs a subset.
The script downloads nothing and writes only to its output folder (`summary.csv`, one log per run, `machine.txt`).
Close other applications first: on an integrated GPU they share the memory being measured.

## Results

### Core Ultra 7 268V, Arc 140V, 32 GB, Windows 11 (17 December 2026)

llama.cpp b13435 (0c93da0d7), official Vulkan package, `unsloth/Qwen4-35B-A3B-GGUF:UD-IQ3_XXS`, one prompt,
other applications open. Flags: `--load-mode mmap --lazy-mode on -ot per_layer_token_embd=CPU --gpu-layers all
--n-cpu-moe 20 --ctx-size 4096 --batch-size 512 --ubatch-size 128 --flash-attn auto --fit on`.

| | |
|---|---|
| Generation | 9.7 tokens/s |
| Prompt (a few tokens) | 3.1 tokens/s |
| CPU / GPU / NPU utilisation | 98-99% / 100% / 0% |
| Memory in use | 31.4-31.5 of 31.7 GB |
| Disk active time | 17-40% during generation |
| `--list-devices` | `Vulkan0: Intel(R) Arc(TM) 140V GPU (16GB) (18502 MiB, 17734 MiB free)` |

Figures are from the llama.cpp timing line and Windows Task Manager. This is one run, not a benchmark.

### Lazy loading on a 16 GB machine without a GPU (17 December 2026)

Hosted Linux runner, 4 vCPU (Xeon 6973P-C), 15,982 MiB RAM, b13435 CPU build, UD-IQ2_XXS
(shard 1: 11,326 MiB, n-gram table: 10,986 MiB), 21-token prompt, 127 tokens generated, `-t 4 -c 2048`.
Run: https://github.com/nithinmohantk/blog-samples-working-repo/actions/runs/50175032322 (results commit for 29cce5e).

| Run | Peak RSS | File-backed | Read from disk | Major faults | Swap | Prompt t/s | Generation t/s | Wall time |
|---|---|---|---|---|---|---|---|---|
| `-lm mmap -lzm on`, cold cache | 13,008 MiB | 11,341 MiB | 11,354 MiB | 236 | 0 | 17.28 | 6.12 | 64 s |
| same, warm cache | 13,008 MiB | 11,341 MiB | 0 MiB | 0 | 0 | 17.42 | 6.09 | 24 s |
| `-lm mmap` (lazy auto), cold | 13,008 MiB | 11,341 MiB | 11,354 MiB | 239 | 0 | 17.20 | 6.19 | 52 s |
| `-lm mmap -lzm off`, cold | 15,098 MiB | 14,589 MiB | 30,068 MiB | 461,115 | 852 MiB | 0.74 | 4.35 | 117 s |
| `-lm none -lzm on`, cold | 11,173 MiB (anonymous) | 25 MiB | 10,895 MiB | 241 | 0 | 16.60 | 5.93 | 52 s |

With lazy reading the disk reads equal the size of shard 1: the table was barely touched. With it off the
process read 30 GiB for a 21.8 GiB model, which means pages were read, evicted and read again.
The help text says lazy mode requires mmap; the last row shows the table was still not loaded with
`--load-mode none` in this build.

### Build b13435

`results/build-b13435/` holds the help text for the placement flags as printed by the binary, the Windows package
names, the executables in the Vulkan package and the model file sizes.

## Limits

The 268V figures are one run. The MoE cache, `--moe-cache-fit`, `--cpu-moe`, SYCL and OpenVINO inference were not run.
The Linux test has no GPU and measures only the effect of lazy reading on memory and disk.
The benchmark script was checked on a hosted Windows machine with the CPU package and a 0.6B model, not on the 268V.
