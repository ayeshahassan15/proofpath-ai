"""Code executed INSIDE the per-run child process. Reads a job from stdin, prints one JSON result line.

The child process runs with a wiped environment, a temporary working directory, resource limits (Linux), no
network (container level) and a wall-clock timeout enforced by the parent.
"""

import contextlib
import io
import json
import sqlite3
import sys
import time
import traceback

MAX_OUTPUT = 8000


def _trim(s: str) -> str:
    return s if len(s) <= MAX_OUTPUT else s[:MAX_OUTPUT] + "\n…[truncated]"


def run_python(job: dict) -> dict:
    code = job["code"]
    out = io.StringIO()
    ns: dict = {"__name__": "submission"}
    result = {"compiled": True, "error": None, "tests": [], "stdout": ""}
    start = time.perf_counter()
    try:
        compiled = compile(code, "submission.py", "exec")
    except SyntaxError as exc:
        result.update(compiled=False, error=f"SyntaxError: {exc.msg} (line {exc.lineno})")
        return result
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            exec(compiled, ns)
    except BaseException as exc:  # noqa: BLE001 - report everything, including SystemExit
        result["error"] = f"{type(exc).__name__}: {str(exc)[:500]}"
        result["stdout"] = _trim(out.getvalue())
        return result
    for t in job.get("tests", []):
        tns = dict(ns)
        t_out = io.StringIO()
        t_start = time.perf_counter()
        status, message = "passed", ""
        try:
            with contextlib.redirect_stdout(t_out), contextlib.redirect_stderr(t_out):
                exec(compile(t["code"], f"test_{t['name']}", "exec"), tns)
        except AssertionError as exc:
            status, message = "failed", str(exc)[:300] or "Assertion failed"
        except BaseException as exc:  # noqa: BLE001
            status = "error"
            tb = traceback.extract_tb(exc.__traceback__)
            where = next((f" (line {f.lineno})" for f in reversed(tb) if f.filename == "submission.py"), "")
            message = f"{type(exc).__name__}: {str(exc)[:300]}{where}"
        result["tests"].append({"name": t["name"], "status": status, "message": message,
                                "ms": int((time.perf_counter() - t_start) * 1000)})
    result["stdout"] = _trim(out.getvalue())
    result["ms"] = int((time.perf_counter() - start) * 1000)
    return result


DENY = {sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH, sqlite3.SQLITE_PRAGMA}


def run_sql(job: dict) -> dict:
    conn = sqlite3.connect(":memory:")
    result = {"error": None, "columns": [], "rows": [], "truncated": False}
    try:
        conn.executescript(job.get("setup_sql") or "")
        conn.set_authorizer(lambda action, *args: sqlite3.SQLITE_DENY if action in DENY else sqlite3.SQLITE_OK)
        query = job["query"].strip().rstrip(";")
        if ";" in query:
            result["error"] = "Submit a single SQL statement."
            return result
        start = time.perf_counter()
        cur = conn.execute(query)
        if cur.description is None:
            result["error"] = "The statement did not return rows. Submit a SELECT query."
            return result
        result["columns"] = [d[0] for d in cur.description]
        max_rows = int(job.get("max_rows", 500))
        rows = cur.fetchmany(max_rows + 1)
        result["truncated"] = len(rows) > max_rows
        result["rows"] = [list(r) for r in rows[:max_rows]]
        result["ms"] = int((time.perf_counter() - start) * 1000)
    except sqlite3.Error as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        conn.close()
    return result


def main() -> None:
    raw = sys.stdin.read()
    job = json.loads(raw)
    nonce = job.pop("nonce")
    kind = job.pop("kind")
    real_stdout = sys.stdout
    try:
        res = run_python(job) if kind == "python" else run_sql(job)
    except BaseException as exc:  # noqa: BLE001
        res = {"error": f"Harness error: {type(exc).__name__}"}
    real_stdout.write("\n" + nonce + json.dumps(res, default=str) + "\n")
    real_stdout.flush()


if __name__ == "__main__":
    main()
