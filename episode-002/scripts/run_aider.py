#!/usr/bin/env python3
"""Run local coding tickets with Aider on a sample Git repo, graded with hidden tests.

  python3 scripts/run_aider.py demo --models gemma4:e4b --attempts 3 --out results/my-aider.json
  python3 scripts/run_aider.py demo --regrade --out results/002-aider.json   # regrade saved diffs, no model calls
  python3 scripts/run_aider.py demo --check                                  # verify tests against reference solution

Each attempt starts from a clean Git copy of the demo repository. Aider sees only
the ticket's files and the visible test and may retry using --auto-test. Hidden
tests are executed afterward in a read-only, network-isolated bubblewrap (bwrap)
sandbox. Hidden tests named test_edge_* cover extra cases not named in the
ticket; they are tracked separately under edge_failures and do not decide pass/fail.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from run_bench import get, post, unload_all

LIMIT_S, CTX = 600, 16384
BASE = [
    "--die-with-parent", "--clearenv",
    "--ro-bind", "/usr", "/usr",
    "--symlink", "usr/lib", "/lib",
    "--symlink", "usr/lib64", "/lib64",
    "--symlink", "usr/bin", "/bin",
    "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
    "--setenv", "PATH", "/usr/bin:/bin",
    "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
]
GIT = ["git", "-c", "user.name=VRAMBench", "-c", "user.email=demo@example.invalid", "-c", "commit.gpgsign=false"]


def resolve_aider(explicit: str | None) -> Path:
    """Locate the aider executable portably via --aider, $AIDER_BIN, or PATH."""
    candidate = explicit or os.environ.get("AIDER_BIN") or shutil.which("aider")
    if not candidate:
        raise SystemExit("aider not found. Install it or pass --aider /path/to/aider (or set AIDER_BIN).")
    path = Path(candidate).expanduser()
    if not path.is_file():
        raise SystemExit(f"aider executable does not exist: {path}")
    return path.absolute()


def extra_ro_binds(aider_bin: Path) -> list[str]:
    """Bind read-only virtualenv / interpreter directories needed inside bwrap."""
    binds: list[str] = []
    seen: set[str] = set()

    def add_bind(target: Path) -> None:
        s = str(target)
        if s in seen or not target.exists():
            return
        if s.startswith(("/usr/", "/usr", "/bin/", "/lib/", "/lib64/")):
            return
        seen.add(s)
        binds.extend(["--ro-bind", s, s])

    # Bind the virtualenv root (if aider lives inside <venv>/bin/aider)
    if aider_bin.parent.name == "bin":
        venv_root = aider_bin.parent.parent
        add_bind(venv_root)
        # If the venv's python points outside /usr (e.g., pyenv/conda/uv), bind its prefix too
        py_bin = aider_bin.parent / "python3"
        if py_bin.exists():
            real_py = py_bin.resolve()
            if not str(real_py).startswith("/usr/"):
                add_bind(real_py.parent.parent)
    else:
        add_bind(aider_bin.resolve().parent)
    return binds


def run_tests(repo: Path, hidden_file: Path | None = None) -> tuple[bool, list[str]]:
    """Run repo unit tests or a hidden test module without network, read-only."""
    extra, cmd = [], ["-m", "unittest"]
    if hidden_file:
        extra = ["--ro-bind", str(hidden_file.parent), "/hidden", "--setenv", "PYTHONPATH", "/w:/hidden"]
        cmd = ["-m", "unittest", "-v", hidden_file.stem]
    try:
        p = subprocess.run(
            ["prlimit", "--as=1000000000", "--cpu=20", "bwrap", "--unshare-all", *BASE, *extra,
             "--ro-bind", str(repo), "/w", "--chdir", "/w", "/usr/bin/python3", *cmd],
            capture_output=True, text=True, timeout=30,
        )
    except subprocess.TimeoutExpired:
        return False, ["tests timed out"]
    if "bwrap:" in p.stderr:
        raise SystemExit(f"Sandbox failed: {p.stderr}")
    bad = re.findall(r"^(?:FAIL|ERROR): (\S+)", p.stderr, re.M)
    return p.returncode == 0, list(dict.fromkeys(bad)) or ([] if p.returncode == 0 else [p.stderr.strip().splitlines()[-1]])


def hidden_path(demo: Path, name: str, ticket: dict) -> Path:
    return demo / f"hidden/{ticket.get('hidden', name)}.py"


def clean_log(log: str) -> str:
    """Scrub home directory paths and email addresses from logs before saving."""
    return re.sub(r"[\w.+-]+@[\w-]+\.\w+", "<email>", log.replace(str(Path.home()), "<home>"))


def prepare(demo: Path, ticket: dict, repo: Path) -> None:
    shutil.copytree(demo / "repo", repo, ignore=shutil.ignore_patterns("__pycache__"))
    with (repo / "tests/test_loglens.py").open("a", encoding="utf-8") as f:
        f.write(ticket["visible_test"])
    for c in (["init", "-q", "-b", "main"], ["add", "."], ["commit", "-qm", "Start"]):
        subprocess.run([*GIT, *c], cwd=repo, check=True)


def watch_vram(stop: threading.Event, peak: list[int]) -> None:
    while not stop.wait(0.5):
        p = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True, text=True,
        )
        if p.returncode == 0 and p.stdout.strip():
            peak[0] = max(peak[0], int(p.stdout.split()[0]))


def attempt(demo: Path, name: str, ticket: dict, model: str, host: str, aider_bin: Path) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        repo, home = Path(tmp, "repo"), Path(tmp, "home")
        home.mkdir()
        prepare(demo, ticket, repo)
        (home / "models.yml").write_text(json.dumps([
            {"name": f"ollama_chat/{model}", "edit_format": "whole", "extra_params": {"num_ctx": CTX}}
        ]))
        (home / "t.sh").write_text(
            "exec bwrap --unshare-all --die-with-parent --ro-bind / / --proc /proc --dev /dev --chdir /w /usr/bin/python3 -m unittest\n"
        )
        cmd = [
            "bwrap", "--unshare-user", "--unshare-pid", "--unshare-ipc", *BASE, *extra_ro_binds(aider_bin),
            "--bind", str(repo), "/w", "--bind", str(home), "/sandbox", "--chdir", "/w",
            "--setenv", "HOME", "/sandbox", "--setenv", "OLLAMA_API_BASE", host,
            "--setenv", "GIT_AUTHOR_NAME", "VRAMBench", "--setenv", "GIT_AUTHOR_EMAIL", "demo@example.invalid",
            "--setenv", "GIT_COMMITTER_NAME", "VRAMBench", "--setenv", "GIT_COMMITTER_EMAIL", "demo@example.invalid",
            "--setenv", "TERM", "dumb", "--setenv", "LITELLM_LOCAL_MODEL_COST_MAP", "True",
            str(aider_bin), "--model", f"ollama_chat/{model}", "--model-settings-file", "/sandbox/models.yml",
            "--message", ticket["text"], "--read", "tests/test_loglens.py", "--test-cmd", "sh /sandbox/t.sh",
            "--auto-test", "--yes-always", "--no-suggest-shell-commands", "--no-detect-urls",
            "--no-check-update", "--analytics-disable", "--no-gitignore", "--no-pretty",
            "--no-stream", "--no-show-model-warnings", *ticket["files"],
        ]
        stop, peak = threading.Event(), [0]
        watcher = threading.Thread(target=watch_vram, args=(stop, peak))
        watcher.start()
        start, timed_out = time.perf_counter(), False
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, stdin=subprocess.DEVNULL)
        try:
            log = p.communicate(timeout=LIMIT_S)[0]
        except subprocess.TimeoutExpired:
            p.kill()
            log, timed_out = p.communicate()[0], True
        seconds = round(time.perf_counter() - start, 1)
        stop.set()
        watcher.join()
        git = lambda *c: subprocess.run([*GIT, *c], cwd=repo, capture_output=True, text=True).stdout
        first = git("rev-list", "--max-parents=0", "HEAD").strip()
        git("add", "-A", "--", ".", ":!.aider*")
        changed = git("diff", "--cached", "--name-only", first).split()
        num = lambda s: int(float(s.rstrip("k")) * (1000 if s.endswith("k") else 1))
        tokens = [(num(a), num(b)) for a, b in re.findall(r"Tokens: ([\d.]+k?) sent, ([\d.]+k?) received", log)]
        return {
            **grade(repo, hidden_path(demo, name, ticket), timed_out),
            "seconds": seconds, "replies": len(tokens),
            "tokens_sent": sum(t[0] for t in tokens), "tokens_received": sum(t[1] for t in tokens),
            "vram_peak_mb": peak[0], "changed": changed, "diff": git("diff", "--cached", first),
            "log": clean_log(log),
        }


def grade(repo: Path, hidden_file: Path, timed_out: bool = False) -> dict:
    seen, seen_bad = run_tests(repo)
    _, bad = run_tests(repo, hidden_file)
    edge = [b for b in bad if b.startswith("test_edge_")]
    bad = [b for b in bad if not b.startswith("test_edge_")]
    outcome = "timeout" if timed_out else "fails_visible" if not seen else "fails_hidden" if bad else "pass"
    return {"outcome": outcome, "passed": outcome == "pass", "visible_failures": seen_bad, "hidden_failures": bad, "edge_failures": edge}


def regrade(demo: Path, out: Path) -> None:
    d = json.loads(out.read_text(encoding="utf-8"))
    tickets = json.loads((demo / "tickets.json").read_text(encoding="utf-8"))
    for r in d["results"]:
        with tempfile.TemporaryDirectory() as tmp:
            repo, before = Path(tmp, "repo"), r["outcome"]
            prepare(demo, tickets[r["ticket"]], repo)
            if r["diff"]:
                subprocess.run([*GIT, "apply", "--whitespace=nowarn", "-"], cwd=repo, input=r["diff"], text=True, check=True)
            r.update(grade(repo, hidden_path(demo, r["ticket"], tickets[r["ticket"]]), before == "timeout"))
            print(f"{r['model']:18} {r['ticket']:13} {r['attempt']} {before:14} -> {r['outcome']:14} {r['visible_failures'] + r['hidden_failures']} extra {r['edge_failures']}")
    out.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")


def check(demo: Path) -> int:
    """Confirm reference solutions pass all tests and untouched repo fails each ticket."""
    good = True
    tickets = json.loads((demo / "tickets.json").read_text(encoding="utf-8"))
    for name, t in tickets.items():
        for solved in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                repo = Path(tmp, "repo")
                prepare(demo, t, repo)
                for f in t["files"] if solved else []:
                    shutil.copy(demo / "solution" / Path(f).name, repo / f)
                a, b = run_tests(repo), run_tests(repo, hidden_path(demo, name, t))
                good &= (a[0] and b[0]) if solved else not (a[0] or b[0])
                print(name, "solved" if solved else "original", "visible", a, "hidden", b)
    print("CHECK:", "PASS" if good else "FAIL")
    return 0 if good else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("demo", type=Path)
    ap.add_argument("--models", nargs="+")
    ap.add_argument("--tickets", nargs="+")
    ap.add_argument("--attempts", type=int, default=3)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--host", default="http://127.0.0.1:11434")
    ap.add_argument("--aider", help="Path to aider executable (or set AIDER_BIN / ensure aider is on PATH)")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--regrade", action="store_true")
    a = ap.parse_args()
    a.demo = a.demo.resolve()
    if a.check:
        return check(a.demo)
    if a.regrade:
        if not a.out or not a.out.exists():
            ap.error("--regrade requires an existing --out JSON file")
        regrade(a.demo, a.out)
        return 0
    if not a.models or not a.out or a.out.exists():
        ap.error("--models and a non-existing --out path are required")
    aider_bin = resolve_aider(a.aider)
    tickets = json.loads((a.demo / "tickets.json").read_text(encoding="utf-8"))
    rows: list[dict] = []
    meta = {
        "ollama": get(a.host, "/api/version")["version"],
        "aider": subprocess.run([str(aider_bin), "--version"], capture_output=True, text=True).stdout.strip(),
        "num_ctx": CTX, "limit_s": LIMIT_S, "attempts": a.attempts,
        "edit_format": "whole", "sampling": "aider default (temperature 0)",
        "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    try:
        for model in a.models:
            unload_all(a.host)
            post(a.host, "/api/generate", {"model": model, "prompt": "hi", "stream": False, "keep_alive": "15m", "options": {"num_ctx": CTX, "num_predict": 4}}).read()
            for k in range(1, a.attempts + 1):
                for name in a.tickets or tickets:
                    r = {"model": model, "ticket": name, "attempt": k, **attempt(a.demo, name, tickets[name], model, a.host, aider_bin)}
                    rows.append(r)
                    print(f"{model:18} {name:13} {k} {r['outcome']:14} {r['seconds']:6.1f}s {r['replies']} replies {r['tokens_received']:6} tokens {r['visible_failures'] + r['hidden_failures']}", flush=True)
                    a.out.write_text(json.dumps({"meta": meta, "results": rows}, indent=1, ensure_ascii=False), encoding="utf-8")
    finally:
        unload_all(a.host)
    return 0


if __name__ == "__main__":
    sys.exit(main())
