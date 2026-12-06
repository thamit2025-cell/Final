"""Core commerce tables: addresses, warehouses, inventory, orders and payments.

Revision ID: 0004_commerce_core
Revises: 0003_catalog
Create Date: 2026-12-06 00:01:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0004_commerce_core"
down_revision: str | None = "0003_catalog"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _ts_cols() -> tuple[sa.Column[sa.DateTime], sa.Column[sa.DateTime]]:
    return (
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )


def _attach_trigger(table: str) -> None:
    op.execute(
        f"""
        CREATE TRIGGER trg_{table}_updated_at
        BEFORE UPDATE ON {table}
        FOR EACH ROW EXECUTE FUNCTION set_updated_at();
        """
    )


def upgrade() -> None:
    op.create_table(
        "addresses",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("label", sa.Text(), nullable=True),
        sa.Column("recipient_name", sa.Text(), nullable=False),
        sa.Column("phone", sa.Text(), nullable=True),
        sa.Column("line1", sa.Text(), nullable=False),
        sa.Column("line2", sa.Text(), nullable=True),
        sa.Column("city", sa.Text(), nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("postal_code", sa.Text(), nullable=False),
        sa.Column("country_code", sa.Text(), nullable=False, server_default="US"),
        sa.Column("is_default_shipping", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_default_billing", sa.Boolean(), nullable=False, server_default="false"),
        *_ts_cols(),
    )
    op.create_index("ix_addresses_user_id", "addresses", ["user_id"])
    _attach_trigger("addresses")

    op.create_table(
        "warehouses",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("city", sa.Text(), nullable=True),
        sa.Column("state", sa.Text(), nullable=True),
        sa.Column("country_code", sa.Text(), nullable=False, server_default="US"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        *_ts_cols(),
        sa.UniqueConstraint("code", name="uq_warehouses_code"),
    )
    _attach_trigger("warehouses")

    op.create_table(
        "inventory_levels",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "warehouse_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("warehouses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "variant_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("product_variants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("on_hand", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reserved", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("low_stock_threshold", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        *_ts_cols(),
        sa.UniqueConstraint("warehouse_id", "variant_id", name="uq_inventory_warehouse_variant"),
        sa.CheckConstraint("on_hand >= 0", name="inventory_on_hand_non_negative"),
        sa.CheckConstraint("reserved >= 0", name="inventory_reserved_non_negative"),
        sa.CheckConstraint("reserved <= on_hand", name="inventory_reserved_lte_on_hand"),
    )
    op.create_index("ix_inventory_levels_variant_id", "inventory_levels", ["variant_id"])
    _attach_trigger("inventory_levels")

    op.create_table(
        "inventory_movements",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "warehouse_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("warehouses.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "variant_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("product_variants.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("movement_type", sa.Text(), nullable=False),
        sa.Column("quantity_delta", sa.Integer(), nullable=False),
        sa.Column("reference_type", sa.Text(), nullable=True),
        sa.Column("reference_id", pg.UUID(as_uuid=True), nullable=True),
        sa.Column("idempotency_ref", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "actor_user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "movement_type IN ('receipt','sale','reservation','release','return_restock','adjustment','damage')",
            name="inv_mov_type",
        ),
        sa.UniqueConstraint("idempotency_ref", name="uq_inventory_movements_idempotency_ref"),
    )
    op.create_index(
        "ix_inventory_movements_variant_created",
        "inventory_movements",
        ["variant_id", "created_at"],
    )
    op.create_index("ix_inventory_movements_warehouse_id", "inventory_movements", ["warehouse_id"])

    op.create_table(
        "orders",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("order_number", sa.Text(), nullable=False),
        sa.Column(
            "customer_user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("customer_email", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("payment_status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("fulfillment_status", sa.Text(), nullable=False, server_default="unfulfilled"),
        sa.Column("currency", sa.Text(), nullable=False, server_default="USD"),
        sa.Column("subtotal_cents", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("shipping_cents", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("tax_cents", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("total_cents", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("shipping_method_id", pg.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "shipping_address_snapshot",
            pg.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="{}",
        ),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        *_ts_cols(),
        sa.UniqueConstraint("order_number", name="uq_orders_order_number"),
        sa.CheckConstraint(
            "status IN ('pending','confirmed','processing','partially_fulfilled','fulfilled','cancelled','refunded')",
            name="orders_status_valid",
        ),
        sa.CheckConstraint(
            "payment_status IN ('pending','authorized','paid','partially_refunded','refunded','failed','voided')",
            name="orders_payment_status",
        ),
        sa.CheckConstraint(
            "fulfillment_status IN ('unfulfilled','partially_fulfilled','fulfilled','returned')",
            name="orders_fulfillment_status",
        ),
        sa.CheckConstraint("subtotal_cents >= 0", name="orders_subtotal_non_negative"),
        sa.CheckConstraint("shipping_cents >= 0", name="orders_shipping_non_negative"),
        sa.CheckConstraint("tax_cents >= 0", name="orders_tax_non_negative"),
        sa.CheckConstraint("total_cents >= 0", name="orders_total_non_negative"),
    )
    op.create_index("ix_orders_customer_created", "orders", ["customer_user_id", "created_at"])
    op.create_index("ix_orders_status_created", "orders", ["status", "created_at"])
    _attach_trigger("orders")

    op.create_table(
        "order_items",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "order_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "variant_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("product_variants.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("sku_snapshot", sa.Text(), nullable=False),
        sa.Column("product_name_snapshot", sa.Text(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("fulfilled_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("returned_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("unit_price_cents", sa.BigInteger(), nullable=False),
        sa.Column("line_total_cents", sa.BigInteger(), nullable=False),
        *_ts_cols(),
        sa.CheckConstraint("quantity > 0", name="order_items_qty_positive"),
        sa.CheckConstraint("fulfilled_quantity >= 0", name="order_items_fulfilled_non_neg"),
        sa.CheckConstraint("fulfilled_quantity <= quantity", name="order_items_fulfilled_lte_qty"),
        sa.CheckConstraint("returned_quantity >= 0", name="order_items_returned_non_neg"),
        sa.CheckConstraint("returned_quantity <= quantity", name="order_items_returned_lte_qty"),
        sa.CheckConstraint("unit_price_cents >= 0", name="order_items_unit_price_non_neg"),
        sa.CheckConstraint("line_total_cents >= 0", name="order_items_line_total_non_neg"),
    )
    op.create_index("ix_order_items_order_id", "order_items", ["order_id"])
    op.create_index("ix_order_items_variant_id", "order_items", ["variant_id"])
    _attach_trigger("order_items")

    op.create_table(
        "order_status_history",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "order_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("previous_status", sa.Text(), nullable=True),
        sa.Column("new_status", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "actor_user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_order_status_history_order_id", "order_status_history", ["order_id"])

    op.create_table(
        "payment_records",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "order_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("provider", sa.Text(), nullable=False, server_default="simulated"),
        sa.Column("reference", sa.Text(), nullable=False),
        sa.Column("amount_cents", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.Text(), nullable=False, server_default="USD"),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=True),
        *_ts_cols(),
        sa.CheckConstraint(
            "status IN ('pending','authorized','paid','partially_refunded','refunded','failed','voided')",
            name="payment_records_status",
        ),
        sa.CheckConstraint("amount_cents >= 0", name="payment_records_amount_non_neg"),
    )
    op.create_index("ix_payment_records_order_id", "payment_records", ["order_id"])
    _attach_trigger("payment_records")


def downgrade() -> None:
    for tbl in (
        "payment_records",
        "order_status_history",
        "order_items",
        "orders",
        "inventory_movements",
        "inventory_levels",
        "warehouses",
        "addresses",
    ):
        op.drop_table(tbl)
