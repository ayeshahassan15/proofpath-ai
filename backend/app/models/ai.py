from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, EmbeddingType, Timestamps, UUIDPk


class AgentWorkflow(UUIDPk, Timestamps, Base):
    __tablename__ = "agent_workflows"
    __table_args__ = (Index("ix_agent_workflows_user_kind", "user_id", "kind"),)

    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(20), default="running")  # running|interrupted|completed|failed
    thread_id: Mapped[str] = mapped_column(String(80), unique=True)
    input_summary: Mapped[dict[str, Any]] = mapped_column(default=dict)  # no PII
    output: Mapped[dict[str, Any] | None] = mapped_column()
    error: Mapped[str | None] = mapped_column(Text)
    steps: Mapped[list[Any]] = mapped_column(default=list)  # trace: [{node, status, ms, at}]
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    retries: Mapped[int] = mapped_column(Integer, default=0)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentCheckpoint(UUIDPk, Base):
    """LangGraph checkpoints persisted by `app.agents.checkpointer.SQLCheckpointSaver`."""

    __tablename__ = "agent_checkpoints"
    __table_args__ = (UniqueConstraint("thread_id", "checkpoint_ns", "checkpoint_id"),)

    thread_id: Mapped[str] = mapped_column(String(80), index=True)
    checkpoint_ns: Mapped[str] = mapped_column(String(200), default="")
    checkpoint_id: Mapped[str] = mapped_column(String(80))
    parent_checkpoint_id: Mapped[str | None] = mapped_column(String(80))
    type: Mapped[str] = mapped_column(String(40))
    checkpoint: Mapped[bytes] = mapped_column(LargeBinary)
    metadata_type: Mapped[str] = mapped_column(String(40))
    metadata_blob: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AgentCheckpointWrite(UUIDPk, Base):
    __tablename__ = "agent_checkpoint_writes"
    __table_args__ = (UniqueConstraint("thread_id", "checkpoint_ns", "checkpoint_id", "task_id", "idx"),)

    thread_id: Mapped[str] = mapped_column(String(80), index=True)
    checkpoint_ns: Mapped[str] = mapped_column(String(200), default="")
    checkpoint_id: Mapped[str] = mapped_column(String(80))
    task_id: Mapped[str] = mapped_column(String(80))
    task_path: Mapped[str] = mapped_column(String(300), default="")
    idx: Mapped[int] = mapped_column(Integer)
    channel: Mapped[str] = mapped_column(String(200))
    type: Mapped[str] = mapped_column(String(40))
    blob: Mapped[bytes] = mapped_column(LargeBinary)


class LLMProviderConfig(UUIDPk, Timestamps, Base):
    """Non-secret provider configuration editable by admins. API keys stay in the environment."""

    __tablename__ = "llm_providers"

    name: Mapped[str] = mapped_column(String(30), unique=True)  # openai|anthropic|gemini|mock
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    default_model: Mapped[str] = mapped_column(String(100))
    models: Mapped[dict[str, Any]] = mapped_column(default=dict)  # {model: {input_per_mtok, output_per_mtok}}
    last_test_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_test_ok: Mapped[bool | None] = mapped_column(Boolean)
    last_test_message: Mapped[str | None] = mapped_column(Text)


class LLMUsageLog(UUIDPk, Base):
    __tablename__ = "llm_usage_logs"
    __table_args__ = (Index("ix_llm_usage_created", "created_at"),)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    workflow_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_workflows.id", ondelete="SET NULL"))
    task: Mapped[str] = mapped_column(String(60))
    provider: Mapped[str] = mapped_column(String(30))
    model: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[str | None] = mapped_column(String(60))
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    retries: Mapped[int] = mapped_column(Integer, default=0)
    success: Mapped[bool] = mapped_column(Boolean, default=True)
    error_code: Mapped[str | None] = mapped_column(String(60))
    structured_valid: Mapped[bool | None] = mapped_column(Boolean)
    is_mock: Mapped[bool] = mapped_column(Boolean, default=False)


class ModelEvaluation(UUIDPk, Timestamps, Base):
    __tablename__ = "model_evaluations"

    suite: Mapped[str] = mapped_column(String(80))
    provider: Mapped[str] = mapped_column(String(30))
    model: Mapped[str] = mapped_column(String(100))
    metrics: Mapped[dict[str, Any]] = mapped_column(default=dict)
    cases: Mapped[list[Any]] = mapped_column(default=list)
    triggered_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class PromptVersion(UUIDPk, Timestamps, Base):
    __tablename__ = "prompt_versions"
    __table_args__ = (UniqueConstraint("key", "version"),)

    key: Mapped[str] = mapped_column(String(80))
    version: Mapped[int] = mapped_column(Integer)
    template: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str | None] = mapped_column(Text)


class RetrievalDocument(UUIDPk, Timestamps, Base):
    __tablename__ = "retrieval_documents"
    __table_args__ = (Index("ix_retrieval_docs_owner_track", "owner_user_id", "track"),)

    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE")
    )  # NULL = global knowledge base
    source: Mapped[str] = mapped_column(String(120))
    source_key: Mapped[str] = mapped_column(String(200), index=True)  # dedupe key, e.g. resource:<id>
    title: Mapped[str] = mapped_column(String(300))
    url: Mapped[str | None] = mapped_column(String(500))
    language: Mapped[str] = mapped_column(String(8), default="en")
    skill: Mapped[str | None] = mapped_column(String(80))
    track: Mapped[str | None] = mapped_column(String(80))
    difficulty: Mapped[int | None] = mapped_column(Integer)
    doc_type: Mapped[str] = mapped_column(String(40), default="resource")
    published_at: Mapped[str | None] = mapped_column(String(30))
    license: Mapped[str | None] = mapped_column(String(120))
    meta: Mapped[dict[str, Any]] = mapped_column(default=dict)
    content_hash: Mapped[str] = mapped_column(String(64))

    chunks: Mapped[list[DocumentChunk]] = relationship(cascade="all, delete-orphan", back_populates="document")


class DocumentChunk(UUIDPk, Base):
    __tablename__ = "document_chunks"

    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("retrieval_documents.id", ondelete="CASCADE"), index=True)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    chunk_index: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    token_count: Mapped[int] = mapped_column(Integer, default=0)
    embedding: Mapped[list[float] | None] = mapped_column(EmbeddingType)
    embedding_model: Mapped[str] = mapped_column(String(80), default="")

    document: Mapped[RetrievalDocument] = relationship(back_populates="chunks")
