"""Phase 08 MicroFlex Custom Business Features pytest suite (requires live DB + pytest)."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.services.bd_localization_service import (
    format_minor_units,
    utc_to_asia_dhaka_iso,
    validate_bd_address,
    validate_bd_phone,
)
from app.services.bd_payment_adapter import BD_PAYMENT_ADAPTER_CATALOG, UnconfiguredBdPaymentAdapter
from app.services.membership_loyalty_service import (
    calculate_points_for_order_cents,
    select_eligible_tier,
)


def test_bd_phone_and_address_validation() -> None:
    ok1 = validate_bd_phone("01712345678")
    assert ok1.valid and ok1.normalized_e164 == "+8801712345678" and ok1.local_format == "01712345678"
    ok2 = validate_bd_phone("+8801912-345678")
    assert ok2.valid and ok2.normalized_e164 == "+8801912345678"
    assert not validate_bd_phone("01212345678").valid
    assert not validate_bd_phone("1712345678").valid  # leading zero missing

    errs = validate_bd_address(
        {
            "full_name": "Rafiqul Islam",
            "phone": "01712345678",
            "division": "Khulna",
            "district": "Khulna",
            "upazila_thana": "Sonadanga",
            "area_locality": "Shib Bari",
            "street_house": "House 12, Road 4",
            "postal_code": "9100",
        }
    )
    assert errs == []


def test_bdt_integer_formatting_and_asia_dhaka_timezone() -> None:
    assert format_minor_units(12500050, "BDT") == "৳1,25,000.50"
    assert format_minor_units(1999, "USD") == "$19.99"
    dt = datetime(2026, 12, 6, 9, 0, 0, tzinfo=timezone.utc)
    assert utc_to_asia_dhaka_iso(dt) == "2026-12-06T15:00:00+06:00"


def test_membership_eligibility_and_loyalty_integer_math() -> None:
    assert calculate_points_for_order_cents(eligible_cents=10000, multiplier_bps=12500) == 125
    assert calculate_points_for_order_cents(eligible_cents=99, multiplier_bps=10000) == 0

    tiers = [
        SimpleNamespace(code="basic", rank_order=0, min_eligible_spend_cents=0, min_eligible_orders=0, min_membership_days=0, is_active=True, is_paid_tier=False),
        SimpleNamespace(code="silver", rank_order=1, min_eligible_spend_cents=50000, min_eligible_orders=3, min_membership_days=0, is_active=True, is_paid_tier=False),
        SimpleNamespace(code="gold", rank_order=2, min_eligible_spend_cents=200000, min_eligible_orders=10, min_membership_days=0, is_active=True, is_paid_tier=False),
    ]
    chosen = select_eligible_tier(tiers=tiers, eligible_spend_cents=75000, eligible_order_count=4, membership_days=10)
    assert chosen is not None and chosen.code == "silver"


@pytest.mark.asyncio
async def test_unconfigured_bd_payment_adapter_refuses_execution() -> None:
    bkash = next(a for a in BD_PAYMENT_ADAPTER_CATALOG if a.code == "bkash")
    assert not bkash.live_verified
    adapter = UnconfiguredBdPaymentAdapter(bkash)
    with pytest.raises(RuntimeError):
        await adapter.initiate_payment(order_number="ORD-1", amount_minor=50000, currency="BDT")
