"""Run learner code in Vercel Sandbox (ephemeral Firecracker microVMs) instead of the /sandbox HTTP service.

Used when the API itself runs on Vercel, where there is no private always-on service to host /sandbox.
Each run gets a fresh microVM with all network access denied (including DNS), a hard time limit, and is
destroyed afterwards. The same harness as the sandbox service (app/sandbox/harness.py, kept identical to
sandbox/sandbox_service/harness.py by a test) executes the job, so results have the same shape.

Credentials: inside a Vercel Function the SDK uses the project's OIDC token; elsewhere it needs
VERCEL_TOKEN, VERCEL_TEAM_ID and VERCEL_PROJECT_ID.
"""

from __future__ import annotations

import json
import secrets
from datetime import timedelta
from pathlib import Path
from typing import Any

HARNESS = Path(__file__).with_name("harness.py")
WORKDIR = "/tmp/run"
IMAGE = "vercel/sandbox/python:3.14"  # Vercel managed image (Python 3.14 with the standard library incl. sqlite3)
# Session headroom on top of the command timeout for microVM start, file upload and teardown.
SESSION_HEADROOM_SECONDS = 45


def execute(kind: str, payload: dict[str, Any], timeout: float, files: list[dict] | None = None) -> dict[str, Any]:
    from vercel.sandbox import NetworkPolicy
    from vercel.sandbox import sync as vsandbox

    nonce = secrets.token_hex(16)
    job = json.dumps({**payload, "kind": kind, "nonce": nonce})
    try:
        with vsandbox.create_sandbox(
            image=IMAGE,
            network_policy=NetworkPolicy.deny_all(),
            execution_time_limit=timedelta(seconds=timeout + SESSION_HEADROOM_SECONDS),
            tags={"app": "proofpath", "kind": kind},
        ) as box:
            box.fs.mkdir(WORKDIR)
            box.fs.write_text(f"{WORKDIR}/harness.py", HARNESS.read_text(encoding="utf-8"))
            for f in files or []:
                name = Path(str(f.get("name", ""))).name  # no directory traversal
                content = str(f.get("content", ""))
                if name and name != "harness.py" and len(content) < 1_000_000:
                    box.fs.write_text(f"{WORKDIR}/{name}", content)
            result = box.run_command(
                "python3", ["-I", "-S", "harness.py"], cwd=WORKDIR,
                env={"PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"},
                input=job.encode("utf-8"), kill_after=timeout, capture_output=True,
            )
    except Exception as exc:  # SDK, credential or quota errors
        name = type(exc).__name__
        if "Timeout" in name:
            return {"status": "timeout", "error": f"Time limit of {timeout:.0f}s exceeded."}
        raise SandboxBackendError(f"Vercel Sandbox failed: {name}") from exc

    stdout = (result.stdout or b"").decode("utf-8", errors="replace")
    for line in reversed(stdout.splitlines()):
        if line.startswith(nonce):
            return {"status": "completed", **json.loads(line[len(nonce):])}
    if result.returncode in (137, -9):
        return {"status": "timeout", "error": f"Time limit of {timeout:.0f}s exceeded."}
    err = (result.stderr or b"").decode("utf-8", errors="replace")[-500:]
    return {"status": "crashed", "error": f"Execution ended unexpectedly. {err}".strip()}


class SandboxBackendError(RuntimeError):
    pass
