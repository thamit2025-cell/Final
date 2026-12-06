"""Database connection, constraints and integrity."""

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.security import hash_password
from app.models.enums import UserType
from app.models.identity import AuthSession, User
from tests.factories import make_customer


async def test_connection_and_extensions(db) -> None:
    result = await db.execute(text("SELECT extname FROM pg_extension"))
    names = {r[0] for r in result.fetchall()}
    for ext in ("citext", "pg_trgm", "vector", "pgcrypto"):
        assert ext in names, f"Missing extension: {ext}"


async def test_uuid_primary_key_is_v7_and_sortable(db) -> None:
    a = await make_customer(db, email="a1@example.com")
    b = await make_customer(db, email="b1@example.com")
    assert a.id.version == 7
    assert str(a.id) < str(b.id), "UUIDv7 keys must sort by creation time"


async def test_email_is_case_insensitive_unique(db) -> None:
    await make_customer(db, email="Mixed.Case@Example.com")
    duplicate = User(
        email="mixed.case@example.com",
        password_hash=hash_password("CorrectHorse-Battery9"),
        user_type=UserType.CUSTOMER.value,
        first_name="Dup",
        last_name="User",
    )
    db.add(duplicate)
    with pytest.raises(IntegrityError):
        await db.flush()


async def test_user_type_check_constraint(db) -> None:
    bad = User(
        email="bad@example.com",
        password_hash=hash_password("CorrectHorse-Battery9"),
        user_type="vendor",  # not allowed
        first_name="Bad",
        last_name="Type",
    )
    db.add(bad)
    with pytest.raises(IntegrityError):
        await db.flush()


async def test_user_status_check_constraint(db) -> None:
    bad = User(
        email="badstatus@example.com",
        password_hash=hash_password("CorrectHorse-Battery9"),
        user_type=UserType.CUSTOMER.value,
        status="banished",
        first_name="Bad",
        last_name="Status",
    )
    db.add(bad)
    with pytest.raises(IntegrityError):
        await db.flush()


async def test_foreign_key_integrity(db) -> None:
    orphan = AuthSession(
        user_id=uuid.uuid4(),  # no such user
        family_id=uuid.uuid4(),
        refresh_token_hash="deadbeef",
        expires_at=text("now()"),
    )
    db.add(orphan)
    with pytest.raises(Exception):
        await db.flush()


async def test_timestamps_are_timezone_aware(db) -> None:
    user = await make_customer(db, email="tz@example.com")
    await db.refresh(user)
    assert user.created_at.tzinfo is not None
    assert user.updated_at.tzinfo is not None