#!/usr/bin/env python3
"""Measure Ollama models: speed, first token, VRAM and GPU/CPU split.

  python3 scripts/run_bench.py --models qwen3.5:9b --ctx 4096 8192 --out results/001.json
  ... --dry-run      show the plan without loading anything

For each model/context pair: unload everything, load the model, do one warmup
that does not count, then measure N times. Every request starts differently so
that Ollama's cache cannot distort the first token. A failure is saved under
"errors", never as a zero. This script does not download models.
"""
import argparse, datetime, json, platform, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path

PROMPT = ("Write a Python function that parses an Nginx access log, counts requests per IP address, "
          "and prints the ten most frequent addresses. Then explain how it handles malformed lines.")
MIN_FREE_RAM_MB = 2000
MAX_IDLE_VRAM_MB = 600


class Skip(Exception):
    pass


def post(host, path, body, timeout=600):
    req = urllib.request.Request(host + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout)


def get(host, path):
    with urllib.request.urlopen(host + path, timeout=10) as r:
        return json.load(r)


def gpu():
    out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.used,memory.total,temperature.gpu,driver_version",
                          "--format=csv,noheader,nounits"], capture_output=True, text=True, check=True).stdout
    name, used, total, temp, driver = [x.strip() for x in out.splitlines()[0].split(",")]
    return {"name": name, "used_mb": int(used), "total_mb": int(total), "temp_c": int(temp), "driver": driver}


def free_ram_mb():
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) // 1024
    raise RuntimeError("MemAvailable not found")


def on_battery():
    supplies = [p for p in Path("/sys/class/power_supply").glob("*/online")]
    return bool(supplies) and not any(p.read_text().strip() == "1" for p in supplies)


def unload_all(host):
    for m in get(host, "/api/ps")["models"]:
        post(host, "/api/generate", {"model": m["name"], "keep_alive": 0}).read()
    for _ in range(60):
        if not get(host, "/api/ps")["models"]:
            time.sleep(1)
            return
        time.sleep(0.5)
    raise RuntimeError("Ollama did not unload the models")


def generate(host, model, ctx, tokens, nonce, num_gpu=None):
    """One generation. ttft_s also counts thinking tokens; ttft_answer_s is the first token
    of the visible answer, or None if the token limit ran out while thinking."""
    body = {"model": model, "prompt": f"[{nonce}] {PROMPT}", "stream": True, "keep_alive": "5m",
            "options": {"num_ctx": ctx, "num_predict": tokens, "temperature": 0, "seed": 42,
                        **({} if num_gpu is None else {"num_gpu": num_gpu})}}
    start, first, answer, final = time.perf_counter(), None, None, None
    with post(host, "/api/generate", body) as r:
        for line in r:
            d = json.loads(line)
            if d.get("error"):
                raise RuntimeError(d["error"])
            if first is None and (d.get("response") or d.get("thinking")):
                first = time.perf_counter() - start
            if answer is None and d.get("response"):
                answer = time.perf_counter() - start
            if d.get("done"):
                final = d
    if not final or first is None or not final.get("eval_duration"):
        raise RuntimeError("incomplete response from Ollama")
    return {"tokens_per_s": round(final["eval_count"] / final["eval_duration"] * 1e9, 2), "ttft_s": round(first, 3),
            "ttft_answer_s": None if answer is None else round(answer, 3),
            "output_tokens": final["eval_count"], "prompt_tokens": final.get("prompt_eval_count"),
            "done_reason": final.get("done_reason")}


def measure(host, model, ctx, runs, tokens, num_gpu=None):
    unload_all(host)
    if free_ram_mb() < MIN_FREE_RAM_MB:
        raise Skip(f"only {free_ram_mb()} MB of RAM free before loading")
    idle = gpu()["used_mb"]
    generate(host, model, ctx, 16, "warmup", num_gpu)
    loaded_ctx = next(m for m in get(host, "/api/ps")["models"] if m["name"] == model).get("context_length")
    if loaded_ctx is not None and loaded_ctx != ctx:
        raise Skip(f"Ollama loaded num_ctx={loaded_ctx} instead of {ctx} (model limit)")
    if free_ram_mb() < MIN_FREE_RAM_MB // 2:
        raise Skip(f"only {free_ram_mb()} MB of RAM free with the model loaded")
    rows = []
    for run in range(1, runs + 1):
        row = generate(host, model, ctx, tokens, f"run {run}", num_gpu)
        loaded = next(m for m in get(host, "/api/ps")["models"] if m["name"] == model)
        g = gpu()
        rows.append({"model": model, "num_ctx": ctx, "num_gpu": num_gpu, "run": run, **row, "vram_mb": g["used_mb"], "vram_idle_mb": idle,
                     "gpu_percent": round(100 * loaded["size_vram"] / loaded["size"], 1),
                     "model_size_mb": loaded["size"] // 2**20, "context_loaded": loaded.get("context_length"),
                     "gpu_temp_c": g["temp_c"], "free_ram_mb": free_ram_mb()})
        print(f"  {run}: {row['tokens_per_s']:6.1f} tok/s  TTFT {row['ttft_s']:.2f}s  VRAM {g['used_mb']} MB  GPU {rows[-1]['gpu_percent']}%", flush=True)
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--ctx", nargs="+", type=int, default=[4096, 8192, 16384])
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--tokens", type=int, default=256)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--num-gpu", type=int, help="force this many layers on the GPU; by default Ollama decides")
    ap.add_argument("--host", default="http://localhost:11434")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="measure even on battery or with a busy GPU; this is recorded")
    a = ap.parse_args()
    installed = {m["name"]: m for m in get(a.host, "/api/tags")["models"]}
    missing = [m for m in a.models if m not in installed]
    if missing:
        raise SystemExit(f"Not installed: {', '.join(missing)}. This script does not download models.")
    configs = [(m, c) for m in a.models for c in a.ctx]
    if a.dry_run:
        print(*(f"{m}  num_ctx={c}  x{a.runs}" for m, c in configs), sep="\n")
        return 0
    if a.out.exists():
        raise SystemExit(f"{a.out} already exists; use another name so no measurement is lost")
    unload_all(a.host)
    g, warnings = gpu(), []
    if on_battery():
        warnings.append("on battery: the GPU may be throttled")
    if g["used_mb"] > MAX_IDLE_VRAM_MB:
        warnings.append(f"another program is using {g['used_mb']} MB of VRAM")
    if warnings and not a.force:
        raise SystemExit("Not measuring: " + "; ".join(warnings) + ". Fix it or use --force.")
    report = {"meta": {"started": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "gpu": g["name"],
                       "vram_total_mb": g["total_mb"], "driver": g["driver"], "ollama": get(a.host, "/api/version")["version"],
                       "kernel": platform.release(), "prompt": PROMPT, "max_tokens": a.tokens, "warnings": warnings,
                       "models": {m: {"digest": installed[m].get("digest"), **installed[m].get("details", {})} for m in a.models}},
              "results": [], "errors": []}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    try:
        for m, c in configs:
            print(f"{m}  num_ctx={c}", flush=True)
            try:
                report["results"] += measure(a.host, m, c, a.runs, a.tokens, a.num_gpu)
            except (Skip, RuntimeError, OSError, StopIteration) as e:
                detail = e.read().decode("utf-8", "replace") if isinstance(e, urllib.error.HTTPError) else str(e) or type(e).__name__
                report["errors"].append({"model": m, "num_ctx": c, "skipped": isinstance(e, Skip), "error": detail})
                print(f"  {'SKIPPED' if isinstance(e, Skip) else 'ERROR'}: {detail}", flush=True)
            a.out.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    finally:
        try:
            unload_all(a.host)
        except Exception as e:  # must not hide the original error
            print(f"WARNING: could not unload the model at the end: {e}", file=sys.stderr)
    print(f"{len(report['results'])} measurements and {len(report['errors'])} failures in {a.out}")
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
