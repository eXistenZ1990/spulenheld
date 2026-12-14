"""filament catalog from community databases

Revision ID: e7a2c9d41b53
Revises: c4d81e2f9a10
Create Date: 2026-12-13 22:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e7a2c9d41b53'
down_revision: Union[str, Sequence[str], None] = 'c4d81e2f9a10'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('catalog',
    sa.Column('source', sa.String(), nullable=False),
    sa.Column('ref', sa.String(), nullable=False),
    sa.Column('manufacturer', sa.String(), nullable=False),
    sa.Column('name', sa.String(), nullable=False),
    sa.Column('material', sa.String(), nullable=False),
    sa.Column('density', sa.Float(), nullable=False),
    sa.Column('weight', sa.Float(), nullable=False),
    sa.Column('spool_weight', sa.Float(), nullable=True),
    sa.Column('diameter', sa.Float(), nullable=False),
    sa.Column('colors', sa.JSON(), nullable=False),
    sa.Column('nozzle_min', sa.Integer(), nullable=True),
    sa.Column('nozzle_max', sa.Integer(), nullable=True),
    sa.Column('bed_min', sa.Integer(), nullable=True),
    sa.Column('bed_max', sa.Integer(), nullable=True),
    sa.Column('finish', sa.String(), nullable=False),
    sa.Column('translucent', sa.Boolean(), nullable=False),
    sa.Column('glow', sa.Boolean(), nullable=False),
    sa.Column('search', sa.String(), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('ref')
    )
    op.create_index(op.f('ix_catalog_manufacturer'), 'catalog', ['manufacturer'], unique=False)
    op.create_table('catalog_sources',
    sa.Column('url', sa.String(), nullable=False),
    sa.Column('synced', sa.Float(), nullable=True),
    sa.Column('count', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(), nullable=False),
    sa.Column('message', sa.String(), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('url')
    )
    # Plain ADD COLUMN: rebuilding products on SQLite would fail while spools
    # reference it with foreign keys enabled.
    op.add_column('products', sa.Column('catalog_ref', sa.String(), nullable=True))
    op.create_index(op.f('ix_products_catalog_ref'), 'products', ['catalog_ref'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_products_catalog_ref'), table_name='products')
    op.drop_column('products', 'catalog_ref')
    op.drop_table('catalog_sources')
    op.drop_index(op.f('ix_catalog_manufacturer'), table_name='catalog')
    op.drop_table('catalog')
