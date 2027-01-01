# VRAMBench

Test data and scripts from the VRAMBench channel: local AI measured on a laptop GPU with 8 GB of memory, on Linux. Real hardware, real numbers, our mistakes included.

| Episode | What was measured |
| :--- | :--- |
| [001 — 6 local LLMs on 8 GB of VRAM](episode-001/) | Speed, GPU memory, context from 4K to 16K, and 4 tasks graded by a script |
| [002 — Local coding on 8 GB of VRAM](episode-002/) | 4 models × 3 real Git tickets (bug, refactor, feature) graded with hidden tests, plus a rerun adding the 2 missing visible tests |
| [Neutrino 2 — a 26B model in 4.8 GB](episode-neutrino2/) | Speed, memory, the same 4 tasks, the episode 002 feature ticket and how often it gets stuck, next to Gemma 4 on the same day |

Got different numbers? Open an issue with your GPU, the model, your `eval rate` from `ollama run --verbose`, and your `ollama --version`.

Scripts are under the MIT License. Benchmark data is under CC BY 4.0.
