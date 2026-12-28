# VRAMBench — Episode 002 Benchmark Data, Demo Repo & Scripts

Four local coding models tested on one **8 GB laptop GPU** using **Aider** against a small Python CLI repository (`loglens`) with **three real Git tickets** (a bug fix, a refactor, and a new `--status` CLI feature).

Each attempt saw only the ticket description and a minimal visible test, then was graded against hidden unit tests. On the new feature ticket, **9 of 12** initial attempts passed the visible test—yet only **1 of those 9** actually fulfilled the ticket. Adding the two missing visible tests (`5xx`/`5XX` and rejecting `5x`/`abc`) on the **exact same ticket wording** moved real passes from **1/12 to 8/12**, and all **8 of 8** green attempts met the spec.

This folder includes the full raw JSON (with diffs and scrubbed logs), the `loglens` demo repository, tickets, hidden tests, reference solutions, and portable scripts to reproduce the run on your own machine.

---

## Test Hardware & Software

| Component | Spec |
| :--- | :--- |
| **GPU** | NVIDIA GeForce RTX 4060 Laptop GPU (`8,188 MiB` VRAM) |
| **System RAM** | 16 GB physical (`~14.9 GiB` usable) |
| **OS** | Linux |
| **Runtime** | Ollama `0.40.25` (`num_ctx=16384`) |
| **Editor / CLI** | Aider `0.86.2` (`whole` edit format, default `temperature=0`, max 3 correction rounds / 4 replies) |

---

## Results Summary (`4 models × 3 tickets × 3 attempts`)

### Round 1 — One visible test (`results/002-aider.json`)

| Model | Bug Fix | Refactor | New Feature | Time / Attempt | Key Failure Mode on Feature |
| :--- | :---: | :---: | :---: | :--- | :--- |
| **`gemma4:e4b`** | `3/3` | `3/3` | `0/3` | `10–18 s` | Always passed `5xx`, always failed uppercase `5XX` (visible test only checked `404`) |
| **`qwen3.5:4b`** | `3/3` | `3/3` | `0/3` | `15–46 s` | Class filter bugs |
| **`qwen3.5:9b`** | `3/3` | `3/3` | **`1/3`** | `26–94 s` | Class filter bugs in 2/3 attempts *(5/6 combined across Qwen 3.5 4B & 9B)* |
| **`qwen2.5-coder:7b`** | `3/3` | `1/3` | `0/3` | `12–70 s` | Wrote `cli.py` to the wrong folder instead of `loglens/cli.py` *(moved by hand: 2 refactors & 1 feature pass, counted as failures because the repo was left broken)* |

### Round 2 — Same ticket + 2 missing visible tests (`results/002-aider-more-tests.json`)

Same wording word-for-word, adding tests for `5xx`/`5XX` and rejecting `5x`/`abc`:

| Model | Before | After | Time / Attempt | Replies |
| :--- | :---: | :---: | :--- | :--- |
| **`gemma4:e4b`** | `0/3` | **`3/3`** | `19–33 s` | `1–2` |
| **`qwen3.5:9b`** | `1/3` | **`3/3`** | `75–181 s` | `3–4` |
| **`qwen3.5:4b`** | `0/3` | **`2/3`** | `41–106 s` | `2–4` *(the failed run fixed classes and broke exact `404`, caught by the test)* |
| **`qwen2.5-coder:7b`** | `0/3` | `0/3` | `74–105 s` | `4` *(wrong folder again)* |

- **Total feature passes:** `1/12 → 8/12` (`9` looked done / `1` was done → **`8` looked done / `8` were done**).
- No model passed by editing or deleting tests (`qwen2.5-coder:7b` added its own test twice without removing any).

---

## Folder Contents

```text
.
├── README.md
├── LICENSE                          # MIT License (scripts & demo repo)
├── DATA_LICENSE.md                  # CC BY 4.0 (benchmark JSON data)
├── demo/
│   ├── tickets.json                 # bug, refactor, feature, and feature-tests tickets
│   ├── repo/                        # Sample Python CLI (loglens) + base unittest suite
│   ├── hidden/                      # Hidden grading suites (run in read-only sandbox)
│   └── solution/                    # Reference solutions used by --check
├── scripts/
│   ├── run_aider.py                 # Portable harness: runs Aider in bwrap & grades hidden tests
│   ├── run_bench.py                 # Shared Ollama HTTP helper imported by run_aider.py
│   └── serve_ollama.sh              # Optional: launch an isolated Ollama copy on port 11435
└── results/
    ├── 002-aider.json               # Round 1 (36 attempts: 4 models x 3 tickets x 3 attempts)
    └── 002-aider-more-tests.json    # Round 2 (12 attempts: feature-tests rerun)
```

---

## How to Reproduce

Requirements: Linux, Python 3.10+, `git`, `bubblewrap` (`bwrap`), `prlimit`, NVIDIA GPU with `nvidia-smi`, Ollama, and Aider (`aider` on `PATH`, or pass `--aider /path/to/aider` / `AIDER_BIN`). No script downloads models automatically.

```bash
# 1. Confirm the demo repo fails each ticket and reference solutions pass all tests
python3 scripts/run_aider.py demo --check

# 2. Regrade the saved diffs in results/ without loading any model (works offline)
python3 scripts/run_aider.py demo --regrade --out results/002-aider.json
python3 scripts/run_aider.py demo --regrade --out results/002-aider-more-tests.json

# 3. Run your own models (defaults to http://127.0.0.1:11434)
python3 scripts/run_aider.py demo \
  --models gemma4:e4b qwen3.5:9b qwen3.5:4b qwen2.5-coder:7b \
  --tickets bug refactor feature \
  --attempts 3 \
  --out results/my-aider.json

# 4. Run the rerun ticket with the two extra visible tests
python3 scripts/run_aider.py demo \
  --models gemma4:e4b qwen3.5:9b \
  --tickets feature-tests \
  --attempts 3 \
  --out results/my-aider-more-tests.json
```

*Note:* If you run an isolated Ollama copy under `./ollama-local/` on port `11435` with `scripts/serve_ollama.sh`, pass `--host http://127.0.0.1:11435`.

---

## Known Limits & Transparency Notes

1. **Temperature 0:** All three attempts per model/ticket used Aider's default `temperature=0`, so repeated runs are very similar and are **not** three independent statistical samples.
2. **Small repo & ticket set:** One small CLI project (`loglens`) and three tickets illustrate real failure modes—they are **not** a general coding ranking.
3. **Post-hoc hidden test correction:** After inspecting the Round 1 outputs, our original hidden test suite was corrected because it required error messages on `stderr` only and rejected extra edge inputs not named in the ticket (`""`, `5xxx`, `4040`, `x5x`). Those extra edge checks are now tracked separately as `edge_failures` and do not decide pass/fail. Only **one** Round 1 outcome changed (`qwen3.5:9b`, `feature`, attempt 1: fail → pass). None of the 12 Round 1 implementations rejected all extra edge inputs, and in Round 2 `gemma4:e4b` still accepted unrequested values such as `4040`.
4. **Test overlap in Round 2:** In `feature-tests`, the two new visible tests intentionally overlap with the hidden suite—that overlap is exactly what Round 2 measures.

---

## Licenses

- **Code & Demo Repo (`scripts/`, `demo/`):** [MIT License](./LICENSE)
- **Benchmark Data (`results/*.json`):** [CC BY 4.0](./DATA_LICENSE.md)
