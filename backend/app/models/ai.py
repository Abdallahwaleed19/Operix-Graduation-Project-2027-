"""
app/models/ai.py
SQLAlchemy 2.x models for persistent AI chat history, RAG documents/chunks (with pgvector),
and administrator sensitive-data audit logging.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON, TypeDecorator, UserDefinedType

from .base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class _PGVector(UserDefinedType):
    """Lightweight pgvector type without requiring the external pgvector package."""
    cache_ok = True

    def __init__(self, dim: int = 1536) -> None:
        self.dim = dim

    def get_col_spec(self, **kw: Any) -> str:
        return f"VECTOR({self.dim})"

    def bind_processor(self, dialect):
        def process(value):
            if value is None:
                return None
            if isinstance(value, str):
                return value
            return "[" + ",".join(str(float(x)) for x in value) + "]"
        return process

    def result_processor(self, dialect, coltype):
        def process(value):
            if value is None:
                return None
            if isinstance(value, list):
                return value
            if isinstance(value, str):
                s = value.strip().strip("[]")
                return [float(x) for x in s.split(",") if x] if s else []
            return list(value)
        return process


class VectorOrJSON(TypeDecorator):
    """
    Uses PostgreSQL VECTOR(dim) on PostgreSQL, and JSON on SQLite/tests
    so unit tests run cleanly without pgvector installed locally.
    """
    impl = JSON
    cache_ok = True

    def __init__(self, dim: int = 1536) -> None:
        super().__init__()
        self.dim = dim

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(_PGVector(self.dim))
        return dialect.type_descriptor(JSON())


class AIConversation(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "ai_conversations"
    __table_args__ = (
        Index("ai_conversations_owner_idx", "factory_id", "user_id", "updated_at"),
    )

    factory_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("factories.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="New Chat")

    messages = relationship(
        "AIMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="AIMessage.created_at.asc()",
    )


class AIMessage(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "ai_messages"
    __table_args__ = (
        Index("ai_messages_conv_idx", "conversation_id", "created_at"),
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ai_conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    factory_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("factories.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # 'user' | 'assistant'
    content: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="en")
    structured_data: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=True,
    )
    citations: Mapped[Optional[List[Dict[str, Any]]]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=True,
    )
    suggested_actions: Mapped[Optional[List[Dict[str, Any]]]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=True,
    )
    follow_up_questions: Mapped[Optional[List[str]]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    conversation = relationship("AIConversation", back_populates="messages")


class AIDocument(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "ai_documents"
    __table_args__ = (
        Index("ai_documents_factory_idx", "factory_id", "classification"),
    )

    factory_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("factories.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    source_type: Mapped[str] = mapped_column(String(60), nullable=False, default="safety_manual")
    source_ref: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    classification: Mapped[str] = mapped_column(String(20), nullable=False, default="ordinary")
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="en")
    content_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    chunks = relationship(
        "AIDocumentChunk",
        back_populates="document",
        cascade="all, delete-orphan",
    )


class AIDocumentChunk(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "ai_document_chunks"
    __table_args__ = (
        Index("ai_document_chunks_factory_idx", "factory_id", "classification"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ai_documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    factory_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("factories.id", ondelete="CASCADE"),
        nullable=False,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    chunk_metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        "metadata",
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=True,
    )
    embedding: Mapped[Optional[List[float]]] = mapped_column(VectorOrJSON(1536), nullable=True)
    classification: Mapped[str] = mapped_column(String(20), nullable=False, default="ordinary")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    document = relationship("AIDocument", back_populates="chunks")


class AIAuditLog(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "ai_audit_logs"
    __table_args__ = (
        Index("ai_audit_logs_factory_idx", "factory_id", "created_at"),
        Index("ai_audit_logs_user_idx", "user_id", "created_at"),
    )

    factory_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("factories.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    role_code: Mapped[str] = mapped_column(String(40), nullable=False)
    data_category: Mapped[str] = mapped_column(String(30), nullable=False)
    operation: Mapped[str] = mapped_column(String(80), nullable=False)
    outcome: Mapped[str] = mapped_column(String(20), nullable=False)  # 'allowed' | 'denied'
    record_ids: Mapped[Optional[List[str]]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=True,
    )
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
