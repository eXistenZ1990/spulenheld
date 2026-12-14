"""external printers (Klipper, OctoPrint)

Revision ID: b8e4d2a6c113
Revises: a3c5e7f9b104
Create Date: 2026-12-14 22:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b8e4d2a6c113'
down_revision: Union[str, Sequence[str], None] = 'a3c5e7f9b104'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('printers', sa.Column('external_code', sa.String(), nullable=True))
    op.create_index(
        'ix_printers_external_code', 'printers', ['external_code'], unique=True
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_printers_external_code', table_name='printers')
    with op.batch_alter_table('printers') as batch:
        batch.drop_column('external_code')
