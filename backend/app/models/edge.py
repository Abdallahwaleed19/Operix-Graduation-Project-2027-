"""
app/models/edge.py
Additive SQLAlchemy models for OptiWork Edge Agents and Smart Camera Discovery.
Strictly factory-scoped with composite/direct foreign keys to factories and cameras.
"""
from datetime import datetime, timezone
from typing import Any, Optional
import uuid

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class EdgeAgent(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Registered factory-local OptiWork Edge Agent."""

    __tablename__ = "edge_agents"
    __table_args__ = (
        UniqueConstraint("factory_id", "id", name="uq_edge_agent_factory_id"),
        UniqueConstraint("factory_id", "name", name="uq_edge_agent_factory_name"),
        Index("edge_agents_factory_status_idx", "factory_id", "status"),
    )

    factory_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("factories.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    agent_key_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    version: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    hostname: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    network_cidrs: Mapped[Optional[Any]] = mapped_column(JSONB, nullable=True)
    last_heartbeat_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    discovery_sessions = relationship(
        "CameraDiscoverySession",
        back_populates="agent",
        cascade="all, delete-orphan",
    )


class CameraDiscoverySession(Base, UUIDPrimaryKeyMixin):
    """Administrator-initiated smart camera discovery command & lifecycle."""

    __tablename__ = "camera_discovery_sessions"
    __table_args__ = (
        Index("discovery_sessions_factory_status_idx", "factory_id", "status"),
    )

    factory_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("factories.id", ondelete="CASCADE"),
        nullable=False,
    )
    agent_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("edge_agents.id", ondelete="SET NULL"),
        nullable=True,
    )
    requested_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    target_cidrs: Mapped[Optional[Any]] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    agent = relationship("EdgeAgent", back_populates="discovery_sessions")
    discovered_cameras = relationship(
        "DiscoveredCamera",
        back_populates="session",
        cascade="all, delete-orphan",
    )


class DiscoveredCamera(Base, UUIDPrimaryKeyMixin):
    """Device reported by an Edge Agent during a discovery session."""

    __tablename__ = "discovered_cameras"
    __table_args__ = (
        ForeignKeyConstraint(
            ["factory_id", "matched_camera_id"],
            ["cameras.factory_id", "cameras.id"],
            name="fk_discovered_matched_camera",
            ondelete="SET NULL",
        ),
        Index("discovered_cameras_session_idx", "factory_id", "session_id"),
    )

    factory_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("factories.id", ondelete="CASCADE"),
        nullable=False,
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("camera_discovery_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    matched_camera_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    mac_address: Mapped[Optional[str]] = mapped_column(String(17), nullable=True)
    mac_confidence: Mapped[str] = mapped_column(String(16), nullable=False, default="unknown")
    ip_address: Mapped[str] = mapped_column(String(45), nullable=False)
    manufacturer: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    model: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    onvif_supported: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    rtsp_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    rtsp_urls: Mapped[Optional[Any]] = mapped_column(JSONB, nullable=True)
    match_status: Mapped[str] = mapped_column(String(24), nullable=False, default="discovered")
    conflict_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    confirmed_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    session = relationship("CameraDiscoverySession", back_populates="discovered_cameras")


class EdgePairingRequest(Base, UUIDPrimaryKeyMixin):
    """Short-lived device pairing request for zero-config Edge Agent onboarding."""

    __tablename__ = "edge_pairing_requests"
    __table_args__ = (
        Index("edge_pairing_code_idx", "pairing_code"),
    )

    pairing_code: Mapped[str] = mapped_column(String(16), nullable=False, unique=True)
    pairing_secret_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    hostname: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    version: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    network_cidrs: Mapped[Optional[Any]] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    factory_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    agent_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    issued_agent_key: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
