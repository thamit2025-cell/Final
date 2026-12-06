"""Enable required PostgreSQL extensions and the updated_at trigger function.

Revision ID: 0001_extensions
Revises:
Create Date: 2024-01-01 00:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001_extensions"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EXTENSIONS = ("citext", "pg_trgm", "vector", "pgcrypto")

TRIGGER_FN = """
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS trigger AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
"""


def upgrade() -> None:
    for ext in EXTENSIONS:
        op.execute(f'CREATE EXTENSION IF NOT EXISTS "{ext}"')
    op.execute(TRIGGER_FN)


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS set_updated_at()")
    # Extensions are deliberately NOT dropped: other schemas may depend on
    # them and dropping `vector` would destroy embedding columns.