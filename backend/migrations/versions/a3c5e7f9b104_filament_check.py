"""filament check at print start

Revision ID: a3c5e7f9b104
Revises: d6f1a8b3c920
Create Date: 2026-12-14 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a3c5e7f9b104'
down_revision: Union[str, Sequence[str], None] = 'd6f1a8b3c920'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('jobs', sa.Column('check', sa.JSON(), nullable=True))
    op.add_column('limits', sa.Column('reserve_pct', sa.Integer(), server_default='10', nullable=False))
    op.add_column('limits', sa.Column('reserve_grams', sa.Integer(), server_default='10', nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('limits') as batch:
        batch.drop_column('reserve_grams')
        batch.drop_column('reserve_pct')
    with op.batch_alter_table('jobs') as batch:
        batch.drop_column('check')
