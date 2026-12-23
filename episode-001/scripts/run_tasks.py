#!/usr/bin/env python3
"""Four automatically graded tasks; one attempt, or several with --attempts.

  python3 scripts/run_tasks.py --models qwen3.5:9b --out results/001-tasks.json

Measures whether the answer is correct and how long the full answer takes. It is
cut off at 300 s and counted as a failure (outcome separates wrong, timeout and
out_of_tokens). The models' code runs inside bwrap, with no network and no access
to your files. Four tasks are not enough to rank models: they show concrete
cases.
"""
import argparse, json, re, subprocess, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from run_bench import get, post, unload_all

LIMIT_S, CTX, MAX_TOKENS = 300, 8192, 7800

LOG_TESTS = r'''
L = ['1.1.1.1 - - [22/Dec/2026:10:00:00 +0000] "GET / HTTP/1.1" 200 12 "-" "Mozilla/5.0 (X11; Linux x86_64)"', 'garbage', '',
     '2.2.2.2 - - [22/Dec/2026:10:00:01 +0000] "GET /a HTTP/1.1" 404 0 "-" "Mozilla/5.0 (X11; Linux x86_64)"',
     '1.1.1.1 - - [22/Dec/2026:10:00:02 +0000] "POST /b HTTP/1.1" 500 7 "-" "Mozilla/5.0 (X11; Linux x86_64)"',
     '3.3.3.3 - - [22/Dec/2026:10:00:03 +0000] "GET /c HTTP/1.1" 503 1 "-" "Mozilla/5.0 (X11; Linux x86_64)"',
     '3.3.3.3 - - [22/Dec/2026:10:00:04 +0000] "GET /c HTTP/1.1" 502 1 "-" "Mozilla/5.0 (X11; Linux x86_64)"']
assert error_rate(L) == {"1.1.1.1": 0.5, "2.2.2.2": 0.0, "3.3.3.3": 1.0}
assert error_rate([]) == {}
'''
BUG_TESTS = r'''
assert merge([[1, 3], [2, 6], [8, 10]]) == [[1, 6], [8, 10]]
assert merge([[8, 10], [1, 3], [2, 6]]) == [[1, 6], [8, 10]]
assert merge([[1, 10], [2, 3]]) == [[1, 10]]
assert merge([[1, 4], [4, 5]]) == [[1, 5]]
assert merge([]) == []
x = [[2, 3], [1, 2]]; merge(x); assert x == [[2, 3], [1, 2]]
'''
TASKS = {
    "code_log_parser": ("code", LOG_TESTS,
        "Write a Python function error_rate(lines) that takes a list of Nginx combined-format access log lines and returns a dict "
        "mapping each IP address to the fraction of its requests whose HTTP status is 500 or higher. Skip malformed or empty lines. "
        "Use only the standard library. Reply with one Python code block."),
    "code_fix_bug": ("code", BUG_TESTS,
        "This function should merge overlapping or touching intervals. It must accept unsorted input, handle an empty list, and must not "
        "modify its argument. Fix every bug and reply with one Python code block containing the full function.\n\n"
        "def merge(intervals):\n    intervals.sort()\n    out = [intervals[0]]\n    for start, end in intervals[1:]:\n"
        "        if start < out[-1][1]:\n            out[-1][1] = end\n        else:\n            out.append([start, end])\n    return out"),
    "reasoning_schedule": ("answer", "17:20",
        "A backup job runs three stages in order. Stage A takes 50 minutes. Stage B takes twice as long as stage A. Stage C takes 30 minutes "
        "less than stage B. There is a 10 minute pause between consecutive stages. The job starts at 13:20. At what time does stage C end? "
        "Finish with a line in the form ANSWER: HH:MM"),
    "json_extraction": ("json", {"host": "db-02", "started": "2026-03-04T02:17:00Z", "duration_minutes": 93, "services": ["billing", "search"]},
        "Extract the incident as JSON with exactly these keys: host (string), started (ISO 8601 UTC, ending in Z), duration_minutes (integer), "
        "services (array of lowercase strings, alphabetical). Reply with JSON only.\n\n"
        "Post-incident note: we first blamed db-01, but the disk that filled up was on db-02. It began on 4 March 2026 at 03:17 CET (UTC+1) and "
        "everything was back 1 hour and 33 minutes later. Search and Billing were down. Auth was slow but stayed up."),
}


def last_block(text):
    blocks = re.findall(r"```(?:\w+)?\s*\n(.*?)```", text, re.S)
    return blocks[-1] if blocks else text


def run_code(code, tests):
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "t.py").write_text(code + "\n" + tests, encoding="utf-8")
        cmd = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv", "--ro-bind", "/usr", "/usr",
               "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64", "--symlink", "usr/bin", "/bin",
               "--proc", "/proc", "--dev", "/dev", "--ro-bind", tmp, "/w", "--chdir", "/w", "/usr/bin/python3", "-I", "t.py"]
        try:
            p = subprocess.run(["prlimit", "--as=1000000000", "--cpu=10", *cmd], capture_output=True, text=True, timeout=15)
        except subprocess.TimeoutExpired:
            return False, "the code does not finish"
        if "bwrap:" in p.stderr:
            raise SystemExit(f"Sandboxing failed; refusing to run code without it: {p.stderr}")
        return p.returncode == 0, (p.stderr.strip().splitlines() or [""])[-1]


def grade(kind, expected, text):
    if kind == "code":
        return run_code(last_block(text), expected)
    if kind == "answer":
        found = re.findall(r"ANSWER:\W*([\d:]+)", text)
        return bool(found) and found[-1] == expected, f"answered {found[-1] if found else 'in the wrong format'}"
    try:
        got = json.loads(last_block(text).strip())
    except json.JSONDecodeError as e:
        return False, f"invalid JSON: {e}"
    return got == expected, "" if got == expected else f"answered {json.dumps(got, ensure_ascii=False)}"


def judge(kind, expected, r):
    if r["timed_out"]:
        return "timeout", f"not finished after {LIMIT_S} s"
    if r["done_reason"] == "length":
        return "out_of_tokens", f"used {r['output_tokens']} tokens without finishing"
    ok, detail = grade(kind, expected, re.sub(r"<think>.*?</think>", "", r["text"], flags=re.S))
    return ("pass" if ok else "wrong"), detail


def regrade(path):
    """Grade saved answers again after fixing a test. Generates nothing."""
    d = json.loads(path.read_text(encoding="utf-8"))
    for r in d["results"]:
        kind, expected, _ = TASKS[r["task"]]
        before = r["outcome"]
        r["outcome"], r["detail"] = judge(kind, expected, r)
        r["passed"] = r["outcome"] == "pass"
        print(f"{r['model']:24} {r['task']:20} {r['outcome']:14} {r['seconds']:6.1f}s  {'(was ' + before + ') ' if before != r['outcome'] else ''}{r['detail'][:90]}")
    path.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")


def generate(host, model, prompt, attempt=None):
    # One attempt: temperature 0. Several: each model's own defaults and one seed per attempt.
    sampling = {"temperature": 0, "seed": 42} if attempt is None else {"seed": attempt}
    body = {"model": model, "prompt": prompt, "stream": True, "keep_alive": "5m",
            "options": {"num_ctx": CTX, "num_predict": MAX_TOKENS, **sampling}}
    start, text, thinking, done = time.perf_counter(), "", "", {}
    with post(host, "/api/generate", body) as r:
        for line in r:
            d = json.loads(line)
            if d.get("error"):
                raise RuntimeError(d["error"])
            text += d.get("response", "")
            thinking += d.get("thinking", "")
            if d.get("done"):
                done = d
            elif time.perf_counter() - start > LIMIT_S:
                break
    return {"seconds": round(time.perf_counter() - start, 1), "timed_out": not done, "output_tokens": done.get("eval_count"),
            "done_reason": done.get("done_reason"), "text": text, "thinking_chars": len(thinking)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", nargs="+")
    ap.add_argument("--attempts", type=int, help="N attempts with each models default settings")
    ap.add_argument("--regrade", action="store_true", help="grade --out again without generating")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--host", default="http://localhost:11434")
    a = ap.parse_args()
    if a.regrade:
        return regrade(a.out)
    if not a.models:
        ap.error("--models is missing")
    if a.out.exists():
        raise SystemExit(f"{a.out} already exists")
    assert run_code("x = 1", "assert x == 1")[0] and not run_code("x = 1", "assert x == 2")[0]
    a.out.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    try:
        for model in a.models:
            unload_all(a.host)
            post(a.host, "/api/generate", {"model": model, "prompt": "hi", "stream": False, "keep_alive": "5m",
                                           "options": {"num_ctx": CTX, "num_predict": 8}}).read()
            runs = [(n, k) for k in (range(1, a.attempts + 1) if a.attempts else [None]) for n in TASKS]
            for name, attempt in runs:
                kind, expected, prompt = TASKS[name]
                r = generate(a.host, model, prompt, attempt)
                outcome, detail = judge(kind, expected, r)
                ok = outcome == "pass"
                rows.append({"model": model, "task": name, "attempt": attempt or 1, "passed": ok, "outcome": outcome, "detail": detail, **r})
                print(f"{model:24} {name:20} {'PASS' if ok else 'FAIL'} {r['seconds']:6.1f}s  {detail}", flush=True)
                a.out.write_text(json.dumps({"meta": {"ollama": get(a.host, "/api/version")["version"], "num_ctx": CTX, "limit_s": LIMIT_S, "max_tokens": MAX_TOKENS, "attempts": a.attempts or 1, "sampling": "model defaults" if a.attempts else "temperature 0",
                                 "prompts": {k: v[2] for k, v in TASKS.items()}}, "results": rows}, indent=1, ensure_ascii=False), encoding="utf-8")
    finally:
        try:
            unload_all(a.host)
        except Exception as e:
            print(f"WARNING: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
