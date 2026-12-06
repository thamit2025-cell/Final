"""Phase 08 MicroFlex Custom Business Extensions (Layer B).

Adds:
- membership_tiers, customer_memberships, membership_history
- loyalty_accounts, loyalty_point_ledger
- Additive orders.sales_channel and addresses.bd_metadata_json columns

Revision ID: 0007_microflex_extensions
Revises: 0006_ai_chattermate
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_microflex_extensions"
down_revision: str | None = "0006_ai_chattermate"
branch_labels: str | None = None
depends_on: str | None = None


def _attach_updated_at_trigger(table: str) -> None:
    op.execute(
        f"""
        CREATE TRIGGER trg_{table}_updated_at
        BEFORE UPDATE ON {table}
        FOR EACH ROW EXECUTE FUNCTION set_updated_at();
        """
    )


def upgrade() -> None:
    op.create_table(
        "membership_tiers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("rank_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("min_eligible_spend_cents", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("min_eligible_orders", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("min_membership_days", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("points_multiplier_bps", sa.Integer(), nullable=False, server_default="10000"),
        sa.Column("benefits_json", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("is_paid_tier", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("annual_fee_cents", sa.BigInteger(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("rank_order >= 0", name="ck_membership_tiers_rank_nonneg"),
        sa.CheckConstraint("min_eligible_spend_cents >= 0", name="ck_membership_tiers_spend_nonneg"),
        sa.CheckConstraint("min_eligible_orders >= 0", name="ck_membership_tiers_orders_nonneg"),
        sa.CheckConstraint("points_multiplier_bps >= 10000", name="ck_membership_tiers_mult_min"),
    )
    _attach_updated_at_trigger("membership_tiers")

    op.create_table(
        "customer_memberships",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "tier_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("membership_tiers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("renewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('active','expired','suspended','cancelled')",
            name="ck_customer_memberships_status",
        ),
    )
    op.create_index("ix_customer_memberships_tier_status", "customer_memberships", ["tier_id", "status"])
    _attach_updated_at_trigger("customer_memberships")

    op.create_table(
        "membership_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "membership_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("customer_memberships.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "previous_tier_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("membership_tiers.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "new_tier_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("membership_tiers.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("previous_status", sa.String(20), nullable=True),
        sa.Column("new_status", sa.String(20), nullable=False),
        sa.Column("change_type", sa.String(24), nullable=False),
        sa.Column("reason", sa.String(500), nullable=True),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "change_type IN ('enrolled','upgraded','downgraded','renewed','expired','admin_override')",
            name="ck_membership_history_change_type",
        ),
    )
    op.create_index("ix_membership_history_user_created", "membership_history", ["user_id", "created_at"])

    op.create_table(
        "loyalty_accounts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("cached_balance", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("lifetime_earned", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("lifetime_redeemed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("cached_balance >= 0", name="ck_loyalty_accounts_balance_nonneg"),
        sa.CheckConstraint("lifetime_earned >= 0", name="ck_loyalty_accounts_earned_nonneg"),
        sa.CheckConstraint("lifetime_redeemed >= 0", name="ck_loyalty_accounts_redeemed_nonneg"),
    )
    _attach_updated_at_trigger("loyalty_accounts")

    op.create_table(
        "loyalty_point_ledger",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "account_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("loyalty_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("transaction_type", sa.String(20), nullable=False),
        sa.Column("points_delta", sa.Integer(), nullable=False),
        sa.Column("balance_after", sa.Integer(), nullable=False),
        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("idempotency_key", sa.String(160), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "transaction_type IN ('earn','redeem','reversal','adjustment','expiry')",
            name="ck_loyalty_ledger_tx_type",
        ),
        sa.CheckConstraint("points_delta <> 0", name="ck_loyalty_ledger_nonzero"),
        sa.CheckConstraint("balance_after >= 0", name="ck_loyalty_ledger_balance_nonneg"),
        sa.UniqueConstraint("idempotency_key", name="uq_loyalty_ledger_idempotency_key"),
    )
    op.create_index("ix_loyalty_ledger_user_created", "loyalty_point_ledger", ["user_id", "created_at"])
    op.create_index("ix_loyalty_ledger_order", "loyalty_point_ledger", ["order_id"])

    # Additive, non-breaking extensions to Layer A tables
    op.add_column(
        "orders",
        sa.Column("sales_channel", sa.String(24), nullable=False, server_default="online_storefront"),
    )
    op.create_check_constraint(
        "ck_orders_sales_channel",
        "orders",
        "sales_channel IN ('online_storefront','physical_store','admin_order')",
    )
    op.create_index("ix_orders_sales_channel", "orders", ["sales_channel", "created_at"])

    op.add_column("addresses", sa.Column("bd_metadata_json", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("addresses", "bd_metadata_json")
    op.drop_index("ix_orders_sales_channel", table_name="orders")
    op.drop_constraint("ck_orders_sales_channel", "orders", type_="check")
    op.drop_column("orders", "sales_channel")
    op.drop_table("loyalty_point_ledger")
    op.drop_table("loyalty_accounts")
    op.drop_table("membership_history")
    op.drop_table("customer_memberships")
    op.drop_table("membership_tiers")
