"""Additive migration for Smart Camera Discovery, Edge Agents, and AI metadata.

Revision ID: 0001_smart_camera_edge_ai
Revises: 0000_core_mvp_baseline
Create Date: 2026-12-04 00:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_smart_camera_edge_ai"
down_revision: Union[str, None] = "0000_core_mvp_baseline"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("cameras", sa.Column("mac_address", sa.String(length=17), nullable=True))
    op.add_column("cameras", sa.Column("current_ip", sa.String(length=45), nullable=True))
    op.add_column("cameras", sa.Column("previous_ip", sa.String(length=45), nullable=True))
    op.add_column("cameras", sa.Column("manufacturer", sa.String(length=80), nullable=True))
    op.add_column("cameras", sa.Column("model", sa.String(length=80), nullable=True))
    op.add_column(
        "cameras",
        sa.Column("onvif_supported", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column("cameras", sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "edge_agents",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("factory_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("agent_key_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="pending"),
        sa.Column("version", sa.String(length=32), nullable=True),
        sa.Column("hostname", sa.String(length=120), nullable=True),
        sa.Column("network_cidrs", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("last_heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["factory_id"], ["factories.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("factory_id", "id", name="uq_edge_agent_factory_id"),
        sa.UniqueConstraint("factory_id", "name", name="uq_edge_agent_factory_name"),
    )
    op.create_index("edge_agents_factory_status_idx", "edge_agents", ["factory_id", "status"], unique=False)

    op.create_table(
        "camera_discovery_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("factory_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("requested_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="pending"),
        sa.Column("target_cidrs", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["agent_id"], ["edge_agents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["factory_id"], ["factories.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "discovery_sessions_factory_status_idx",
        "camera_discovery_sessions",
        ["factory_id", "status"],
        unique=False,
    )

    op.create_table(
        "discovered_cameras",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("factory_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("matched_camera_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("mac_address", sa.String(length=17), nullable=True),
        sa.Column("mac_confidence", sa.String(length=16), nullable=False, server_default="unknown"),
        sa.Column("ip_address", sa.String(length=45), nullable=False),
        sa.Column("manufacturer", sa.String(length=80), nullable=True),
        sa.Column("model", sa.String(length=80), nullable=True),
        sa.Column("onvif_supported", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("rtsp_available", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("rtsp_urls", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("match_status", sa.String(length=24), nullable=False, server_default="discovered"),
        sa.Column("conflict_reason", sa.Text(), nullable=True),
        sa.Column("confirmed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["confirmed_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["factory_id"], ["factories.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["factory_id", "matched_camera_id"],
            ["cameras.factory_id", "cameras.id"],
            name="fk_discovered_matched_camera",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(["session_id"], ["camera_discovery_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("discovered_cameras_session_idx", "discovered_cameras", ["factory_id", "session_id"], unique=False)


def downgrade() -> None:
    op.drop_index("discovered_cameras_session_idx", table_name="discovered_cameras")
    op.drop_table("discovered_cameras")
    op.drop_index("discovery_sessions_factory_status_idx", table_name="camera_discovery_sessions")
    op.drop_table("camera_discovery_sessions")
    op.drop_index("edge_agents_factory_status_idx", table_name="edge_agents")
    op.drop_table("edge_agents")

    op.drop_column("cameras", "last_seen_at")
    op.drop_column("cameras", "onvif_supported")
    op.drop_column("cameras", "model")
    op.drop_column("cameras", "manufacturer")
    op.drop_column("cameras", "previous_ip")
    op.drop_column("cameras", "current_ip")
    op.drop_column("cameras", "mac_address")
