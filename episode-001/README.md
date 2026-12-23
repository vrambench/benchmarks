# VRAMBench — Episode 001 Benchmark Data & Scripts

Six local models tested on one **8 GB laptop GPU**. The fastest, `gemma4:e4b`, averaged **113 tokens per second** and passed 11 of 12 task attempts. The slowest, `deepseek-r1:14b`, did not fit in VRAM and ran at **11**. Updating Ollama from `0.22.0` to `0.40.25` made `qwen3.5:9b` **77% faster** with the same model file; models that already fit ran at about the same speed.

This repository includes the raw JSON behind the results table and the scripts to run the same tests on your own card. These results come from one laptop and four small tasks, so read them as a measurement, not a general ranking.

---

## Test Hardware & Software

| Component | Spec |
| :--- | :--- |
| **GPU** | NVIDIA GeForce RTX 4060 Laptop GPU (`8,188 MiB` VRAM) |
| **System RAM** | 16 GB physical (`~14.9 GiB` usable) |
| **OS / Kernel** | Linux (`7.2.15-76070215-generic`) |
| **NVIDIA Driver** | `595.104.02` |
| **Runtime** | Ollama `0.40.25` (compared against `0.22.0` for the upgrade control) |

---

## Results Summary (`Ollama 0.40.25`, `num_ctx=8192`)

Speed values are averages of **3 measured runs** after warmup (from `results/001-speed-final.json`). Task pass counts are from **3 attempts per task using each model's default sampling settings** (`results/001-tasks-x3.json`, 12 attempts total per model).

| Model | Avg Speed (`tok/s`) | Avg VRAM (`MiB`, incl. desktop idle) | GPU Offload Note | Round 1 (`temp=0`, 1 run) | Round 2 (`defaults`, 3 runs) | Avg Task Time (Round 2) |
| :--- | --: | --: | :--- | :---: | :---: | --: |
| **`gemma4:e4b`** | **113.1** *(range: 108–137 across 7 runs)* | `4,707` | Engine log splits **`~3.0 GB` GPU / `~2.7 GB` RAM by design** (API reports `100%`) | `2/4` | **`11/12`** | `8.3 s` |
| **`qwen3.5:4b`** | `71.7` | `4,050` | `100%` GPU | `3/4` | `6/12` | `47.3 s` |
| **`qwen3.5:9b`** | `42.7` | `6,558` | `100%` GPU *(was `24.8 tok/s` / `71.6%` GPU on Ollama `0.22.0`)* | `2/4` | `7/12` | `83.8 s` |
| **`qwen2.5-coder:7b`** | `51.8` | `5,094` | `100%` GPU | `2/4` | `4/12` (`3/3` log parser) | `3.3 s` |
| **`dolphin-llama3:latest`** | `51.9` | `5,494` | `100%` GPU *(capped at `8,192` ctx; `16,384` skipped)* | `0/4` | — *(not in Round 2)* | — |
| **`deepseek-r1:14b`** | `11.2` | `6,608` | `62.2%` GPU (`RAM spill`) | `1/4` (`timeout` on parser) | — *(not in Round 2)* | — |

### Controlled Runtime Upgrade Check (`num_ctx=4096`, identical `qwen3.5:9b` GGUF digest)
- **Ollama `0.22.0`** (`results/001-speed.json`): `24.78 tok/s` avg (`71.6%` GPU)
- **Ollama `0.40.25`** (`results/001-control-old-9b.json`): **`43.77 tok/s` avg (`100%` GPU)** — **`+76.6%` faster** with zero hardware change.

---

## Repository Contents

```text
.
├── README.md
├── LICENSE                    # MIT License (scripts)
├── DATA_LICENSE.md            # CC BY 4.0 (benchmark JSON data)
├── scripts/
│   ├── run_bench.py           # Speed, TTFT, VRAM & GPU offload benchmark
│   ├── run_tasks.py           # 4 automated tasks graded inside bubblewrap (bwrap)
│   ├── summarize.py           # Prints averages & flags >10% spread
│   └── serve_ollama.sh        # Optional: launch an isolated Ollama copy on port 11435
└── results/
    ├── 001-speed-final.json      # Consolidated Ollama 0.40.25 speed/VRAM (6 models x 3 ctx x 3 runs)
    ├── 001-speed-v0.40.25.json   # First full pass; setups with >10% spread were repeated
    ├── 001-rerun-a.json          # Those repeats
    ├── 001-rerun-b.json          # Those repeats
    ├── 001-speed.json            # Ollama 0.22.0 baseline ("before" upgrade)
    ├── 001-control-old-9b.json   # Old qwen3.5:9b weights re-run on Ollama 0.40.25
    ├── 001-tasks.json            # Round 1 (1 attempt, temperature=0, 6 models)
    └── 001-tasks-x3.json         # Round 2 (3 attempts, model defaults, 4 models)
```

---

## How to Reproduce

Requirements: Linux, Python 3.10+, NVIDIA GPU with `nvidia-smi`, Ollama (and `bubblewrap` / `bwrap` + `prlimit` for sandboxed code grading in `run_tasks.py`). None of the scripts download models automatically.

```bash
# 1. Summarize the included speed results
python3 scripts/summarize.py results/001-speed-final.json

# 2. Run speed & VRAM benchmarks on your own installed models (defaults to http://localhost:11434)
python3 scripts/run_bench.py \
  --models qwen3.5:4b qwen3.5:9b gemma4:e4b \
  --ctx 4096 8192 16384 \
  --runs 3 \
  --out results/my-speed.json

# 3. Preview without loading any model
python3 scripts/run_bench.py --models qwen3.5:9b --dry-run --out results/preview.json

# 4. Run the 4 automated tasks (3 attempts each, model defaults)
python3 scripts/run_tasks.py \
  --models gemma4:e4b qwen3.5:9b qwen3.5:4b qwen2.5-coder:7b \
  --attempts 3 \
  --out results/my-tasks-x3.json
```

*Note:* If you prefer testing a separate Ollama binary without touching the system service, `scripts/serve_ollama.sh` starts one placed under `./ollama-local/` on port `11435` (pass `--host http://127.0.0.1:11435` to the Python scripts).

---

## Known Limits & Notes

1. **Single laptop:** All results come from one RTX 4060 Laptop GPU on Linux. Desktop cards, different drivers, quantization levels, and background VRAM usage will produce different numbers.
2. **Small task set:** Only **4 short automated tasks** were tested (Nginx log parsing, interval merge without mutating nested input, schedule arithmetic, JSON extraction). These show concrete behaviors and failure modes—they are **not** a comprehensive LLM ranking.
3. **`gemma4:e4b` speed variance & memory reporting:** Across 7 runs at `num_ctx=8192`, `gemma4:e4b` measured `107.6, 114.6, 117.2` (the 3 runs averaged as `113.1`) plus `119.7, 127.3, 131.8, 136.4 tok/s` in follow-up checks (a live recording hit `136.7`). Response length (`256` vs `1,000` tokens) did not explain the spread. Those four follow-up values and the live one were read from the terminal, so they have no JSON file here. Always quote `113 tok/s` alongside its **`108–137 tok/s`** range. Also note Ollama's API reports `gpu_percent: 100` for `gemma4:e4b` while the engine log allocates `~3.0 GB` (`CUDA0`) and `~2.7 GB` (`CUDA_Host` RAM) by design.
4. **Why `gemma4:e4b` shows `3.0 GB` in the log but `4,707 MiB` on the card:** the log line `CUDA0 model buffer size = 3018.87 MiB` is only the text model. The rest of what the same log reports at `num_ctx=8192` is the image and audio encoder (`945.51 MiB`, plus a `143.65 MiB` compute buffer), a small draft model (`79.05 MiB`), the context cache (`128 + 40 MiB`) and a `110.09 MiB` compute buffer. The desktop itself was using `76 MiB`. What is left over is CUDA overhead that the log does not itemize.
5. **Total VRAM:** `vram_mb` is total GPU memory reported by `nvidia-smi`, including desktop idle (`vram_idle_mb`).
6. **Sampling difference between rounds:** Round 1 (`001-tasks.json`) used `temperature=0` and `seed=42`; Round 2 (`001-tasks-x3.json`) used each model's default sampling settings with per-attempt seeds.

---

## Licenses

- **Code (`scripts/`):** [MIT License](./LICENSE)
- **Benchmark Data (`results/*.json`):** [CC BY 4.0](./DATA_LICENSE.md)
