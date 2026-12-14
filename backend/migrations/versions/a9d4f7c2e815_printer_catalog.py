"""printer catalog from the OrcaSlicer profile library

Revision ID: a9d4f7c2e815
Revises: f3b8d21c6a07
Create Date: 2026-12-13 23:55:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a9d4f7c2e815'
down_revision: Union[str, Sequence[str], None] = 'f3b8d21c6a07'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('printer_catalog',
    sa.Column('ref', sa.String(), nullable=False),
    sa.Column('vendor', sa.String(), nullable=False),
    sa.Column('manufacturer', sa.String(), nullable=False),
    sa.Column('series', sa.String(), nullable=False),
    sa.Column('name', sa.String(), nullable=False),
    sa.Column('full_name', sa.String(), nullable=False),
    sa.Column('model_id', sa.String(), nullable=True),
    sa.Column('connectable', sa.Boolean(), nullable=False),
    sa.Column('search', sa.String(), nullable=False),
    sa.Column('image', sa.LargeBinary(), nullable=True),
    sa.Column('image_status', sa.String(), server_default='', nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('ref')
    )
    op.create_index(op.f('ix_printer_catalog_manufacturer'), 'printer_catalog', ['manufacturer'], unique=False)
    op.create_index(op.f('ix_printer_catalog_model_id'), 'printer_catalog', ['model_id'], unique=False)
    op.create_table('printer_catalog_sources',
    sa.Column('url', sa.String(), nullable=False),
    sa.Column('synced', sa.Float(), nullable=True),
    sa.Column('count', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(), nullable=False),
    sa.Column('message', sa.String(), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('url')
    )
    # Plain ADD COLUMN: rebuilding printers on SQLite would fail while AMS
    # units and jobs reference it with foreign keys enabled.
    op.add_column('printers', sa.Column('catalog_ref', sa.String(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('printers', 'catalog_ref')
    op.drop_table('printer_catalog_sources')
    op.drop_index(op.f('ix_printer_catalog_model_id'), table_name='printer_catalog')
    op.drop_index(op.f('ix_printer_catalog_manufacturer'), table_name='printer_catalog')
    op.drop_table('printer_catalog')
