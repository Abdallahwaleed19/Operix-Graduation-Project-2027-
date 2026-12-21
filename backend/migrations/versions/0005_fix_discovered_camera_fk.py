"""Fix fk_discovered_matched_camera to use ON DELETE SET NULL (matched_camera_id).

Revision ID: 0005_fix_discovered_camera_fk
Revises: 0004_ai_rag_and_reconciliation
Create Date: 2026-12-21 00:00:00.000000
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0005_fix_discovered_camera_fk"
down_revision: Union[str, None] = "0004_ai_rag_and_reconciliation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE discovered_cameras
            DROP CONSTRAINT IF EXISTS fk_discovered_matched_camera;
        ALTER TABLE discovered_cameras
            ADD CONSTRAINT fk_discovered_matched_camera
            FOREIGN KEY (factory_id, matched_camera_id)
            REFERENCES cameras (factory_id, id)
            ON DELETE SET NULL (matched_camera_id);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE discovered_cameras
            DROP CONSTRAINT IF EXISTS fk_discovered_matched_camera;
        ALTER TABLE discovered_cameras
            ADD CONSTRAINT fk_discovered_matched_camera
            FOREIGN KEY (factory_id, matched_camera_id)
            REFERENCES cameras (factory_id, id)
            ON DELETE SET NULL;
        """
    )
