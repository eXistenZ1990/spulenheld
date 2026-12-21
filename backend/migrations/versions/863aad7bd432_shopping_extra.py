"""Store manual shopping quantities independently of stock targets."""

import sqlalchemy as sa
from alembic import op

revision = "863aad7bd432"
down_revision = "ceb501a7826f"


def upgrade() -> None:
    op.add_column(
        "products",
        sa.Column("shopping_extra", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("products", "shopping_extra")
