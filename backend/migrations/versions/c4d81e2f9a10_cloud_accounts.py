"""bambu cloud accounts and printer connection mode

Revision ID: c4d81e2f9a10
Revises: 7b3e21d57107
Create Date: 2026-12-13 21:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c4d81e2f9a10'
down_revision: Union[str, Sequence[str], None] = '7b3e21d57107'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('cloud_accounts',
    sa.Column('email', sa.String(), nullable=False),
    sa.Column('region', sa.String(), nullable=False),
    sa.Column('username', sa.String(), nullable=False),
    sa.Column('client_id', sa.String(), nullable=False),
    sa.Column('encrypted_token', sa.LargeBinary(), nullable=False),
    sa.Column('encrypted_refresh', sa.LargeBinary(), nullable=True),
    sa.Column('expires', sa.Float(), nullable=False),
    sa.Column('status', sa.String(), nullable=False),
    sa.Column('message', sa.String(), nullable=False),
    sa.Column('retry_at', sa.Float(), nullable=True),
    sa.Column('revision', sa.Integer(), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('email', 'region'),
    sqlite_autoincrement=True
    )
    # Plain ADD COLUMN: rebuilding printers on SQLite would fail while AMS and
    # job rows reference it with foreign keys enabled.
    op.add_column('printers', sa.Column('connection', sa.String(), server_default='local', nullable=False))
    if op.get_bind().dialect.name == 'sqlite':
        op.execute('ALTER TABLE printers ADD COLUMN account_id INTEGER REFERENCES cloud_accounts (id)')
    else:
        op.add_column('printers', sa.Column('account_id', sa.Integer(), nullable=True))
        op.create_foreign_key('fk_printers_account_id', 'printers', 'cloud_accounts', ['account_id'], ['id'])


def downgrade() -> None:
    """Downgrade schema."""
    if op.get_bind().dialect.name == 'sqlite':
        # SQLite cannot drop a column with a foreign key, and rebuilding printers
        # would cascade-delete its AMS units, jobs and services. Stop with a clear
        # message; the database stays consistent at this revision.
        raise RuntimeError(
            'Downgrading below c4d81e2f9a10 is not supported on SQLite. '
            'Restore a backup made with the older version instead.'
        )
    if op.get_bind().dialect.name != 'sqlite':
        op.drop_constraint('fk_printers_account_id', 'printers', type_='foreignkey')
    op.drop_column('printers', 'account_id')
    op.drop_column('printers', 'connection')
    op.drop_table('cloud_accounts')
