"""add_sub_heading_to_applications

Revision ID: f8a9b7c6d5e4
Revises: 89c5f87cb4c7
Create Date: 2025-12-19 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f8a9b7c6d5e4'
down_revision: Union[str, Sequence[str], None] = '89c5f87cb4c7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add sub_heading column to applications table."""
    op.add_column('applications', sa.Column('sub_heading', sa.String(length=150), nullable=True))


def downgrade() -> None:
    """Remove sub_heading column from applications table."""
    op.drop_column('applications', 'sub_heading')
