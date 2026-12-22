"""Keep price alerts independent of inventory assignments."""

import sqlalchemy as sa
from alembic import op

revision = "ee7a60bf91da"
down_revision = "c18677e91d22"


def upgrade():
    op.create_table(
        "shop_watches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("sku", sa.String(), nullable=False, unique=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("target", sa.Integer()),
        sa.Column("restock", sa.Boolean(), nullable=False),
    )
    op.execute("""
        INSERT INTO shop_watches (sku, name, target, restock)
        SELECT bambu_sku, MIN(name), MAX(bambu_target),
               CASE WHEN SUM(CASE WHEN bambu_restock THEN 1 ELSE 0 END) > 0 THEN true ELSE false END
        FROM products
        WHERE bambu_sku IS NOT NULL AND bambu_sku <> '-' AND (bambu_restock OR bambu_target IS NOT NULL)
        GROUP BY bambu_sku
    """)
    op.drop_column("products", "bambu_target")
    op.drop_column("products", "bambu_restock")


def downgrade():
    op.add_column("products", sa.Column("bambu_target", sa.Integer()))
    op.add_column(
        "products",
        sa.Column(
            "bambu_restock", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    op.execute("""
        UPDATE products SET
            bambu_target = (SELECT target FROM shop_watches WHERE sku = products.bambu_sku),
            bambu_restock = (SELECT restock FROM shop_watches WHERE sku = products.bambu_sku)
        WHERE bambu_sku IN (SELECT sku FROM shop_watches)
    """)
    op.drop_table("shop_watches")
