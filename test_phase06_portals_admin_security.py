"""Phase 06 integration & security test suite: Customer Portal, Admin Dashboard, RBAC, CMS, Settings & Isolation.

Run against PostgreSQL + Redis in the dev/CI environment:
    cd backend && pytest tests/test_phase06_portals_admin_security.py -v
"""

from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.catalog_enums import CmsPageStatus
from app.models.commerce import Order
from app.schemas.admin_reports import DatePreset
from app.schemas.customer_portal import AddressCreate, AddressUpdate, CustomerProfileUpdate
from app.schemas.staff_cms_settings import CmsPageCreate, SettingUpdateInput
from app.services import (
    admin_reports_service,
    cms_settings_service,
    customer_portal_service,
    staff_rbac_service,
)


@pytest.mark.asyncio
async def test_address_edit_preserves_historical_order_snapshot(
    db: AsyncSession,
    customer_user,
) -> None:
    """Editing a saved address must NEVER mutate shipping_address_snapshot on an existing order."""
    addr = await customer_portal_service.create_address(
        db,
        customer_user,
        AddressCreate(
            recipient_name="Jane Buyer",
            line1="100 Main St",
            city="Austin",
            state="TX",
            postal_code="78701",
            is_default_shipping=True,
        ),
    )
    order = Order(
        order_number=f"ORD-SNAP-{uuid.uuid4().hex[:6]}",
        customer_user_id=customer_user.id,
        customer_email=customer_user.email,
        shipping_address_snapshot=addr.to_snapshot(),
        total_cents=2500,
    )
    db.add(order)
    await db.flush()

    await customer_portal_service.update_address(
        db, customer_user, addr.id, AddressUpdate(line1="999 New Boulevard")
    )
    await db.refresh(order)
    assert order.shipping_address_snapshot["line1"] == "100 Main St"


@pytest.mark.asyncio
async def test_staff_cannot_escalate_own_role(
    db: AsyncSession,
    admin_user,
) -> None:
    """Self-privilege escalation is always rejected with HTTP 403."""
    with pytest.raises(HTTPException) as exc:
        await staff_rbac_service.assign_role_to_staff(
            db, admin_user.id, "super_admin", admin_user
        )
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_cms_sanitizes_script_and_publishes_to_storefront(
    db: AsyncSession,
    admin_user,
) -> None:
    """CMS content strips <script> tags and reflects published pages on public storefront."""
    page = await cms_settings_service.create_cms_page(
        db,
        CmsPageCreate(
            slug=f"about-test-{uuid.uuid4().hex[:5]}",
            title="About Us",
            body_html="<p>Welcome</p><script>alert('xss')</script>",
            status=CmsPageStatus.DRAFT,
        ),
        admin_user,
    )
    assert "<script>" not in page.body_html
    assert "alert(" not in page.body_html

    await cms_settings_service.set_cms_page_status(
        db, page.id, CmsPageStatus.PUBLISHED, admin_user
    )
    public = await cms_settings_service.get_public_cms_page(db, page.slug)
    assert public.id == page.id


@pytest.mark.asyncio
async def test_settings_rejects_secret_keys_and_non_usd_currency(
    db: AsyncSession,
    admin_user,
) -> None:
    """Secret-bearing keys and non-USD v1 currency mutations are rejected."""
    with pytest.raises(HTTPException) as exc1:
        await cms_settings_service.update_setting(
            db, "stripe_secret_key", SettingUpdateInput(value={"value": "sk_live_x"}), admin_user
        )
    assert exc1.value.status_code == 403

    with pytest.raises(HTTPException) as exc2:
        await cms_settings_service.update_setting(
            db, "store_currency", SettingUpdateInput(value={"value": "BDT"}), admin_user
        )
    assert exc2.value.status_code == 422


@pytest.mark.asyncio
async def test_admin_dashboard_and_csv_export(
    db: AsyncSession,
    admin_user,
) -> None:
    """Admin dashboard metrics and CSV export run cleanly from real DB queries."""
    window = admin_reports_service.resolve_date_window(DatePreset.LAST_30_DAYS)
    dash = await admin_reports_service.get_admin_dashboard(db, window)
    assert "gross_sales_cents" in dash
    assert "metric_definitions" in dash

    filename, csv_text = await admin_reports_service.generate_report_csv(
        db, report_type="orders", window=window, actor=admin_user
    )
    assert filename.endswith(".csv")
    assert "order_number" in csv_text
