"""Authentication endpoint behaviour."""

import pyotp
import pytest

from app.core.config import settings
from app.models.enums import UserStatus
from tests.factories import DEFAULT_PASSWORD, make_customer, make_staff

REGISTER = "/v1/auth/register"
LOGIN = "/v1/auth/login"
STAFF_LOGIN = "/v1/auth/staff/login"
MFA_VERIFY = "/v1/auth/staff/mfa/verify"
REFRESH = "/v1/auth/refresh"
LOGOUT = "/v1/auth/logout"
ME = "/v1/auth/me"


async def test_customer_registration_succeeds(client, db) -> None:
    resp = await client.post(
        REGISTER,
        json={
            "email": "new.shopper@example.com",
            "password": "Thunder-Maple-77x",
            "first_name": "Nina",
            "last_name": "Okafor",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["user"]["email"] == "new.shopper@example.com"
    assert "password" not in str(body)
    assert "password_hash" not in str(body)


async def test_registration_rejects_weak_password(client) -> None:
    resp = await client.post(
        REGISTER,
        json={
            "email": "weak@example.com",
            "password": "short",
            "first_name": "Weak",
            "last_name": "Pass",
        },
    )
    assert resp.status_code == 422


async def test_duplicate_registration_conflicts(client, db) -> None:
    await make_customer(db, email="taken@example.com")
    await db.commit()
    resp = await client.post(
        REGISTER,
        json={
            "email": "taken@example.com",
            "password": "Thunder-Maple-77x",
            "first_name": "Dup",
            "last_name": "User",
        },
    )
    assert resp.status_code == 409


async def test_customer_login_sets_httponly_cookies(client, db) -> None:
    await make_customer(db, email="login@example.com")
    await db.commit()
    resp = await client.post(
        LOGIN, json={"email": "login@example.com", "password": DEFAULT_PASSWORD}
    )
    assert resp.status_code == 200
    cookies = resp.headers.get_list("set-cookie")
    access = next(c for c in cookies if c.startswith(settings.ACCESS_COOKIE_NAME))
    assert "HttpOnly" in access
    assert "SameSite=lax" in access.lower() or "samesite=lax" in access.lower()


async def test_login_with_wrong_password_is_401(client, db) -> None:
    await make_customer(db, email="wrong@example.com")
    await db.commit()
    resp = await client.post(LOGIN, json={"email": "wrong@example.com", "password": "NotTheRightOne1!"})
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Invalid email or password."


async def test_login_unknown_email_gives_identical_error(client) -> None:
    resp = await client.post(LOGIN, json={"email": "ghost@example.com", "password": "NotTheRightOne1!"})
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Invalid email or password."


async def test_suspended_account_cannot_log_in(client, db) -> None:
    await make_customer(db, email="susp@example.com", status=UserStatus.SUSPENDED.value)
    await db.commit()
    resp = await client.post(LOGIN, json={"email": "susp@example.com", "password": DEFAULT_PASSWORD})
    assert resp.status_code == 403


async def test_lockout_after_five_failures(client, db) -> None:
    await make_customer(db, email="lock@example.com")
    await db.commit()
    for _ in range(settings.LOGIN_MAX_FAILURES):
        await client.post(LOGIN, json={"email": "lock@example.com", "password": "WrongPassword11!"})
    resp = await client.post(
        LOGIN, json={"email": "lock@example.com", "password": DEFAULT_PASSWORD}
    )
    assert resp.status_code == 423
    assert "Retry-After" in resp.headers


async def test_csrf_required_on_unsafe_methods(client, db) -> None:
    await make_customer(db, email="csrf@example.com")
    await db.commit()
    headers = {settings.CSRF_HEADER_NAME: "forged-value-not-matching-cookie"}
    resp = await client.post(
        LOGIN,
        json={"email": "csrf@example.com", "password": DEFAULT_PASSWORD},
        headers=headers,
    )
    assert resp.status_code == 403


async def test_me_requires_authentication(client) -> None:
    client.cookies.clear()
    resp = await client.get(ME)
    assert resp.status_code == 401


async def test_me_returns_identity(client, db) -> None:
    await make_customer(db, email="me@example.com")
    await db.commit()
    await client.post(LOGIN, json={"email": "me@example.com", "password": DEFAULT_PASSWORD})
    resp = await client.get(ME)
    assert resp.status_code == 200
    assert resp.json()["user"]["email"] == "me@example.com"


async def test_invalid_jwt_is_rejected(client) -> None:
    client.cookies.set(settings.ACCESS_COOKIE_NAME, "not.a.jwt")
    resp = await client.get(ME)
    assert resp.status_code == 401


# ---------------------------------------------------------------- refresh ---

async def test_refresh_rotates_token(client, db) -> None:
    await make_customer(db, email="rot@example.com")
    await db.commit()
    await client.post(LOGIN, json={"email": "rot@example.com", "password": DEFAULT_PASSWORD})
    first = client.cookies.get(settings.REFRESH_COOKIE_NAME)
    resp = await client.post(REFRESH)
    assert resp.status_code == 200
    second = client.cookies.get(settings.REFRESH_COOKIE_NAME)
    assert first != second, "Refresh token must rotate on every use"


async def test_refresh_token_reuse_revokes_family(client, db) -> None:
    await make_customer(db, email="reuse@example.com")
    await db.commit()
    await client.post(LOGIN, json={"email": "reuse@example.com", "password": DEFAULT_PASSWORD})
    stolen = client.cookies.get(settings.REFRESH_COOKIE_NAME)

    assert (await client.post(REFRESH)).status_code == 200  # legitimate rotation

    client.cookies.set(settings.REFRESH_COOKIE_NAME, stolen)  # attacker replays
    replay = await client.post(REFRESH)
    assert replay.status_code == 401

    # The whole family is now dead — the honest client cannot refresh either.
    assert (await client.post(REFRESH)).status_code == 401


async def test_logout_revokes_session(client, db) -> None:
    await make_customer(db, email="out@example.com")
    await db.commit()
    await client.post(LOGIN, json={"email": "out@example.com", "password": DEFAULT_PASSWORD})
    assert (await client.post(LOGOUT)).status_code == 200
    assert (await client.post(REFRESH)).status_code == 401


# ------------------------------------------------------------------- staff ---

async def test_staff_login_requires_mfa(client, db) -> None:
    await make_staff(db, email="ops@example.com")
    await db.commit()
    resp = await client.post(STAFF_LOGIN, json={"email": "ops@example.com", "password": DEFAULT_PASSWORD})
    assert resp.status_code == 200
    assert resp.json()["status"] == "mfa_required"
    assert "challenge_token" in resp.json()
    assert settings.ACCESS_COOKIE_NAME not in resp.cookies


async def test_staff_mfa_verify_issues_session(client, db) -> None:
    _, secret = await make_staff(db, email="ops2@example.com")
    await db.commit()
    challenge = (
        await client.post(STAFF_LOGIN, json={"email": "ops2@example.com", "password": DEFAULT_PASSWORD})
    ).json()["challenge_token"]
    resp = await client.post(
        MFA_VERIFY, json={"challenge_token": challenge, "code": pyotp.TOTP(secret).now()}
    )
    assert resp.status_code == 200
    assert resp.json()["user"]["user_type"] == "staff"


async def test_staff_mfa_wrong_code_rejected(client, db) -> None:
    await make_staff(db, email="ops3@example.com")
    await db.commit()
    challenge = (
        await client.post(STAFF_LOGIN, json={"email": "ops3@example.com", "password": DEFAULT_PASSWORD})
    ).json()["challenge_token"]
    resp = await client.post(MFA_VERIFY, json={"challenge_token": challenge, "code": "000000"})
    assert resp.status_code == 401


async def test_staff_cannot_use_customer_login(client, db) -> None:
    await make_staff(db, email="ops4@example.com")
    await db.commit()
    resp = await client.post(LOGIN, json={"email": "ops4@example.com", "password": DEFAULT_PASSWORD})
    assert resp.status_code == 401  # realm mismatch == invalid credentials


async def test_customer_cannot_use_staff_login(client, db) -> None:
    await make_customer(db, email="shopper9@example.com")
    await db.commit()
    resp = await client.post(
        STAFF_LOGIN, json={"email": "shopper9@example.com", "password": DEFAULT_PASSWORD}
    )
    assert resp.status_code == 401