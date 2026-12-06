"""Phase 05 Shipping, Returns/RMA, Simulated Refunds and Support Tickets.

Revision ID: 0005_shipping_returns_support
Revises: 0004_commerce_core
Create Date: 2026-12-06 00:02:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0005_shipping_returns_support"
down_revision: str | None = "0004_commerce_core"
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
    # --- Shipping domain (6 tables) ---
    op.create_table(
        "carriers",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("tracking_url_template", sa.Text(), nullable=True),
        sa.Column("contact_email", sa.Text(), nullable=True),
        sa.Column("contact_phone", sa.Text(), nullable=True),
        sa.Column("integration_mode", sa.Text(), nullable=False, server_default="manual"),
        sa.Column("config", pg.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        *_ts_cols(),
        sa.UniqueConstraint("code", name="uq_carriers_code"),
        sa.CheckConstraint("integration_mode IN ('manual','api')", name="carriers_integration_mode"),
    )
    _attach_trigger("carriers")

    op.create_table(
        "shipping_methods",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("price_cents", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("estimated_min_days", sa.Integer(), nullable=True),
        sa.Column("estimated_max_days", sa.Integer(), nullable=True),
        sa.Column(
            "carrier_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("carriers.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        *_ts_cols(),
        sa.UniqueConstraint("code", name="uq_shipping_methods_code"),
        sa.CheckConstraint("price_cents >= 0", name="shipping_methods_price_non_neg"),
        sa.CheckConstraint(
            "estimated_min_days IS NULL OR estimated_min_days >= 0",
            name="shipping_methods_min_days_non_neg",
        ),
        sa.CheckConstraint(
            "estimated_max_days IS NULL OR estimated_min_days IS NULL OR estimated_max_days >= estimated_min_days",
            name="shipping_methods_days_range_valid",
        ),
    )
    op.create_index(
        "ix_shipping_methods_active_position", "shipping_methods", ["is_active", "position"]
    )
    _attach_trigger("shipping_methods")

    op.create_table(
        "shipping_rates",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "shipping_method_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("shipping_methods.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("min_order_cents", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("max_order_cents", sa.BigInteger(), nullable=True),
        sa.Column("rate_cents", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        *_ts_cols(),
        sa.CheckConstraint("min_order_cents >= 0", name="shipping_rates_min_non_neg"),
        sa.CheckConstraint(
            "max_order_cents IS NULL OR max_order_cents >= min_order_cents",
            name="shipping_rates_range_valid",
        ),
        sa.CheckConstraint("rate_cents >= 0", name="shipping_rates_rate_non_neg"),
    )
    op.create_index("ix_shipping_rates_method_id", "shipping_rates", ["shipping_method_id"])
    _attach_trigger("shipping_rates")

    op.create_table(
        "shipments",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("shipment_number", sa.Text(), nullable=False),
        sa.Column(
            "order_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "carrier_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("carriers.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("tracking_number", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="label_created"),
        sa.Column("shipped_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_by_user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        *_ts_cols(),
        sa.UniqueConstraint("shipment_number", name="uq_shipments_number"),
        sa.CheckConstraint(
            "status IN ('label_created','ready_for_dispatch','dispatched','in_transit','out_for_delivery','delivered','delivery_failed','returned_to_sender')",
            name="shipments_status_valid",
        ),
    )
    op.create_index("ix_shipments_order_id", "shipments", ["order_id"])
    op.create_index("ix_shipments_tracking_number", "shipments", ["tracking_number"])
    op.create_index("ix_shipments_status", "shipments", ["status"])
    _attach_trigger("shipments")

    op.create_table(
        "shipment_items",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "shipment_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("shipments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "order_item_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("order_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("shipment_id", "order_item_id", name="uq_shipment_items_pair"),
        sa.CheckConstraint("quantity > 0", name="shipment_items_qty_positive"),
    )
    op.create_index("ix_shipment_items_order_item_id", "shipment_items", ["order_item_id"])

    op.create_table(
        "tracking_events",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "shipment_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("shipments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("previous_status", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("location", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("source", sa.Text(), nullable=False, server_default="manual"),
        sa.Column(
            "actor_user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "status IN ('label_created','ready_for_dispatch','dispatched','in_transit','out_for_delivery','delivered','delivery_failed','returned_to_sender')",
            name="tracking_events_status_valid",
        ),
    )
    op.create_index(
        "ix_tracking_events_shipment_occurred", "tracking_events", ["shipment_id", "occurred_at"]
    )

    # --- Returns & Refunds domain (5 tables) ---
    op.create_table(
        "return_reasons",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("requires_notes", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        *_ts_cols(),
        sa.UniqueConstraint("code", name="uq_return_reasons_code"),
    )
    _attach_trigger("return_reasons")

    op.create_table(
        "returns",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("rma_number", sa.Text(), nullable=False),
        sa.Column(
            "order_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "customer_user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.Text(), nullable=False, server_default="requested"),
        sa.Column("reason_code", sa.Text(), nullable=False),
        sa.Column("customer_notes", sa.Text(), nullable=True),
        sa.Column("instructions", sa.Text(), nullable=True),
        sa.Column("resolution", sa.Text(), nullable=True),
        sa.Column("inspection_notes", sa.Text(), nullable=True),
        sa.Column(
            "inspected_by_user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("inspected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        *_ts_cols(),
        sa.UniqueConstraint("rma_number", name="uq_returns_rma_number"),
        sa.CheckConstraint(
            "status IN ('requested','approved','rejected','in_transit','received','inspecting','resolved','closed')",
            name="returns_status_valid",
        ),
        sa.CheckConstraint(
            "resolution IS NULL OR resolution IN ('refund','store_credit','replacement','rejected')",
            name="returns_resolution_valid",
        ),
    )
    op.create_index("ix_returns_order_id", "returns", ["order_id"])
    op.create_index("ix_returns_customer_created", "returns", ["customer_user_id", "created_at"])
    op.create_index("ix_returns_status", "returns", ["status"])
    _attach_trigger("returns")

    op.create_table(
        "return_items",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "return_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("returns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "order_item_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("order_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("requested_quantity", sa.Integer(), nullable=False),
        sa.Column("received_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("accepted_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rejected_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("condition", sa.Text(), nullable=True),
        sa.Column("restock_approved", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("restocked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("inspection_notes", sa.Text(), nullable=True),
        *_ts_cols(),
        sa.UniqueConstraint("return_id", "order_item_id", name="uq_return_items_pair"),
        sa.CheckConstraint("requested_quantity > 0", name="return_items_req_qty_pos"),
        sa.CheckConstraint("received_quantity >= 0", name="return_items_recv_qty_non_neg"),
        sa.CheckConstraint("accepted_quantity >= 0", name="return_items_acc_qty_non_neg"),
        sa.CheckConstraint("rejected_quantity >= 0", name="return_items_rej_qty_non_neg"),
        sa.CheckConstraint(
            "accepted_quantity + rejected_quantity <= received_quantity",
            name="return_items_inspected_lte_received",
        ),
        sa.CheckConstraint(
            "condition IS NULL OR condition IN ('unopened','like_new','used','damaged','defective','missing_parts')",
            name="return_items_condition_valid",
        ),
    )
    op.create_index("ix_return_items_order_item_id", "return_items", ["order_item_id"])
    _attach_trigger("return_items")

    op.create_table(
        "return_status_history",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "return_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("returns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("previous_status", sa.Text(), nullable=True),
        sa.Column("new_status", sa.Text(), nullable=False),
        sa.Column(
            "actor_user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_return_status_history_return_id", "return_status_history", ["return_id"])

    op.create_table(
        "refund_records",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("refund_reference", sa.Text(), nullable=False),
        sa.Column(
            "order_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "return_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("returns.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("amount_cents", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.Text(), nullable=False, server_default="USD"),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column(
            "actor_user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        *_ts_cols(),
        sa.UniqueConstraint("refund_reference", name="uq_refund_records_reference"),
        sa.CheckConstraint(
            "status IN ('pending','approved','simulated_completed','failed','cancelled')",
            name="refund_records_status_valid",
        ),
        sa.CheckConstraint("amount_cents > 0", name="refund_records_amount_positive"),
    )
    op.create_index("ix_refund_records_order_id", "refund_records", ["order_id"])
    op.create_index("ix_refund_records_return_id", "refund_records", ["return_id"])
    _attach_trigger("refund_records")

    # --- Support domain (2 tables) ---
    op.create_table(
        "support_tickets",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("ticket_number", sa.Text(), nullable=False),
        sa.Column(
            "customer_user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "order_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "assigned_staff_user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False, server_default="other"),
        sa.Column("priority", sa.Text(), nullable=False, server_default="medium"),
        sa.Column("status", sa.Text(), nullable=False, server_default="open"),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        *_ts_cols(),
        sa.UniqueConstraint("ticket_number", name="uq_support_tickets_number"),
        sa.CheckConstraint(
            "status IN ('open','assigned','in_progress','waiting_for_customer','waiting_for_staff','resolved','closed')",
            name="support_tickets_status_valid",
        ),
        sa.CheckConstraint(
            "priority IN ('low','medium','high','urgent')",
            name="support_tickets_priority_valid",
        ),
        sa.CheckConstraint(
            "category IN ('order_issue','shipping','returns_refunds','product_question','account','technical','other')",
            name="support_tickets_category_valid",
        ),
    )
    op.create_index(
        "ix_support_tickets_customer_created", "support_tickets", ["customer_user_id", "created_at"]
    )
    op.create_index(
        "ix_support_tickets_assigned_status",
        "support_tickets",
        ["assigned_staff_user_id", "status"],
    )
    op.create_index(
        "ix_support_tickets_status_priority", "support_tickets", ["status", "priority"]
    )
    _attach_trigger("support_tickets")

    op.create_table(
        "ticket_messages",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "ticket_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("support_tickets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "sender_user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("sender_type", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("is_internal_note", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column(
            "attachment_meta", pg.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "sender_type IN ('customer','staff','system')",
            name="ticket_messages_sender_type",
        ),
    )
    op.create_index(
        "ix_ticket_messages_ticket_created", "ticket_messages", ["ticket_id", "created_at"]
    )


def downgrade() -> None:
    for tbl in (
        "ticket_messages",
        "support_tickets",
        "refund_records",
        "return_status_history",
        "return_items",
        "returns",
        "return_reasons",
        "tracking_events",
        "shipment_items",
        "shipments",
        "shipping_rates",
        "shipping_methods",
        "carriers",
    ):
        op.drop_table(tbl)
