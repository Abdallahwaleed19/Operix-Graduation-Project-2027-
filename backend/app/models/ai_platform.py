"""
app/models/ai_platform.py
SQLAlchemy 2.x models for the Global Multi-Tenant AI Platform:
  - AIModel (Plug-and-Play Model Registry + Open-Vocabulary prompts + Handover Checklist)
  - CameraModelAssignment (Per-camera AI model bindings)
  - CalibrationSample (Upload/Live Auto-Labeling + Active Learning + Hard Negatives)
  - IncidentFeedback (Valid Violation vs False Alarm human feedback loop)
  - AITrainingJob (Per-factory Replay Fine-Tuning + mAP@50 Quality Gate)
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from .base import Base, TimestampMixin, UUIDPrimaryKeyMixin

_JSON_TYPE = JSON().with_variant(JSONB(), "postgresql")


class AIModel(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "ai_models"
    __table_args__ = (
        UniqueConstraint("factory_id", "model_key", "version", name="uq_ai_models_factory_key_ver"),
        CheckConstraint("model_format IN ('pt', 'onnx', 'open_vocab')", name="ck_ai_models_format"),
        CheckConstraint("confidence_threshold >= 0.0 AND confidence_threshold <= 1.0", name="ck_ai_models_conf"),
        CheckConstraint("iou_threshold >= 0.0 AND iou_threshold <= 1.0", name="ck_ai_models_iou"),
        Index("ai_models_factory_active_idx", "factory_id", "is_active"),
    )

    factory_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("factories.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    model_key: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(Text, nullable=False, default="1.0.0")
    task_type: Mapped[str] = mapped_column(Text, nullable=False, default="generic_custom")
    provider_type: Mapped[str] = mapped_column(Text, nullable=False, default="ultralytics")
    model_format: Mapped[str] = mapped_column(Text, nullable=False, default="pt")
    weights_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    weights_storage_key: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sha256: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    file_size_bytes: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    confidence_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=0.45)
    iou_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=0.50)
    imgsz: Mapped[int] = mapped_column(Integer, nullable=False, default=640)
    target_fps: Mapped[float] = mapped_column(Float, nullable=False, default=3.0)
    ultralytics_version: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    class_map_json: Mapped[Dict[str, Any]] = mapped_column(_JSON_TYPE, nullable=False, default=dict)
    open_vocab_prompts: Mapped[Optional[List[str]]] = mapped_column(_JSON_TYPE, nullable=True)
    evaluation_metrics: Mapped[Optional[Dict[str, Any]]] = mapped_column(_JSON_TYPE, nullable=True)
    handover_checklist: Mapped[Optional[Dict[str, Any]]] = mapped_column(_JSON_TYPE, nullable=True)
    hardware_profile: Mapped[str] = mapped_column(Text, nullable=False, default="quadro_p620_4gb")
    status: Mapped[str] = mapped_column(Text, nullable=False, default="ready")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    assignments = relationship(
        "CameraModelAssignment",
        back_populates="model",
        cascade="all, delete-orphan",
    )


class CameraModelAssignment(Base):
    __tablename__ = "camera_model_assignments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["factory_id", "camera_id"],
            ["cameras.factory_id", "cameras.id"],
            name="fk_cam_model_camera",
            ondelete="CASCADE",
        ),
        Index("camera_model_assignments_cam_idx", "factory_id", "camera_id", "is_enabled"),
    )

    factory_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("factories.id", ondelete="CASCADE"),
        primary_key=True,
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
    )
    model_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ai_models.id", ondelete="CASCADE"),
        primary_key=True,
    )
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    confidence_override: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    target_fps_override: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    open_vocab_override: Mapped[Optional[List[str]]] = mapped_column(_JSON_TYPE, nullable=True)
    assigned_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    model = relationship("AIModel", back_populates="assignments")


class CalibrationSample(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "calibration_samples"
    __table_args__ = (
        Index("calibration_samples_factory_review_idx", "factory_id", "review_status", "needs_active_review"),
    )

    factory_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("factories.id", ondelete="CASCADE"),
        nullable=False,
    )
    camera_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    source_type: Mapped[str] = mapped_column(Text, nullable=False, default="upload_image")
    filename: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    content_type: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    storage_key: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    preview_data_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    target_prompts: Mapped[Optional[List[str]]] = mapped_column(_JSON_TYPE, nullable=True)
    auto_labels: Mapped[List[Dict[str, Any]]] = mapped_column(_JSON_TYPE, nullable=False, default=list)
    reviewed_labels: Mapped[Optional[List[Dict[str, Any]]]] = mapped_column(_JSON_TYPE, nullable=True)
    avg_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    needs_active_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    review_status: Mapped[str] = mapped_column(Text, nullable=False, default="pending_review")
    is_hard_negative: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    incident_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    uploaded_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class IncidentFeedback(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "incident_feedback"
    __table_args__ = (
        ForeignKeyConstraint(
            ["factory_id", "incident_id"],
            ["incidents.factory_id", "incidents.id"],
            name="fk_incident_feedback_incident",
            ondelete="CASCADE",
        ),
        CheckConstraint("verdict IN ('valid_violation', 'false_alarm')", name="ck_incident_feedback_verdict"),
        Index("incident_feedback_factory_inc_idx", "factory_id", "incident_id", "created_at"),
    )

    factory_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("factories.id", ondelete="CASCADE"),
        nullable=False,
    )
    incident_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    verdict: Mapped[str] = mapped_column(Text, nullable=False)
    reviewer_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    hard_negative_saved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    calibration_sample_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("calibration_samples.id", ondelete="SET NULL"),
        nullable=True,
    )
    snapshot_ref: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class AITrainingJob(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "ai_training_jobs"
    __table_args__ = (
        Index("ai_training_jobs_factory_time_idx", "factory_id", "created_at"),
    )

    factory_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("factories.id", ondelete="CASCADE"),
        nullable=False,
    )
    base_model_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ai_models.id", ondelete="SET NULL"),
        nullable=True,
    )
    target_model_name: Mapped[str] = mapped_column(Text, nullable=False)
    target_version: Mapped[str] = mapped_column(Text, nullable=False, default="1.0.1")
    compute_target: Mapped[str] = mapped_column(Text, nullable=False, default="serverless_gpu")
    compute_provider: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    replay_ratio: Mapped[float] = mapped_column(Float, nullable=False, default=0.30)
    epochs: Mapped[int] = mapped_column(Integer, nullable=False, default=25)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    hard_negative_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    baseline_map50: Mapped[float] = mapped_column(Float, nullable=False, default=0.80)
    candidate_map50: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    quality_gate_passed: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    promotion_decision: Mapped[str] = mapped_column(Text, nullable=False, default="pending")
    status: Mapped[str] = mapped_column(Text, nullable=False, default="queued")
    metrics_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(_JSON_TYPE, nullable=True)
    external_job_ref: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    resulting_model_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ai_models.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
