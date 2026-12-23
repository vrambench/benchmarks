#!/usr/bin/env python3
"""Averages and spread for one or more JSON files from run_bench.py.

  python3 scripts/summarize.py results/001-speed-final.json

Marks with '!' every setup whose spread (max-min)/mean is over 10%: treat those
numbers with care and repeat them.
"""
import collections, json, statistics as st, sys

for path in sys.argv[1:]:
    d = json.load(open(path, encoding="utf8"))
    print(f"\n{path}  Ollama {d['meta']['ollama']}  {d['meta']['started']}")
    groups = collections.defaultdict(list)
    for r in d["results"]:
        groups[r["model"], r["num_ctx"]].append(r)
    print(f"{'':2}{'model':24}{'ctx':>6}{'tok/s':>7}{'min':>7}{'max':>7}{'ttft':>6}{'resp':>7}{'vram':>6}{'gpu%':>6}{'MB':>7}{'free RAM':>9}{'T':>4}")
    for (m, c), v in groups.items():
        t = [r["tokens_per_s"] for r in v]
        ans = [r["ttft_answer_s"] for r in v if r["ttft_answer_s"] is not None]
        flag = "!" if (max(t) - min(t)) / st.mean(t) > 0.10 else ""
        print(f"{flag:2}{m:24}{c:>6}{st.mean(t):>7.1f}{min(t):>7.1f}{max(t):>7.1f}{st.mean(r['ttft_s'] for r in v):>6.2f}"
              f"{(f'{st.mean(ans):.1f}' if ans else '-'):>7}{max(r['vram_mb'] for r in v):>6}{v[-1]['gpu_percent']:>6.0f}{v[-1]['model_size_mb']:>7}"
              f"{min(r['free_ram_mb'] for r in v):>9}{max(r['gpu_temp_c'] for r in v):>4}")
    for e in d["errors"]:
        print(f"X {e['model']:24}{e['num_ctx']:>6}  {'skipped' if e['skipped'] else 'ERROR'}: {e['error'][:110]}")
