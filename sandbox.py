"""
Isolated execution for user code and generated tests.

User code NEVER runs inside the BugHound/Streamlit process. Instead:
- the code and the test cases are written to a fresh temporary folder,
- a separate Python process runs a small harness there, in isolated mode (-I),
  with a minimal environment and that folder as its working directory,
- on Linux/macOS the process gets hard limits: CPU time, memory, max file size
  it may write, and number of open files,
- every test has its own time limit, and the whole run has a wall-clock timeout,
- the folder is deleted afterwards.

Limits of this approach (documented, not hidden): a subprocess is not a full
security sandbox. On Windows the resource limits are unavailable, and code can
still read files the user can read or use the network. Run BugHound locally on
code you are willing to execute; do not expose it publicly without a container.
"""

import json
import os
import subprocess
import sys
import tempfile
from typing import Any, Dict, List

try:
    import resource  # POSIX only
except ImportError:  # pragma: no cover - Windows
    resource = None

RESULT_MARKER = "__BUGHOUND_RESULTS__"
DEFAULT_TIMEOUT_SECONDS = 15
PER_TEST_SECONDS = 2
MEMORY_LIMIT_MB = 256
MAX_FILE_BYTES = 1_000_000

HARNESS = r'''
import io, json, sys, contextlib, signal

MARKER = "__BUGHOUND_RESULTS__"
PER_TEST = int(sys.argv[3])

def safe_repr(value, limit=300):
    try:
        text = repr(value)
    except Exception:
        text = "<unrepresentable>"
    return text if len(text) <= limit else text[:limit] + "..."

class _Timeout(Exception):
    pass

def _alarm(signum, frame):
    raise _Timeout()

has_alarm = hasattr(signal, "SIGALRM")
if has_alarm:
    signal.signal(signal.SIGALRM, _alarm)

with open(sys.argv[1], "r", encoding="utf-8") as f:
    source = f.read()
with open(sys.argv[2], "r", encoding="utf-8") as f:
    tests = json.load(f)

def fresh_namespace():
    """Load the user's code into a brand-new namespace, so tests cannot affect each other."""
    namespace = {"__name__": "user_code"}
    captured = io.StringIO()
    try:
        with contextlib.redirect_stdout(captured), contextlib.redirect_stderr(captured):
            exec(compile(source, "user_code.py", "exec"), namespace)
        return namespace, None
    except BaseException as e:
        return None, f"{type(e).__name__}: {e}"

def call_once(func, args, kwargs):
    out = io.StringIO()
    if has_alarm:
        signal.alarm(PER_TEST)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            value = func(*args, **kwargs)
        return {"ok": True, "value": safe_repr(value), "output": out.getvalue()[:500]}
    except _Timeout:
        return {"ok": False, "exception": "Timeout", "message": f"took longer than {PER_TEST}s", "output": out.getvalue()[:500]}
    except BaseException as e:
        return {"ok": False, "exception": type(e).__name__, "message": str(e)[:300], "output": out.getvalue()[:500]}
    finally:
        if has_alarm:
            signal.alarm(0)

results = []
timed_out_functions = set()
for test in tests:
    if test["function"] in timed_out_functions:
        results.append({"id": test["id"], "ok": False, "exception": "Timeout", "message": "skipped because an earlier call to this function timed out"})
        continue
    namespace, load_error = fresh_namespace()
    if load_error is not None:
        results.append({"id": test["id"], "ok": False, "exception": "LoadError", "message": load_error})
        continue
    func = namespace.get(test["function"])
    if not callable(func):
        results.append({"id": test["id"], "ok": False, "exception": "MissingFunction", "message": f"{test['function']} is not defined"})
        continue
    calls = []
    for _ in range(int(test.get("repeat", 1))):
        calls.append(call_once(func, list(test.get("args", [])), dict(test.get("kwargs", {}))))
    if any(c.get("exception") == "Timeout" for c in calls):
        timed_out_functions.add(test["function"])
    first = dict(calls[0])
    first["id"] = test["id"]
    if len(calls) > 1:
        first["repeat_values"] = [c.get("value", c.get("exception")) for c in calls]
    results.append(first)

sys.stdout.write("\n" + MARKER + json.dumps(results) + "\n")
'''


def _limit_resources() -> None:  # pragma: no cover - runs in the child process
    if resource is None:
        return
    mem = MEMORY_LIMIT_MB * 1024 * 1024
    for limit, value in (
        (resource.RLIMIT_CPU, (DEFAULT_TIMEOUT_SECONDS, DEFAULT_TIMEOUT_SECONDS + 1)),
        (resource.RLIMIT_AS, (mem, mem)),
        (resource.RLIMIT_FSIZE, (MAX_FILE_BYTES, MAX_FILE_BYTES)),
        (resource.RLIMIT_NOFILE, (64, 64)),
    ):
        try:
            resource.setrlimit(limit, value)
        except (ValueError, OSError):
            pass  # some platforms refuse certain limits; the timeout still applies


def run_tests_isolated(code: str, tests: List[Dict[str, Any]], timeout: int = DEFAULT_TIMEOUT_SECONDS) -> Dict[str, Any]:
    """
    Run `tests` against `code` in a separate, limited process.

    Each test: {"id", "function", "args": [...], "kwargs": {...}, "repeat": 1}
    Args must be JSON values; nothing generated by an AI is ever executed as code.

    Returns {"ok": bool, "results": {id: result}, "error": str or None, "timed_out": bool}
    """
    if not tests:
        return {"ok": True, "results": {}, "error": None, "timed_out": False}

    with tempfile.TemporaryDirectory(prefix="bughound_") as workdir:
        code_path = os.path.join(workdir, "user_code.py")
        tests_path = os.path.join(workdir, "tests.json")
        harness_path = os.path.join(workdir, "harness.py")
        with open(code_path, "w", encoding="utf-8") as f:
            f.write(code)
        with open(tests_path, "w", encoding="utf-8") as f:
            json.dump(tests, f)
        with open(harness_path, "w", encoding="utf-8") as f:
            f.write(HARNESS)

        env = {"PATH": os.environ.get("PATH", ""), "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
        if os.name == "nt":  # Windows needs this to start Python
            env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", "")

        kwargs: Dict[str, Any] = {}
        if resource is not None and os.name == "posix":
            kwargs["preexec_fn"] = _limit_resources

        try:
            proc = subprocess.run(
                [sys.executable, "-I", harness_path, code_path, tests_path, str(PER_TEST_SECONDS)],
                cwd=workdir,
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout,
                stdin=subprocess.DEVNULL,
                **kwargs,
            )
        except subprocess.TimeoutExpired:
            return {"ok": False, "results": {}, "error": f"Execution stopped after {timeout} seconds.", "timed_out": True}

        stdout = proc.stdout or ""
        if RESULT_MARKER not in stdout:
            detail = (proc.stderr or "").strip().splitlines()[-1:] or ["no output"]
            return {"ok": False, "results": {}, "error": f"The test process failed: {detail[0]}", "timed_out": False}

        payload = stdout.rsplit(RESULT_MARKER, 1)[1].strip()
        try:
            results = json.loads(payload)
        except json.JSONDecodeError:
            return {"ok": False, "results": {}, "error": "Could not read test results.", "timed_out": False}

        return {"ok": True, "results": {r["id"]: r for r in results}, "error": None, "timed_out": False}
