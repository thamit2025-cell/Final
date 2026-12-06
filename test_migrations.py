"""Alembic upgrade / downgrade against a throwaway database."""

import os

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

SYNC_URL = os.environ.get(
    "TEST_SYNC_DATABASE_URL",
    "postgresql+psycopg2://microflex_user:microflex_dev_password@localhost:5432/microflex_migrate_test",
)

EXPECTED_TABLES = {
    "users",
    "customer_profiles",
    "staff_profiles",
    "roles",
    "permissions",
    "role_permissions",
    "user_roles",
    "auth_sessions",
    "password_reset_tokens",
    "email_verifications",
    "audit_logs",
    "outbox_events",
    "notifications",
    "notification_templates",
    "settings",
    "idempotency_keys",
}


def _config() -> Config:
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", SYNC_URL.replace("+psycopg2", "+asyncpg"))
    return cfg


@pytest.mark.skipif(
    os.environ.get("RUN_MIGRATION_TESTS") != "1",
    reason="Set RUN_MIGRATION_TESTS=1 and create the microflex_migrate_test database first.",
)
def test_upgrade_then_downgrade() -> None:
    cfg = _config()
    command.upgrade(cfg, "head")

    engine = create_engine(SYNC_URL)
    with engine.connect() as conn:
        tables = set(inspect(conn).get_table_names())
        assert EXPECTED_TABLES.issubset(tables), EXPECTED_TABLES - tables

        exts = {r[0] for r in conn.execute(text("SELECT extname FROM pg_extension"))}
        for ext in ("citext", "pg_trgm", "vector", "pgcrypto"):
            assert ext in exts

    command.downgrade(cfg, "base")
    with engine.connect() as conn:
        remaining = set(inspect(conn).get_table_names()) - {"alembic_version"}
        assert not (EXPECTED_TABLES & remaining)
    engine.dispose()