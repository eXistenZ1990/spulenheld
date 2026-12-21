"""Keep printer checklists and historical task states."""

import sqlalchemy as sa
from alembic import op

revision = "ceb501a7826f"
down_revision = "bc70f318492e"


def upgrade() -> None:
    op.add_column(
        "printers",
        sa.Column("service_checklist", sa.JSON(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "printer_services",
        sa.Column("checklist", sa.JSON(), nullable=False, server_default="[]"),
    )


def downgrade() -> None:
    op.drop_column("printer_services", "checklist")
    op.drop_column("printers", "service_checklist")
