"""add_invitation_table

Revision ID: 0896eb8b9bdb
Revises: 6352c12ccbbf
Create Date: 2025-12-16 10:58:42.701457

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0896eb8b9bdb'
down_revision: Union[str, Sequence[str], None] = '6352c12ccbbf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Create invitation_status enum (new enum type)
    op.execute("CREATE TYPE invitation_status AS ENUM ('PENDING', 'ACCEPTED', 'EXPIRED', 'CANCELLED')")

    # Create invitations table using raw SQL to avoid SQLAlchemy trying to recreate user_role enum
    op.execute("""
        CREATE TABLE invitations (
            id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            email VARCHAR(255) NOT NULL,
            invited_role user_role NOT NULL,
            practice_id UUID,
            invited_by UUID NOT NULL,
            token VARCHAR(100) NOT NULL UNIQUE,
            status invitation_status NOT NULL DEFAULT 'PENDING',
            expires_at TIMESTAMPTZ NOT NULL,
            accepted_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT fk_invitations_invited_by FOREIGN KEY (invited_by) REFERENCES users(id) ON DELETE CASCADE,
            CONSTRAINT fk_invitations_practice_id FOREIGN KEY (practice_id) REFERENCES practices(id) ON DELETE SET NULL
        )
    """)

    # Create indexes
    op.create_index('idx_invitation_email', 'invitations', ['email'], unique=False)
    op.create_index('idx_invitation_expires_at', 'invitations', ['expires_at'], unique=False)
    op.create_index('idx_invitation_status', 'invitations', ['status'], unique=False)
    op.create_index('idx_invitation_token', 'invitations', ['token'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    # Drop indexes
    op.drop_index('idx_invitation_token', table_name='invitations')
    op.drop_index('idx_invitation_status', table_name='invitations')
    op.drop_index('idx_invitation_expires_at', table_name='invitations')
    op.drop_index('idx_invitation_email', table_name='invitations')

    # Drop table
    op.drop_table('invitations')

    # Drop invitation_status enum
    op.execute("DROP TYPE invitation_status")
