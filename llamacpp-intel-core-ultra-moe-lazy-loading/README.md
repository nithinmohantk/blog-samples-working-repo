# llama.cpp on an Intel Core Ultra 7 268V: expert offload and SSD-backed embeddings

Sample for two articles:

- [llama.cpp on a 64 GB Intel Laptop: Twelve Placement Configurations for Qwen4-35B, Measured](https://www.dataa.dev/2026/12/18/llama-cpp-64gb-intel-laptop-twelve-placement-configurations-qwen4-35b-measured/)
- [Beyond VRAM: Qwen4-35B on an Intel Core Ultra 7 268V with llama.cpp, Expert Offload and SSD-Backed Embeddings](https://www.dataa.dev/2026/12/17/beyond-vram-qwen4-35b-intel-core-ultra-7-268v-llama-cpp-expert-offload-ssd-backed-embeddings/).

| Path | Purpose |
|---|---|
| `Invoke-PlacementBench.ps1` | Windows (PowerShell 5.1 or 7): runs one model through twelve placement configurations and records speed, working set, GPU shared memory and disk reads |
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

### Dell Pro Max 14, Core Ultra 7 265H, Arc 140T, 64 GB, Windows 11 Pro build 26300 (18 December 2026)

llama.cpp b13435 Vulkan, UD-Q4_K_XL (23,574 MiB plus the 10.7 GiB table), 30-token prompt, up to 256 tokens,
`-t 6 -c 4096`, Balanced power mode on mains, 48,279 MiB free at the start. Median of 3 runs.
Raw data: `results/dell-pro-max-14-265h/` (summary, machine description, all 36 logs).

| Id | Configuration | Generation t/s | Prompt t/s | Load s | Peak working set MiB | Peak GPU shared MiB |
|---|---|---|---|---|---|---|
| B | default, `--fit` decides | 14.32 | 39.7 | 27.7 | 46,493 | 23,549 |
| I | `-ngl all` | 14.28 | 42.3 | 26.7 | 46,492 | 23,548 |
| E | `-ngl all -ncmoe 20` | 10.70 | 22.8 | 16.5 | 33,713 | 14,158 |
| G | `-ngl all -cmoe --moe-cache-fit` (picked 10,134 MiB) | 10.33 | 28.6 | 27.9 | 36,241 | 36,047 |
| D | `-ngl all -ncmoe 30` | 10.18 | 18.9 | 12.4 | 26,170 | 8,782 |
| L | `-ngl all -cmoe -lm none` | 9.86 | 47.0 | 37.4 | 34,987 | 23,809 |
| A | `-ngl 0` | 9.34 | 12.7 | 4.3 | 16,837 | 640 |
| C | `-ngl all -cmoe` | 9.33 | 17.1 | 7.6 | 18,249 | 3,126 |
| H | C with `-lzm off` | 9.33 | 17.0 | 8.8 | 18,457 | 3,126 |
| J | C with `--moe-cache-mib 4096` | 5.98 | 4.5 | 9.6 | 22,998 | 7,251 |
| K | C with `--moe-cache-mib 1024 --moe-cache-cpu-share 0.5` | 5.94 | 17.0 | 8.3 | 19,914 | 4,156 |
| F | C with `--moe-cache-mib 1024` | 3.86 | 16.6 | 10.3 | 19,925 | 4,156 |

An earlier pass with 4 threads and less free memory is in `summary-first-run-4-threads.csv` (A 7.96, B 13.82, C 9.24 t/s).
The `ReadFromDiskMiB` column counts explicit reads only and does not reflect memory-mapped access.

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

The 268V figures are one run; the MoE cache and automatic fit were measured only on the 265H. SYCL and OpenVINO inference were not run.
The Linux test has no GPU and measures only the effect of lazy reading on memory and disk.
The benchmark script is smoke-tested on a hosted Windows machine under PowerShell 5.1 and 7 with the CPU package and a 0.6B model.
