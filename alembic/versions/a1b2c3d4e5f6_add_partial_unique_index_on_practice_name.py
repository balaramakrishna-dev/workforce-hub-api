"""add_partial_unique_indexes_on_practice_name_and_code

Revision ID: a1b2c3d4e5f6
Revises: 54e8805bf749
Create Date: 2025-12-13 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = '54e8805bf749'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Drop the existing unique constraints on name and code
    op.drop_constraint('practices_name_key', 'practices', type_='unique')
    op.drop_constraint('practices_code_key', 'practices', type_='unique')

    # Create partial unique indexes (only for non-deleted records)
    # This allows reusing names and codes from deleted practices
    op.execute("""
        CREATE UNIQUE INDEX uq_practice_name_active
        ON practices (name)
        WHERE is_deleted = FALSE
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_practice_code_active
        ON practices (code)
        WHERE is_deleted = FALSE
    """)


def downgrade() -> None:
    """Downgrade schema."""
    # Drop the partial unique indexes
    op.drop_index('uq_practice_name_active', table_name='practices')
    op.drop_index('uq_practice_code_active', table_name='practices')

    # Restore the original unique constraints
    op.create_unique_constraint('practices_name_key', 'practices', ['name'])
    op.create_unique_constraint('practices_code_key', 'practices', ['code'])
