"""manufacturer barcodes on products

Revision ID: d6f1a8b3c920
Revises: b5e19c3d7a42
Create Date: 2026-12-14 16:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd6f1a8b3c920'
down_revision: Union[str, Sequence[str], None] = 'b5e19c3d7a42'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('products', sa.Column('barcodes', sa.JSON(), server_default='[]', nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('products', 'barcodes')
