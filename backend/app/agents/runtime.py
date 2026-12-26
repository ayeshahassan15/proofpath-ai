"""Shared workflow runtime: tracing, cost accounting, persistence of workflow runs, LLM helpers for nodes."""

from __future__ import annotations

import functools
import time
import uuid
from collections.abc import Callable
from typing import Any

from langgraph.types import RetryPolicy

from app.core.logging import get_logger
from app.database.base import utcnow
from app.database.session import session_scope
from app.llm.base import LLMError
from app.llm.service import CallContext, StructuredResult, complete_structured
from app.models import AgentWorkflow

logger = get_logger(__name__)

# Retry transient provider failures at the node level (on top of per-call retries).
NODE_RETRY = RetryPolicy(max_attempts=2, retry_on=(LLMError,))

_CHECKPOINTER = None


def get_checkpointer():
    global _CHECKPOINTER
    if _CHECKPOINTER is None:
        from app.agents.checkpointer import SQLCheckpointSaver

        _CHECKPOINTER = SQLCheckpointSaver()
    return _CHECKPOINTER


def traced(name: str) -> Callable:
    """Decorator recording node timing/outcome into state['trace']."""

    def deco(fn: Callable[[dict], dict]) -> Callable[[dict], dict]:
        @functools.wraps(fn)
        def wrapper(state: dict) -> dict:
            start = time.perf_counter()
            try:
                out = fn(state) or {}
                status = "ok"
            except Exception as exc:
                if type(exc).__name__ != "GraphInterrupt":
                    logger.warning("node %s failed: %s", name, type(exc).__name__)
                raise
            ms = int((time.perf_counter() - start) * 1000)
            out.setdefault("trace", [])
            out["trace"] = out["trace"] + [{"node": name, "status": status, "ms": ms, "at": utcnow().isoformat()}]
            return out

        return wrapper

    return deco


def llm_structured(state: dict, task: str, schema, *, system: str, user: str, prompt_version: str,
                   max_tokens: int = 4096) -> tuple[StructuredResult, dict]:
    """Call the LLM from a node with usage logged against the workflow. Returns (result, state_update)."""
    ctx = CallContext(task=task, user_id=_uuid(state.get("user_id")), workflow_id=_uuid(state.get("workflow_id")),
                      prompt_version=prompt_version, language=state.get("language", "en"),
                      has_upload=bool(state.get("has_upload")) or task == "resume_extraction")
    with session_scope() as db:
        result = complete_structured(db, ctx, schema, system=system, user=user, max_tokens=max_tokens)
    update = {
        "tokens_in": result.tokens_in, "tokens_out": result.tokens_out, "cost_usd": result.cost_usd,
        "models_used": [result.generated_by],
    }
    return result, update


def _uuid(v: Any) -> uuid.UUID | None:
    if v is None:
        return None
    return v if isinstance(v, uuid.UUID) else uuid.UUID(str(v))


def start_workflow(kind: str, user_id: uuid.UUID | None, input_summary: dict) -> AgentWorkflow:
    with session_scope() as db:
        wf = AgentWorkflow(kind=kind, user_id=user_id, thread_id=f"{kind}-{uuid.uuid4().hex}",
                           input_summary=input_summary, status="running")
        db.add(wf)
        db.flush()
        db.expunge(wf)
    return wf


def finish_workflow(wf_id: uuid.UUID, values: dict, *, status: str, error: str | None = None,
                    output: dict | None = None) -> None:
    with session_scope() as db:
        wf = db.get(AgentWorkflow, wf_id)
        if wf is None:
            return
        wf.status = status
        wf.error = error
        wf.steps = values.get("trace", [])
        wf.tokens_in = int(values.get("tokens_in", 0))
        wf.tokens_out = int(values.get("tokens_out", 0))
        wf.cost_usd = float(values.get("cost_usd", 0.0))
        wf.retries = int(values.get("retries", 0))
        if output is not None:
            wf.output = output
        if status in ("completed", "failed"):
            wf.finished_at = utcnow()


def run_graph(graph, kind: str, user_id: uuid.UUID | None, initial: dict, input_summary: dict,
              output_key: str) -> tuple[AgentWorkflow, dict]:
    """Invoke a compiled graph, record the run, and return (workflow, final_state)."""
    wf = start_workflow(kind, user_id, input_summary)
    config = {"configurable": {"thread_id": wf.thread_id}}
    state = {**initial, "workflow_id": str(wf.id), "user_id": str(user_id) if user_id else None}
    try:
        graph.invoke(state, config)
    except Exception as exc:
        snapshot = graph.get_state(config)
        finish_workflow(wf.id, snapshot.values if snapshot else {}, status="failed", error=type(exc).__name__)
        raise
    snapshot = graph.get_state(config)
    values = snapshot.values
    interrupted = bool(snapshot.next)
    finish_workflow(wf.id, values, status="interrupted" if interrupted else "completed",
                    output=_jsonable(values.get(output_key)))
    return wf, values


def resume_graph(graph, wf: AgentWorkflow, resume_value: Any, output_key: str) -> dict:
    from langgraph.types import Command

    config = {"configurable": {"thread_id": wf.thread_id}}
    try:
        graph.invoke(Command(resume=resume_value), config)
    except Exception as exc:
        snapshot = graph.get_state(config)
        finish_workflow(wf.id, snapshot.values if snapshot else {}, status="failed", error=type(exc).__name__)
        raise
    snapshot = graph.get_state(config)
    finish_workflow(wf.id, snapshot.values, status="interrupted" if snapshot.next else "completed",
                    output=_jsonable(snapshot.values.get(output_key)))
    return snapshot.values


def _jsonable(v: Any) -> Any:
    if v is None:
        return None
    if hasattr(v, "model_dump"):
        return v.model_dump()
    if isinstance(v, dict | list | str | int | float | bool):
        return v
    return str(v)
