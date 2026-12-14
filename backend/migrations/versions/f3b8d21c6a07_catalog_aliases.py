"""catalog aliases for spools listed under several source ids

Revision ID: f3b8d21c6a07
Revises: e7a2c9d41b53
Create Date: 2026-12-13 23:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f3b8d21c6a07'
down_revision: Union[str, Sequence[str], None] = 'e7a2c9d41b53'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('catalog', sa.Column('aliases', sa.JSON(), server_default='[]', nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('catalog', 'aliases')
