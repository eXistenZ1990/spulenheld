"""prusa printers over PrusaLink

Revision ID: c2f7a9d4e518
Revises: b8e4d2a6c113
Create Date: 2026-12-16 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c2f7a9d4e518'
down_revision: Union[str, Sequence[str], None] = 'b8e4d2a6c113'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('printers', sa.Column('login', sa.String(), nullable=True))
    # Prusa models become connectable over PrusaLink without waiting for the
    # next printer catalog refresh.
    op.execute(
        "UPDATE printer_catalog SET connectable = true WHERE vendor = 'Prusa'"
    )


def downgrade() -> None:
    """Downgrade schema.

    Older builds know no PrusaLink: without the login they would send a
    Digest password as a plain-text API key. Prusa printers must be
    disconnected first.
    """
    bind = op.get_bind()
    count = bind.execute(
        sa.text("SELECT COUNT(*) FROM printers WHERE connection = 'prusalink'")
    ).scalar()
    if count:
        raise RuntimeError(
            "Switch Prusa printers to another connection before downgrading."
        )
    op.execute(
        "UPDATE printer_catalog SET connectable = false WHERE vendor = 'Prusa'"
    )
    if bind.dialect.name == "sqlite":
        # A batch rebuild would drop printers, which jobs and AMS units
        # reference while foreign keys are on. SQLite 3.35+ drops columns.
        op.execute("ALTER TABLE printers DROP COLUMN login")
    else:
        op.drop_column('printers', 'login')
