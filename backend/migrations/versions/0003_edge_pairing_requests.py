"""Add edge_pairing_requests table for zero-config Edge Agent auto-pairing.

Revision ID: 0003_edge_pairing_requests
Revises: 0002_edge_rls_auth_fn
Create Date: 2026-12-04 00:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003_edge_pairing_requests"
down_revision: Union[str, None] = "0002_edge_rls_auth_fn"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "edge_pairing_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pairing_code", sa.String(length=16), nullable=False),
        sa.Column("pairing_secret_hash", sa.String(length=64), nullable=False),
        sa.Column("hostname", sa.String(length=120), nullable=True),
        sa.Column("version", sa.String(length=32), nullable=True),
        sa.Column("network_cidrs", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="pending"),
        sa.Column("factory_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("issued_agent_key", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("pairing_code"),
    )
    op.create_index("edge_pairing_code_idx", "edge_pairing_requests", ["pairing_code"], unique=False)


def downgrade() -> None:
    op.drop_index("edge_pairing_code_idx", table_name="edge_pairing_requests")
    op.drop_table("edge_pairing_requests")
