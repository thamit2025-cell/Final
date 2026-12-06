"""Prompt 11 — MicroFlex Membership-First Subscriptions, KYC, BNPL, Double-Entry Ledger & Risk.

Revision ID: 0008_bnpl_fintech_ecosystem
Revises: 0007_microflex_extensions
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008_bnpl_fintech_ecosystem"
down_revision: str | None = "0007_microflex_extensions"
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
        "subscription_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tier_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("membership_tiers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("code", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("billing_cycle", sa.String(16), nullable=False),
        sa.Column("price_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(8), nullable=False, server_default="BDT"),
        sa.Column("terms_version", sa.String(32), nullable=False),
        sa.Column("cancellation_policy", sa.Text(), nullable=False),
        sa.Column("refund_policy", sa.Text(), nullable=False),
        sa.Column("bnpl_disclaimer", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("billing_cycle IN ('monthly','annual')", name="ck_sub_plans_cycle"),
        sa.CheckConstraint("price_minor >= 0", name="ck_sub_plans_price_nonneg"),
        sa.CheckConstraint("currency IN ('USD','BDT')", name="ck_sub_plans_currency"),
    )
    _attach_updated_at_trigger("subscription_plans")

    op.create_table(
        "customer_subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("subscription_plans.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending_consent"),
        sa.Column("consent_accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consent_terms_version", sa.String(32), nullable=True),
        sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("auto_renew", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('pending_consent','active','past_due','cancelled','expired')", name="ck_customer_subs_status"),
    )
    op.create_index("ix_customer_subs_user_status", "customer_subscriptions", ["user_id", "status"])
    _attach_updated_at_trigger("customer_subscriptions")

    op.create_table(
        "subscription_invoices",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("subscription_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("customer_subscriptions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("invoice_number", sa.String(64), nullable=False, unique=True),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(8), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("payment_reference", sa.String(120), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('pending','paid','failed','refunded')", name="ck_sub_inv_status"),
        sa.CheckConstraint("amount_minor >= 0", name="ck_sub_inv_amount_nonneg"),
    )

    op.create_table(
        "customer_kyc_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="not_started"),
        sa.Column("full_name", sa.String(160), nullable=True),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("mobile_e164", sa.String(24), nullable=True),
        sa.Column("mobile_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("nid_ciphertext_b64", sa.Text(), nullable=True),
        sa.Column("nid_last4", sa.String(4), nullable=True),
        sa.Column("nid_hash", sa.String(64), nullable=True),
        sa.Column("nid_verification_status", sa.String(24), nullable=False, server_default="unverified"),
        sa.Column("address_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("occupation", sa.String(120), nullable=True),
        sa.Column("income_band", sa.String(64), nullable=True),
        sa.Column("consent_recorded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consent_version", sa.String(32), nullable=True),
        sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.String(500), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('not_started','pending','under_review','verified','rejected','expired','requires_more_info')",
            name="ck_kyc_status",
        ),
    )
    op.create_index("ix_kyc_nid_hash", "customer_kyc_records", ["nid_hash"])
    _attach_updated_at_trigger("customer_kyc_records")

    op.create_table(
        "credit_policy_configs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tier_code", sa.String(64), nullable=False, unique=True),
        sa.Column("currency", sa.String(8), nullable=False, server_default="BDT"),
        sa.Column("min_limit_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("initial_limit_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("max_limit_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("max_order_bnpl_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("min_cash_downpayment_bps", sa.Integer(), nullable=False, server_default="5000"),
        sa.Column("max_active_agreements", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("grace_period_days", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("eligible_category_slugs", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("min_limit_minor >= 0", name="ck_credit_pol_min_nonneg"),
        sa.CheckConstraint("initial_limit_minor >= min_limit_minor", name="ck_credit_pol_init_ge_min"),
        sa.CheckConstraint("max_limit_minor >= initial_limit_minor", name="ck_credit_pol_max_ge_init"),
        sa.CheckConstraint("min_cash_downpayment_bps BETWEEN 0 AND 10000", name="ck_credit_pol_down_bps"),
    )
    _attach_updated_at_trigger("credit_policy_configs")

    op.create_table(
        "credit_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("eligibility_status", sa.String(20), nullable=False, server_default="not_assessed"),
        sa.Column("risk_category", sa.String(20), nullable=False, server_default="medium"),
        sa.Column("currency", sa.String(8), nullable=False, server_default="BDT"),
        sa.Column("approved_limit_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("reserved_credit_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("used_credit_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("overdue_amount_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("decision_reason_code", sa.String(80), nullable=True),
        sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("last_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "eligibility_status IN ('not_assessed','eligible','ineligible','under_review','suspended','closed')",
            name="ck_credit_prof_status",
        ),
        sa.CheckConstraint("risk_category IN ('low','medium','high','restricted')", name="ck_credit_prof_risk"),
        sa.CheckConstraint("approved_limit_minor >= 0", name="ck_credit_prof_limit_nonneg"),
        sa.CheckConstraint("reserved_credit_minor >= 0", name="ck_credit_prof_reserved_nonneg"),
        sa.CheckConstraint("used_credit_minor >= 0", name="ck_credit_prof_used_nonneg"),
        sa.CheckConstraint("overdue_amount_minor >= 0", name="ck_credit_prof_overdue_nonneg"),
    )
    _attach_updated_at_trigger("credit_profiles")

    op.create_table(
        "credit_limit_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("credit_profile_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("credit_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("previous_limit_minor", sa.BigInteger(), nullable=False),
        sa.Column("new_limit_minor", sa.BigInteger(), nullable=False),
        sa.Column("action_type", sa.String(24), nullable=False),
        sa.Column("reason_code", sa.String(80), nullable=False),
        sa.Column("risk_assessment_json", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("approved_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("effective_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "action_type IN ('initial_approval','increase','maintain','reduce','suspend','close')",
            name="ck_credit_hist_action",
        ),
    )
    op.create_index("ix_credit_hist_user_created", "credit_limit_history", ["user_id", "created_at"])

    op.create_table(
        "bnpl_agreements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("agreement_number", sa.String(64), nullable=False, unique=True),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("orders.id", ondelete="RESTRICT"), nullable=False, unique=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="reserved"),
        sa.Column("order_total_minor", sa.BigInteger(), nullable=False),
        sa.Column("cash_contribution_minor", sa.BigInteger(), nullable=False),
        sa.Column("principal_minor", sa.BigInteger(), nullable=False),
        sa.Column("fee_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("total_payable_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(8), nullable=False, server_default="BDT"),
        sa.Column("schedule_frequency", sa.String(16), nullable=False),
        sa.Column("installment_count", sa.Integer(), nullable=False),
        sa.Column("terms_version_accepted", sa.String(32), nullable=False),
        sa.Column("terms_accepted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('reserved','active','completed','overdue','disputed','rescheduled','cancelled','defaulted')",
            name="ck_bnpl_agr_status",
        ),
        sa.CheckConstraint("schedule_frequency IN ('weekly','biweekly','monthly')", name="ck_bnpl_agr_freq"),
        sa.CheckConstraint("principal_minor > 0", name="ck_bnpl_agr_principal_pos"),
        sa.CheckConstraint("fee_minor >= 0", name="ck_bnpl_agr_fee_nonneg"),
        sa.CheckConstraint("cash_contribution_minor >= 0", name="ck_bnpl_agr_cash_nonneg"),
    )
    op.create_index("ix_bnpl_agr_user_status", "bnpl_agreements", ["user_id", "status"])
    _attach_updated_at_trigger("bnpl_agreements")

    op.create_table(
        "bnpl_installments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("agreement_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("bnpl_agreements.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("installment_number", sa.Integer(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("principal_minor", sa.BigInteger(), nullable=False),
        sa.Column("fee_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("total_due_minor", sa.BigInteger(), nullable=False),
        sa.Column("amount_paid_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(20), nullable=False, server_default="upcoming"),
        sa.Column("payment_reference", sa.String(120), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('upcoming','due','partially_paid','paid','overdue','rescheduled','waived')",
            name="ck_bnpl_inst_status",
        ),
        sa.CheckConstraint("total_due_minor > 0", name="ck_bnpl_inst_due_pos"),
        sa.CheckConstraint("amount_paid_minor >= 0", name="ck_bnpl_inst_paid_nonneg"),
        sa.UniqueConstraint("agreement_id", "installment_number", name="uq_bnpl_inst_agr_num"),
    )
    op.create_index("ix_bnpl_inst_due_status", "bnpl_installments", ["due_date", "status"])
    _attach_updated_at_trigger("bnpl_installments")

    op.create_table(
        "fin_ledger_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("journal_ref", sa.String(64), nullable=False, unique=True),
        sa.Column("idempotency_key", sa.String(160), nullable=False, unique=True),
        sa.Column("entry_type", sa.String(32), nullable=False),
        sa.Column("currency", sa.String(8), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("orders.id", ondelete="SET NULL"), nullable=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("agreement_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("bnpl_agreements.id", ondelete="SET NULL"), nullable=True),
        sa.Column("payment_reference", sa.String(120), nullable=True),
        sa.Column("reversal_of_entry_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("fin_ledger_entries.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reconciliation_status", sa.String(20), nullable=False, server_default="unreconciled"),
        sa.Column("description", sa.String(500), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "entry_type IN ('subscription_payment','retail_cash','bnpl_disbursement','installment_repayment','fee_accrual','refund','reversal')",
            name="ck_fin_ledger_type",
        ),
        sa.CheckConstraint(
            "reconciliation_status IN ('unreconciled','matched','exception','resolved')",
            name="ck_fin_ledger_recon",
        ),
    )
    op.create_index("ix_fin_ledger_user_created", "fin_ledger_entries", ["user_id", "created_at"])

    op.create_table(
        "fin_ledger_lines",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("entry_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("fin_ledger_entries.id", ondelete="CASCADE"), nullable=False),
        sa.Column("account_code", sa.String(64), nullable=False),
        sa.Column("direction", sa.String(8), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("direction IN ('debit','credit')", name="ck_fin_line_direction"),
        sa.CheckConstraint("amount_minor > 0", name="ck_fin_line_amount_pos"),
    )
    op.create_index("ix_fin_line_account", "fin_ledger_lines", ["account_code"])

    op.create_table(
        "risk_fraud_alerts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("orders.id", ondelete="SET NULL"), nullable=True),
        sa.Column("alert_type", sa.String(64), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False, server_default="medium"),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("details_json", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("resolution_note", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("severity IN ('low','medium','high')", name="ck_risk_alert_sev"),
        sa.CheckConstraint("status IN ('open','investigating','cleared','confirmed')", name="ck_risk_alert_status"),
    )
    _attach_updated_at_trigger("risk_fraud_alerts")

    op.create_table(
        "bnpl_disputes_hardship",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("agreement_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("bnpl_agreements.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("request_type", sa.String(24), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="submitted"),
        sa.Column("customer_reason", sa.Text(), nullable=False),
        sa.Column("staff_resolution_note", sa.Text(), nullable=True),
        sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("request_type IN ('payment_dispute','hardship_review','reschedule_request')", name="ck_bnpl_disp_type"),
        sa.CheckConstraint("status IN ('submitted','under_review','approved','rejected','resolved')", name="ck_bnpl_disp_status"),
    )
    _attach_updated_at_trigger("bnpl_disputes_hardship")


def downgrade() -> None:
    op.drop_table("bnpl_disputes_hardship")
    op.drop_table("risk_fraud_alerts")
    op.drop_table("fin_ledger_lines")
    op.drop_table("fin_ledger_entries")
    op.drop_table("bnpl_installments")
    op.drop_table("bnpl_agreements")
    op.drop_table("credit_limit_history")
    op.drop_table("credit_profiles")
    op.drop_table("credit_policy_configs")
    op.drop_table("customer_kyc_records")
    op.drop_table("subscription_invoices")
    op.drop_table("customer_subscriptions")
    op.drop_table("subscription_plans")
