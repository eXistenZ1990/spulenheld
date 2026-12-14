"""print costs: electricity price and printer power

Revision ID: b5e19c3d7a42
Revises: a9d4f7c2e815
Create Date: 2026-12-13 23:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b5e19c3d7a42'
down_revision: Union[str, Sequence[str], None] = 'a9d4f7c2e815'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('limits', sa.Column('kwh_price', sa.Float(), nullable=True))
    op.add_column('printers', sa.Column('watts', sa.Integer(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('printers') as batch:
        batch.drop_column('watts')
    with op.batch_alter_table('limits') as batch:
        batch.drop_column('kwh_price')
