"""Add srmf_config_audit table for tracking admin config changes.

Revision ID: a1b2c3d4e5f6
Revises: 3830f3d7f056
Create Date: 2026-04-03
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "a1b2c3d4e5f6"
down_revision = "3830f3d7f056"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "srmf_config_audit",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("config_key", sa.String(100), nullable=False, index=True),
        sa.Column("patch", JSONB, nullable=False),
        sa.Column("snapshot_before", sa.Text, nullable=False),
        sa.Column("snapshot_after", sa.Text, nullable=False),
        sa.Column(
            "changed_by",
            UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
        ),
    )


def downgrade() -> None:
    op.drop_table("srmf_config_audit")
