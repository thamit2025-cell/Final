"""Role-based access control and realm separation."""

from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient

from app.api.deps import get_current_customer, get_current_staff, get_db, require_permission
from app.core.config import settings
from app.models.enums import UserStatus
from tests.factories import DEFAULT_PASSWORD, grant, make_customer, make_staff


def _probe_app(db) -> FastAPI:  # type: ignore[no-untyped-def]
    """A tiny app exposing one endpoint per dependency under test."""
    probe = FastAPI()

    @probe.get("/staff-only")
    async def staff_only(user=Depends(get_current_staff)):  # type: ignore[no-untyped-def]
        return {"ok": True, "id": str(user.id)}

    @probe.get("/customer-only")
    async def customer_only(user=Depends(get_current_customer)):  # type: ignore[no-untyped-def]
        return {"ok": True, "id": str(user.id)}

    @probe.get("/needs-audit-read")
    async def needs_perm(user=Depends(require_permission("audit:read"))):  # type: ignore[no-untyped-def]
        return {"ok": True}

    async def _get_db():  # type: ignore[no-untyped-def]
        yield db

    probe.dependency_overrides[get_db] = _get_db
    return probe


async def _authed_client(probe: FastAPI, access_cookie: str) -> AsyncClient:
    ac = AsyncClient(transport=ASGITransport(app=probe), base_url="http://probe")
    ac.cookies.set(settings.ACCESS_COOKIE_NAME, access_cookie)
    return ac


async def _login_and_get_cookie(client, *, email: str, staff: bool, secret: str = "") -> str:
    if staff:
        import pyotp

        challenge = (
            await client.post("/v1/auth/staff/login", json={"email": email, "password": DEFAULT_PASSWORD})
        ).json()["challenge_token"]
        await client.post(
            "/v1/auth/staff/mfa/verify",
            json={"challenge_token": challenge, "code": pyotp.TOTP(secret).now()},
        )
    else:
        await client.post("/v1/auth/login", json={"email": email, "password": DEFAULT_PASSWORD})
    return client.cookies.get(settings.ACCESS_COOKIE_NAME)


async def test_customer_token_rejected_on_staff_endpoint(client, db) -> None:
    await make_customer(db, email="rbac.cust@example.com")
    await db.commit()
    cookie = await _login_and_get_cookie(client, email="rbac.cust@example.com", staff=False)
    async with await _authed_client(_probe_app(db), cookie) as ac:
        assert (await ac.get("/staff-only")).status_code == 403


async def test_staff_token_rejected_on_customer_endpoint(client, db) -> None:
    _, secret = await make_staff(db, email="rbac.staff@example.com")
    await db.commit()
    cookie = await _login_and_get_cookie(
        client, email="rbac.staff@example.com", staff=True, secret=secret
    )
    async with await _authed_client(_probe_app(db), cookie) as ac:
        assert (await ac.get("/customer-only")).status_code == 403


async def test_authorized_role_passes(client, db) -> None:
    user, secret = await make_staff(db, email="rbac.analyst@example.com")
    await grant(db, user, role_code="analyst_t", permissions=["audit:read"])
    await db.commit()
    cookie = await _login_and_get_cookie(
        client, email="rbac.analyst@example.com", staff=True, secret=secret
    )
    async with await _authed_client(_probe_app(db), cookie) as ac:
        assert (await ac.get("/needs-audit-read")).status_code == 200


async def test_missing_permission_is_forbidden(client, db) -> None:
    user, secret = await make_staff(db, email="rbac.noperm@example.com")
    await grant(db, user, role_code="picker_t", permissions=["inventory:read"])
    await db.commit()
    cookie = await _login_and_get_cookie(
        client, email="rbac.noperm@example.com", staff=True, secret=secret
    )
    async with await _authed_client(_probe_app(db), cookie) as ac:
        resp = await ac.get("/needs-audit-read")
        assert resp.status_code == 403
        assert "audit:read" in resp.json()["detail"]


async def test_wildcard_permission_grants_everything(client, db) -> None:
    user, secret = await make_staff(db, email="rbac.super@example.com")
    await grant(db, user, role_code="super_t", permissions=["*:*"])
    await db.commit()
    cookie = await _login_and_get_cookie(
        client, email="rbac.super@example.com", staff=True, secret=secret
    )
    async with await _authed_client(_probe_app(db), cookie) as ac:
        assert (await ac.get("/needs-audit-read")).status_code == 200


async def test_suspended_staff_loses_access(client, db) -> None:
    user, secret = await make_staff(db, email="rbac.susp@example.com")
    await grant(db, user, role_code="mgr_t", permissions=["audit:read"])
    await db.commit()
    cookie = await _login_and_get_cookie(
        client, email="rbac.susp@example.com", staff=True, secret=secret
    )
    user.status = UserStatus.SUSPENDED.value
    await db.commit()
    async with await _authed_client(_probe_app(db), cookie) as ac:
        assert (await ac.get("/needs-audit-read")).status_code == 403