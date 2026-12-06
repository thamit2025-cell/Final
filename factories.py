"""Test data builders."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.enums import UserStatus, UserType
from app.models.identity import CustomerProfile, Permission, Role, RolePermission, StaffProfile, User, UserRole
from app.services import mfa_service

DEFAULT_PASSWORD = "CorrectHorse-Battery9"


async def make_customer(
    db: AsyncSession,
    *,
    email: str = "customer@example.com",
    password: str = DEFAULT_PASSWORD,
    status: str = UserStatus.ACTIVE.value,
) -> User:
    user = User(
        email=email,
        password_hash=hash_password(password),
        user_type=UserType.CUSTOMER.value,
        status=status,
        first_name="Casey",
        last_name="Rivera",
    )
    db.add(user)
    await db.flush()
    db.add(CustomerProfile(user_id=user.id))
    await db.flush()
    return user


async def make_staff(
    db: AsyncSession,
    *,
    email: str = "staff@example.com",
    password: str = DEFAULT_PASSWORD,
    status: str = UserStatus.ACTIVE.value,
    with_mfa: bool = True,
    employee_code: str | None = None,
) -> tuple[User, str]:
    """Returns (user, totp_secret). Secret is '' when with_mfa is False."""
    user = User(
        email=email,
        password_hash=hash_password(password),
        user_type=UserType.STAFF.value,
        status=status,
        first_name="Morgan",
        last_name="Blake",
    )
    secret = ""
    if with_mfa:
        secret = mfa_service.generate_secret()
        mfa_service.store_secret(user, secret)
        user.mfa_enabled = True
    db.add(user)
    await db.flush()
    db.add(
        StaffProfile(
            user_id=user.id, employee_code=employee_code or f"EMP-{uuid.uuid4().hex[:8]}"
        )
    )
    await db.flush()
    return user, secret


async def grant(db: AsyncSession, user: User, *, role_code: str, permissions: list[str]) -> Role:
    role = Role(code=role_code, name=role_code.title(), is_system=False)
    db.add(role)
    await db.flush()
    for code in permissions:
        perm = Permission(code=code, domain=code.split(":")[0])
        db.add(perm)
        await db.flush()
        db.add(RolePermission(role_id=role.id, permission_id=perm.id))
    db.add(UserRole(user_id=user.id, role_id=role.id))
    await db.flush()
    return role