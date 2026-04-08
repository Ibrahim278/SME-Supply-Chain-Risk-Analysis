"""Add srmf_configs JSONB table.

Revision ID: f8cb4f2510a6
Revises: 63918195dbc7
Create Date: 2026-03-31
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "f8cb4f2510a6"
down_revision = "63918195dbc7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "srmf_configs",
        sa.Column("key", sa.String(100), primary_key=True),
        sa.Column("data", JSONB, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("srmf_configs")
