"""LangGraph checkpoint saver persisted in PostgreSQL (`agent_checkpoints`, `agent_checkpoint_writes`).

Stores each checkpoint as one serialized blob (LangGraph's own serializer), which is simple and sufficient for
the small, JSON-like state used by ProofPath workflows. Enables interruption (human approval) and resumption
across processes and restarts.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import Any

from langgraph.checkpoint.base import (
    BaseCheckpointSaver,
    ChannelVersions,
    Checkpoint,
    CheckpointMetadata,
    CheckpointTuple,
    get_checkpoint_metadata,
)
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.database.base import utcnow
from app.database.session import SessionLocal
from app.models import AgentCheckpoint, AgentCheckpointWrite


def _cfg(config: dict) -> tuple[str, str, str | None]:
    c = config["configurable"]
    return str(c["thread_id"]), c.get("checkpoint_ns", ""), c.get("checkpoint_id")


class SQLCheckpointSaver(BaseCheckpointSaver):
    def get_tuple(self, config) -> CheckpointTuple | None:
        thread_id, ns, checkpoint_id = _cfg(config)
        with SessionLocal() as db:
            q = select(AgentCheckpoint).where(AgentCheckpoint.thread_id == thread_id, AgentCheckpoint.checkpoint_ns == ns)
            if checkpoint_id:
                q = q.where(AgentCheckpoint.checkpoint_id == checkpoint_id)
            else:
                q = q.order_by(AgentCheckpoint.checkpoint_id.desc())
            row = db.scalars(q.limit(1)).first()
            if row is None:
                return None
            writes = db.scalars(select(AgentCheckpointWrite).where(
                AgentCheckpointWrite.thread_id == thread_id, AgentCheckpointWrite.checkpoint_ns == ns,
                AgentCheckpointWrite.checkpoint_id == row.checkpoint_id,
            ).order_by(AgentCheckpointWrite.task_id, AgentCheckpointWrite.idx)).all()
            return self._tuple(row, writes)

    def _tuple(self, row: AgentCheckpoint, writes: Sequence[AgentCheckpointWrite]) -> CheckpointTuple:
        return CheckpointTuple(
            config={"configurable": {"thread_id": row.thread_id, "checkpoint_ns": row.checkpoint_ns,
                                     "checkpoint_id": row.checkpoint_id}},
            checkpoint=self.serde.loads_typed((row.type, row.checkpoint)),
            metadata=self.serde.loads_typed((row.metadata_type, row.metadata_blob)),
            parent_config=(
                {"configurable": {"thread_id": row.thread_id, "checkpoint_ns": row.checkpoint_ns,
                                  "checkpoint_id": row.parent_checkpoint_id}}
                if row.parent_checkpoint_id else None
            ),
            pending_writes=[(w.task_id, w.channel, self.serde.loads_typed((w.type, w.blob))) for w in writes],
        )

    def list(self, config, *, filter: dict[str, Any] | None = None, before=None,
             limit: int | None = None) -> Iterator[CheckpointTuple]:
        with SessionLocal() as db:
            q = select(AgentCheckpoint)
            if config:
                thread_id, ns, _ = _cfg(config)
                q = q.where(AgentCheckpoint.thread_id == thread_id, AgentCheckpoint.checkpoint_ns == ns)
            if before:
                q = q.where(AgentCheckpoint.checkpoint_id < before["configurable"]["checkpoint_id"])
            q = q.order_by(AgentCheckpoint.checkpoint_id.desc())
            if limit:
                q = q.limit(limit)
            rows = db.scalars(q).all()
            out = []
            for row in rows:
                t = self._tuple(row, [])
                if filter and not all(t.metadata.get(k) == v for k, v in filter.items()):
                    continue
                out.append(t)
        yield from out

    def put(self, config, checkpoint: Checkpoint, metadata: CheckpointMetadata,
            new_versions: ChannelVersions):
        thread_id, ns, parent_id = _cfg(config)
        ctype, cblob = self.serde.dumps_typed(checkpoint)
        mtype, mblob = self.serde.dumps_typed(get_checkpoint_metadata(config, metadata))
        with SessionLocal() as db:
            db.add(AgentCheckpoint(
                thread_id=thread_id, checkpoint_ns=ns, checkpoint_id=checkpoint["id"], parent_checkpoint_id=parent_id,
                type=ctype, checkpoint=cblob, metadata_type=mtype, metadata_blob=mblob, created_at=utcnow(),
            ))
            db.commit()
        return {"configurable": {"thread_id": thread_id, "checkpoint_ns": ns, "checkpoint_id": checkpoint["id"]}}

    def put_writes(self, config, writes: Sequence[tuple[str, Any]], task_id: str, task_path: str = "") -> None:
        thread_id, ns, checkpoint_id = _cfg(config)
        with SessionLocal() as db:
            for idx, (channel, value) in enumerate(writes):
                t, blob = self.serde.dumps_typed(value)
                values = dict(thread_id=thread_id, checkpoint_ns=ns, checkpoint_id=checkpoint_id, task_id=task_id,
                              task_path=task_path, idx=idx, channel=channel, type=t, blob=blob)
                if db.bind.dialect.name == "postgresql":
                    import uuid

                    stmt = pg_insert(AgentCheckpointWrite).values(id=uuid.uuid4(), **values).on_conflict_do_nothing()
                    db.execute(stmt)
                else:
                    db.add(AgentCheckpointWrite(**values))
            db.commit()

    def delete_thread(self, thread_id: str) -> None:
        with SessionLocal() as db:
            db.execute(delete(AgentCheckpoint).where(AgentCheckpoint.thread_id == thread_id))
            db.execute(delete(AgentCheckpointWrite).where(AgentCheckpointWrite.thread_id == thread_id))
            db.commit()
