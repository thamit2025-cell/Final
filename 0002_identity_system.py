"""Identity (10 tables) and System (6 tables) domains.

Revision ID: 0002_identity_system
Revises: 0001_extensions
Create Date: 2024-01-01 00:10:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_identity_system"
down_revision: str | None = "0001_extensions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

USER_TYPES = ("customer", "staff")
USER_STATUSES = ("active", "invited", "suspended", "locked", "deleted")
ACTOR_TYPES = ("customer", "staff", "system", "anonymous")
REVOKE_REASONS = (
    "logout",
    "rotated",
    "reuse_detected",
    "password_changed",
    "admin_revoked",
    "expired",
)
OUTBOX_STATUSES = ("pending", "processing", "published", "failed", "dead")
CHANNELS = ("email", "sms", "in_app")
NOTIFICATION_STATUSES = ("queued", "sent", "failed", "read")
IDEMPOTENCY_STATUSES = ("in_progress", "completed")

# Tables that carry updated_at and therefore need the set_updated_at trigger.
TRIGGERED_TABLES = (
    "users",
    "customer_profiles",
    "staff_profiles",
    "roles",
    "permissions",
    "auth_sessions",
    "outbox_events",
    "notification_templates",
    "notifications",
    "settings",
    "idempotency_keys",
)

UUID = postgresql.UUID(as_uuid=True)
NOW = sa.text("now()")


def _in(col: str, allowed: tuple[str, ...]) -> str:
    return f"{col} IN (" + ", ".join(f"'{v}'" for v in allowed) + ")"


def _ts(name: str, *, nullable: bool, default: bool = False) -> sa.Column:
    kwargs: dict[str, object] = {"nullable": nullable}
    if default:
        kwargs["server_default"] = NOW
    return sa.Column(name, sa.DateTime(timezone=True), **kwargs)  # type: ignore[arg-type]


def _fk(cols: list[str], target: str, name: str, ondelete: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(cols, [target], name=name, ondelete=ondelete)


def upgrade() -> None:
    # ------------------------------------------------------------- users --
    op.create_table(
        "users",
        sa.Column("id", UUID, nullable=False),
        sa.Column("email", postgresql.CITEXT(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("user_type", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="active"),
        sa.Column("first_name", sa.Text(), nullable=False),
        sa.Column("last_name", sa.Text(), nullable=False),
        sa.Column("phone", sa.Text(), nullable=True),
        _ts("email_verified_at", nullable=True),
        sa.Column("mfa_secret_enc", sa.LargeBinary(), nullable=True),
        sa.Column("mfa_enabled", sa.Boolean(), nullable=False, server_default="false"),
        _ts("last_login_at", nullable=True),
        _ts("created_at", nullable=False, default=True),
        _ts("updated_at", nullable=False, default=True),
        _ts("deleted_at", nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.CheckConstraint(_in("user_type", USER_TYPES), name="ck_users_user_type_valid"),
        sa.CheckConstraint(_in("status", USER_STATUSES), name="ck_users_status_valid"),
    )
    op.create_index("ix_users_user_type_status", "users", ["user_type", "status"])

    # ---------------------------------------------------------- profiles --
    op.create_table(
        "customer_profiles",
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("marketing_opt_in", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("preferred_locale", sa.Text(), nullable=False, server_default="en-US"),
        sa.Column("notes", sa.Text(), nullable=True),
        _ts("created_at", nullable=False, default=True),
        _ts("updated_at", nullable=False, default=True),
        sa.PrimaryKeyConstraint("user_id", name="pk_customer_profiles"),
        _fk(["user_id"], "users.id", "fk_customer_profiles_user_id_users", "CASCADE"),
    )

    op.create_table(
        "staff_profiles",
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("employee_code", sa.Text(), nullable=False),
        sa.Column("job_title", sa.Text(), nullable=True),
        sa.Column("department", sa.Text(), nullable=True),
        sa.Column("is_mfa_required", sa.Boolean(), nullable=False, server_default="true"),
        _ts("created_at", nullable=False, default=True),
        _ts("updated_at", nullable=False, default=True),
        sa.PrimaryKeyConstraint("user_id", name="pk_staff_profiles"),
        sa.UniqueConstraint("employee_code", name="uq_staff_profiles_employee_code"),
        _fk(["user_id"], "users.id", "fk_staff_profiles_user_id_users", "CASCADE"),
    )

    # -------------------------------------------------------------- rbac --
    op.create_table(
        "roles",
        sa.Column("id", UUID, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_system", sa.Boolean(), nullable=False, server_default="false"),
        _ts("created_at", nullable=False, default=True),
        _ts("updated_at", nullable=False, default=True),
        sa.PrimaryKeyConstraint("id", name="pk_roles"),
        sa.UniqueConstraint("code", name="uq_roles_code"),
    )

    op.create_table(
        "permissions",
        sa.Column("id", UUID, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("domain", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        _ts("created_at", nullable=False, default=True),
        _ts("updated_at", nullable=False, default=True),
        sa.PrimaryKeyConstraint("id", name="pk_permissions"),
        sa.UniqueConstraint("code", name="uq_permissions_code"),
    )
    op.create_index("ix_permissions_domain", "permissions", ["domain"])

    op.create_table(
        "role_permissions",
        sa.Column("role_id", UUID, nullable=False),
        sa.Column("permission_id", UUID, nullable=False),
        _ts("created_at", nullable=False, default=True),
        sa.PrimaryKeyConstraint("role_id", "permission_id", name="pk_role_permissions"),
        _fk(["role_id"], "roles.id", "fk_role_permissions_role_id_roles", "CASCADE"),
        _fk(
            ["permission_id"],
            "permissions.id",
            "fk_role_permissions_permission_id_permissions",
            "CASCADE",
        ),
    )

    op.create_table(
        "user_roles",
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("role_id", UUID, nullable=False),
        sa.Column("granted_by_user_id", UUID, nullable=True),
        _ts("granted_at", nullable=False, default=True),
        sa.PrimaryKeyConstraint("user_id", "role_id", name="pk_user_roles"),
        _fk(["user_id"], "users.id", "fk_user_roles_user_id_users", "CASCADE"),
        _fk(["role_id"], "roles.id", "fk_user_roles_role_id_roles", "CASCADE"),
        _fk(
            ["granted_by_user_id"],
            "users.id",
            "fk_user_roles_granted_by_user_id_users",
            "SET NULL",
        ),
    )
    op.create_index("ix_user_roles_role_id", "user_roles", ["role_id"])

    # ---------------------------------------------------------- sessions --
    op.create_table(
        "auth_sessions",
        sa.Column("id", UUID, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("family_id", UUID, nullable=False),
        sa.Column("refresh_token_hash", sa.Text(), nullable=False),
        _ts("issued_at", nullable=False, default=True),
        _ts("expires_at", nullable=False),
        _ts("revoked_at", nullable=True),
        sa.Column("revoked_reason", sa.Text(), nullable=True),
        sa.Column("replaced_by_session_id", UUID, nullable=True),
        sa.Column("ip_address", sa.Text(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        _ts("created_at", nullable=False, default=True),
        _ts("updated_at", nullable=False, default=True),
        sa.PrimaryKeyConstraint("id", name="pk_auth_sessions"),
        sa.UniqueConstraint("refresh_token_hash", name="uq_auth_sessions_refresh_token_hash"),
        sa.CheckConstraint(
            "revoked_reason IS NULL OR " + _in("revoked_reason", REVOKE_REASONS),
            name="ck_auth_sessions_revoked_reason_valid",
        ),
        _fk(["user_id"], "users.id", "fk_auth_sessions_user_id_users", "CASCADE"),
        _fk(
            ["replaced_by_session_id"],
            "auth_sessions.id",
            "fk_auth_sessions_replaced_by_session_id_auth_sessions",
            "SET NULL",
        ),
    )
    op.create_index("ix_auth_sessions_user_id", "auth_sessions", ["user_id"])
    op.create_index("ix_auth_sessions_family_id", "auth_sessions", ["family_id"])
    op.create_index("ix_auth_sessions_expires_at", "auth_sessions", ["expires_at"])

    op.create_table(
        "password_reset_tokens",
        sa.Column("id", UUID, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        _ts("expires_at", nullable=False),
        _ts("used_at", nullable=True),
        sa.Column("requested_ip", sa.Text(), nullable=True),
        _ts("created_at", nullable=False, default=True),
        sa.PrimaryKeyConstraint("id", name="pk_password_reset_tokens"),
        sa.UniqueConstraint("token_hash", name="uq_password_reset_tokens_token_hash"),
        _fk(["user_id"], "users.id", "fk_password_reset_tokens_user_id_users", "CASCADE"),
    )
    op.create_index("ix_password_reset_tokens_user_id", "password_reset_tokens", ["user_id"])

    op.create_table(
        "email_verifications",
        sa.Column("id", UUID, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("email", postgresql.CITEXT(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        _ts("expires_at", nullable=False),
        _ts("verified_at", nullable=True),
        _ts("created_at", nullable=False, default=True),
        sa.PrimaryKeyConstraint("id", name="pk_email_verifications"),
        sa.UniqueConstraint("token_hash", name="uq_email_verifications_token_hash"),
        _fk(["user_id"], "users.id", "fk_email_verifications_user_id_users", "CASCADE"),
    )
    op.create_index("ix_email_verifications_user_id", "email_verifications", ["user_id"])

    # ------------------------------------------------------------ system --
    op.create_table(
        "audit_logs",
        sa.Column("id", UUID, nullable=False),
        sa.Column("actor_user_id", UUID, nullable=True),
        sa.Column("actor_type", sa.Text(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("entity_type", sa.Text(), nullable=True),
        sa.Column("entity_id", UUID, nullable=True),
        sa.Column("before_state", postgresql.JSONB(), nullable=True),
        sa.Column("after_state", postgresql.JSONB(), nullable=True),
        sa.Column("context", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("ip_address", sa.Text(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("request_id", sa.Text(), nullable=True),
        _ts("created_at", nullable=False, default=True),
        sa.PrimaryKeyConstraint("id", name="pk_audit_logs"),
        sa.CheckConstraint(_in("actor_type", ACTOR_TYPES), name="ck_audit_logs_actor_type_valid"),
        _fk(["actor_user_id"], "users.id", "fk_audit_logs_actor_user_id_users", "SET NULL"),
    )
    op.create_index("ix_audit_logs_action_created_at", "audit_logs", ["action", "created_at"])
    op.create_index("ix_audit_logs_actor_user_id", "audit_logs", ["actor_user_id"])
    op.create_index("ix_audit_logs_entity", "audit_logs", ["entity_type", "entity_id"])

    op.create_table(
        "outbox_events",
        sa.Column("id", UUID, nullable=False),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("aggregate_type", sa.Text(), nullable=True),
        sa.Column("aggregate_id", UUID, nullable=True),
        sa.Column("payload", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        _ts("available_at", nullable=False, default=True),
        _ts("processed_at", nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        _ts("created_at", nullable=False, default=True),
        _ts("updated_at", nullable=False, default=True),
        sa.PrimaryKeyConstraint("id", name="pk_outbox_events"),
        sa.CheckConstraint(_in("status", OUTBOX_STATUSES), name="ck_outbox_events_status_valid"),
        sa.CheckConstraint("attempts >= 0", name="ck_outbox_events_attempts_non_negative"),
    )
    op.create_index(
        "ix_outbox_events_status_available_at", "outbox_events", ["status", "available_at"]
    )
    op.create_index(
        "ix_outbox_events_aggregate", "outbox_events", ["aggregate_type", "aggregate_id"]
    )

    op.create_table(
        "notification_templates",
        sa.Column("id", UUID, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("channel", sa.Text(), nullable=False),
        sa.Column("subject_template", sa.Text(), nullable=True),
        sa.Column("body_template", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        _ts("created_at", nullable=False, default=True),
        _ts("updated_at", nullable=False, default=True),
        sa.PrimaryKeyConstraint("id", name="pk_notification_templates"),
        sa.UniqueConstraint("code", "channel", name="uq_notification_templates_code_channel"),
        sa.CheckConstraint(
            _in("channel", CHANNELS), name="ck_notification_templates_channel_valid"
        ),
    )

    op.create_table(
        "notifications",
        sa.Column("id", UUID, nullable=False),
        sa.Column("user_id", UUID, nullable=True),
        sa.Column("channel", sa.Text(), nullable=False),
        sa.Column("template_code", sa.Text(), nullable=True),
        sa.Column("recipient", sa.Text(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=True),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.Text(), nullable=False, server_default="queued"),
        sa.Column("payload", postgresql.JSONB(), nullable=False, server_default="{}"),
        _ts("sent_at", nullable=True),
        _ts("read_at", nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        _ts("created_at", nullable=False, default=True),
        _ts("updated_at", nullable=False, default=True),
        sa.PrimaryKeyConstraint("id", name="pk_notifications"),
        sa.CheckConstraint(_in("channel", CHANNELS), name="ck_notifications_channel_valid"),
        sa.CheckConstraint(
            _in("status", NOTIFICATION_STATUSES), name="ck_notifications_status_valid"
        ),
        _fk(["user_id"], "users.id", "fk_notifications_user_id_users", "CASCADE"),
    )
    op.create_index(
        "ix_notifications_user_id_created_at", "notifications", ["user_id", "created_at"]
    )
    op.create_index("ix_notifications_status", "notifications", ["status"])

    op.create_table(
        "settings",
        sa.Column("id", UUID, nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("value", postgresql.JSONB(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_public", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("updated_by_user_id", UUID, nullable=True),
        _ts("created_at", nullable=False, default=True),
        _ts("updated_at", nullable=False, default=True),
        sa.PrimaryKeyConstraint("id", name="pk_settings"),
        sa.UniqueConstraint("key", name="uq_settings_key"),
        _fk(
            ["updated_by_user_id"],
            "users.id",
            "fk_settings_updated_by_user_id_users",
            "SET NULL",
        ),
    )

    op.create_table(
        "idempotency_keys",
        sa.Column("id", UUID, nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("endpoint", sa.Text(), nullable=False),
        sa.Column("user_id", UUID, nullable=True),
        sa.Column("request_hash", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="in_progress"),
        sa.Column("response_status", sa.Integer(), nullable=True),
        sa.Column("response_body", postgresql.JSONB(), nullable=True),
        _ts("expires_at", nullable=False),
        _ts("created_at", nullable=False, default=True),
        _ts("updated_at", nullable=False, default=True),
        sa.PrimaryKeyConstraint("id", name="pk_idempotency_keys"),
        sa.UniqueConstraint("key", "endpoint", name="uq_idempotency_keys_key_endpoint"),
        sa.CheckConstraint(
            _in("status", IDEMPOTENCY_STATUSES), name="ck_idempotency_keys_status_valid"
        ),
        _fk(["user_id"], "users.id", "fk_idempotency_keys_user_id_users", "SET NULL"),
    )
    op.create_index("ix_idempotency_keys_expires_at", "idempotency_keys", ["expires_at"])

    # Keep updated_at correct even for raw SQL writes that bypass the ORM.
    for table in TRIGGERED_TABLES:
        op.execute(
            f"CREATE TRIGGER trg_{table}_set_updated_at "
            f"BEFORE UPDATE ON {table} "
            f"FOR EACH ROW EXECUTE FUNCTION set_updated_at()"
        )


def downgrade() -> None:
    for table in TRIGGERED_TABLES:
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_set_updated_at ON {table}")

    # Reverse FK dependency order.
    for table in (
        "idempotency_keys",
        "settings",
        "notifications",
        "notification_templates",
        "outbox_events",
        "audit_logs",
        "email_verifications",
        "password_reset_tokens",
        "auth_sessions",
        "user_roles",
        "role_permissions",
        "permissions",
        "roles",
        "staff_profiles",
        "customer_profiles",
        "users",
    ):
        op.drop_table(table)