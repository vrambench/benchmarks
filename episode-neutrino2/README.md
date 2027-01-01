# VRAMBench — Neutrino 2 on 8 GB of VRAM

One 26B model squeezed into a 4.8 GB file, tested on one **8 GB laptop GPU** and compared with Gemma 4 E4B on the same day. Model: **Neutrino-2 by Fermion Research** ([model card](https://huggingface.co/FermionResearch/Neutrino-2)), run with `fermion-research 0.3.46`, no network access.

| | Neutrino 2 (26B, 4.8 GB) | Gemma 4 E4B |
| :--- | :---: | :---: |
| Average speed, 3 runs, 256 tokens | 96 tok/s (67 without its draft head) | **113 tok/s** |
| GPU memory, peak in the speed test | 6.4 GB | **4.7 GB** |
| 4 tasks × 3 attempts, graded by a script | **12/12** | 11/12 |
| "New feature" ticket from episode 002, hidden tests, 3 attempts | **3/3** | 0/3 |
| "Bug" and "cleanup" tickets from episode 002, 3 attempts each | 6/6 | 6/6 |
| 9 codes hidden in three 3,200-line logs | **9/9** | 6/9 |

On the same 4 tasks, Qwen 3.5 9B got 7/12 (episode 001).

## What went wrong
- **Thinking off, it can get stuck.** 3 of 16 answers fell into a loop, repeating the same characters. With thinking on, which is the default: 0 of 16. See `results/004-neutrino2-loops.json`.
- It needs its own app: part of the runtime ships as a compiled binary, and the model has its own license (Fermion Community License 1.1). Check it before commercial use.

## Read this before quoting the numbers
- One laptop (RTX 4060 Laptop GPU, 8 GB, 16 GB of RAM, Linux) and a handful of small tasks. 12/12 against 11/12 is one task of difference. It shows concrete cases; it does not rank models.
- Tasks use each model's default sampling and one seed per attempt. The coding ticket uses temperature 0, so its three attempts are very similar to each other.
- Long input: three generated logs of 3,200 lines with three planted codes each. Neutrino 2 found 9 of 9 (73,751 tokens per log, 46–53 s to the first word), Gemma 4 found 6 of 9 (about 111,790 tokens per log, 40–48 s to the first word). With 1,000 lines both found 9 of 9. One run per log.
- System memory (not GPU memory): both servers keep earlier long inputs in RAM. With 1,000-line logs sent one after another, the Neutrino 2 server went from 3.9 GB to 4.6 and 5.2 GB after two logs (we stopped there), and the Gemma 4 server (Ollama) from 0.7 GB to 3.9 GB after six. See `results/004-ram-growth.json`. In the 3,200-line runs with Neutrino 2 and a browser open, available memory dropped to 7 MB. Restarting the server gave it back.

Task prompts and grading scripts are in [episode 001](../episode-001/); the ticket, the sample project and the hidden tests are in [episode 002](../episode-002/).
