"""ProofPath code-execution sandbox.

Runs learner Python and SQL in short-lived child processes. In production this service runs in its own
container with: no network (internal-only network, no egress), read-only root filesystem, tmpfs workspace,
non-root user, pids/memory/CPU limits. Each run additionally gets: fresh temp dir, wiped environment,
RLIMIT_CPU / RLIMIT_AS / RLIMIT_FSIZE / RLIMIT_NPROC (Linux), wall-clock timeout, and cleanup.

`isolated` in /health is true only when SANDBOX_ISOLATED=1, set by the hardened container image.
"""

from __future__ import annotations

import hmac
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

HARNESS = Path(__file__).with_name("harness.py")
ISOLATED = os.environ.get("SANDBOX_ISOLATED") == "1"
TOKEN = os.environ.get("SANDBOX_TOKEN")
MEMORY_MB = int(os.environ.get("SANDBOX_MEMORY_MB", "256"))
MAX_CODE = 50_000

app = FastAPI(title="ProofPath Sandbox", docs_url=None, redoc_url=None)


def auth(authorization: str | None = Header(default=None)) -> None:
    if TOKEN and not (authorization and hmac.compare_digest(authorization, f"Bearer {TOKEN}")):
        raise HTTPException(status_code=401, detail="unauthorized")


class TestSpec(BaseModel):
    name: str = Field(max_length=200)
    code: str = Field(max_length=10_000)


class PythonJob(BaseModel):
    code: str = Field(max_length=MAX_CODE)
    tests: list[TestSpec] = Field(default=[], max_length=50)
    entrypoint: str | None = None
    files: list[dict] = Field(default=[], max_length=10)
    timeout: float = Field(default=10, ge=1, le=30)


class SQLJob(BaseModel):
    query: str = Field(max_length=20_000)
    setup_sql: str = Field(default="", max_length=500_000)
    max_rows: int = Field(default=500, ge=1, le=5000)
    timeout: float = Field(default=10, ge=1, le=30)


def _limits():  # pragma: no cover - Linux only, runs in the child before exec
    import resource

    resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
    mem = MEMORY_MB * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (mem, mem))
    resource.setrlimit(resource.RLIMIT_FSIZE, (5 * 1024 * 1024, 5 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_NPROC, (64, 64))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.setsid()


def _execute(kind: str, payload: dict, timeout: float, files: list[dict] | None = None) -> dict:
    nonce = secrets.token_hex(16)
    workdir = Path(tempfile.mkdtemp(prefix="run-"))
    try:
        for f in files or []:
            name = Path(str(f.get("name", ""))).name  # no directory traversal
            if name and len(str(f.get("content", ""))) < 1_000_000:
                (workdir / name).write_text(str(f.get("content", "")), encoding="utf-8")
        job = json.dumps({**payload, "kind": kind, "nonce": nonce})
        env = {"PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", "PATH": os.environ.get("PATH", "")}
        if sys.platform == "win32":
            env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", "")
        kwargs: dict = {}
        if sys.platform != "win32":
            kwargs["preexec_fn"] = _limits
        proc = subprocess.run(
            [sys.executable, "-I", "-S", str(HARNESS)], input=job, capture_output=True, text=True,
            timeout=timeout, cwd=workdir, env=env, **kwargs,
        )
        for line in reversed(proc.stdout.splitlines()):
            if line.startswith(nonce):
                return {"status": "completed", **json.loads(line[len(nonce):])}
        err = proc.stderr[-500:] if proc.stderr else ""
        if proc.returncode and proc.returncode < 0:
            return {"status": "killed", "error": "Process was stopped (resource limit exceeded)."}
        return {"status": "crashed", "error": f"Execution ended unexpectedly. {err}".strip()}
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "error": f"Time limit of {timeout:.0f}s exceeded."}
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


@app.get("/health")
def health():
    return {"status": "ok", "isolated": ISOLATED, "languages": ["python", "sql"]}


@app.post("/run/python", dependencies=[Depends(auth)])
def run_python(job: PythonJob):
    return _execute("python", {"code": job.code, "tests": [t.model_dump() for t in job.tests]}, job.timeout,
                    job.files)


@app.post("/run/sql", dependencies=[Depends(auth)])
def run_sql(job: SQLJob):
    return _execute("sql", {"query": job.query, "setup_sql": job.setup_sql, "max_rows": job.max_rows}, job.timeout)
