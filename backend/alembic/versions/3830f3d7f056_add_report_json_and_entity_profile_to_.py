"""Add report_json and entity_profile to assessments

Revision ID: 3830f3d7f056
Revises: ebb9297c54a8
Create Date: 2026-04-02 23:13:45.977278

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '3830f3d7f056'
down_revision: Union[str, Sequence[str], None] = 'ebb9297c54a8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('assessments', sa.Column('report_json', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('assessments', sa.Column('entity_profile', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    op.drop_column('assessments', 'entity_profile')
    op.drop_column('assessments', 'report_json')
