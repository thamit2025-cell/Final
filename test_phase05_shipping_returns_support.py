"""Phase 05 integration test suite: Shipping, Partial Fulfillment, Returns/RMA, Refunds, Support & Outbox.

Run against PostgreSQL + Redis in the dev/CI environment:
    cd backend && pytest tests/test_phase05_shipping_returns_support.py -v
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.commerce import InventoryLevel, InventoryMovement, Order, OrderItem, Warehouse
from app.models.commerce_enums import (
    FulfillmentStatus,
    OrderStatus,
    PaymentStatus,
    ReturnStatus,
    ShipmentStatus,
)
from app.models.system import OutboxEvent
from app.services import outbox_service, shipping_service


@pytest.mark.asyncio
async def test_shipping_method_price_tampering_prevented(
    db: AsyncSession,
    admin_user,
) -> None:
    """Backend calculates authoritative shipping price regardless of frontend values."""
    from app.schemas.shipping import ShippingMethodCreate

    method = await shipping_service.create_shipping_method(
        db,
        ShippingMethodCreate(code="express_test", name="Express", price_cents=1999),
        admin_user,
    )
    await db.flush()
    resolved, price = await shipping_service.calculate_shipping_price_cents(db, method.id, 5000)
    assert resolved.id == method.id
    assert price == 1999


@pytest.mark.asyncio
async def test_partial_shipment_complete_and_over_shipment_prevented(
    db: AsyncSession,
    admin_user,
    customer_user,
) -> None:
    """Order qty=5 -> ship 3 (partially_fulfilled) -> ship 2 (fulfilled) -> extra 1 rejected (409)."""
    from fastapi import HTTPException
    from app.schemas.shipping import ShipmentCreate, ShipmentItemInput

    order = Order(
        order_number=f"ORD-TEST-{uuid.uuid4().hex[:6]}",
        customer_user_id=customer_user.id,
        customer_email=customer_user.email,
        status=OrderStatus.CONFIRMED.value,
        payment_status=PaymentStatus.PAID.value,
        fulfillment_status=FulfillmentStatus.UNFULFILLED.value,
        subtotal_cents=10000,
        shipping_cents=500,
        tax_cents=0,
        total_cents=10500,
    )
    db.add(order)
    await db.flush()
    item = OrderItem(
        order_id=order.id,
        sku_snapshot="SKU-PARTIAL-1",
        product_name_snapshot="Test Widget",
        quantity=5,
        unit_price_cents=2000,
        line_total_cents=10000,
    )
    db.add(item)
    await db.flush()

    s1 = await shipping_service.create_shipment(
        db,
        ShipmentCreate(
            order_id=order.id,
            tracking_number="TRK-001",
            items=[ShipmentItemInput(order_item_id=item.id, quantity=3)],
        ),
        admin_user,
    )
    assert s1.status == ShipmentStatus.LABEL_CREATED.value
    await db.refresh(order)
    assert order.fulfillment_status == FulfillmentStatus.PARTIALLY_FULFILLED.value

    await shipping_service.create_shipment(
        db,
        ShipmentCreate(
            order_id=order.id,
            tracking_number="TRK-002",
            items=[ShipmentItemInput(order_item_id=item.id, quantity=2)],
        ),
        admin_user,
    )
    await db.refresh(order)
    assert order.fulfillment_status == FulfillmentStatus.FULFILLED.value

    with pytest.raises(HTTPException) as exc:
        await shipping_service.create_shipment(
            db,
            ShipmentCreate(
                order_id=order.id,
                items=[ShipmentItemInput(order_item_id=item.id, quantity=1)],
            ),
            admin_user,
        )
    assert exc.value.status_code == 409


@pytest.mark.asyncio
async def test_return_lifecycle_single_restock_and_simulated_refund(
    db: AsyncSession,
    admin_user,
    customer_user,
    sample_variant,
) -> None:
    """Full RMA flow: request -> approve -> receive -> inspect+restock once -> simulated refund."""
    from fastapi import HTTPException
    from app.models.commerce_enums import RefundStatus, ReturnItemCondition, ReturnResolution
    from app.schemas.returns_support import (
        RefundCreate,
        RefundStatusUpdate,
        ReturnInspectInput,
        ReturnInspectItemInput,
        ReturnItemCreate,
        ReturnReceiveInput,
        ReturnReceiveItemInput,
        ReturnRequestCreate,
        ReturnReviewInput,
    )
    from app.services import returns_service

    wh = Warehouse(code=f"WH-{uuid.uuid4().hex[:4]}", name="Main Warehouse")
    db.add(wh)
    await db.flush()
    lvl = InventoryLevel(warehouse_id=wh.id, variant_id=sample_variant.id, on_hand=10, reserved=0)
    db.add(lvl)

    order = Order(
        order_number=f"ORD-RMA-{uuid.uuid4().hex[:6]}",
        customer_user_id=customer_user.id,
        customer_email=customer_user.email,
        status=OrderStatus.FULFILLED.value,
        payment_status=PaymentStatus.PAID.value,
        fulfillment_status=FulfillmentStatus.FULFILLED.value,
        subtotal_cents=4000,
        total_cents=4000,
        delivered_at=datetime.now(UTC),
    )
    db.add(order)
    await db.flush()
    oi = OrderItem(
        order_id=order.id,
        variant_id=sample_variant.id,
        sku_snapshot=sample_variant.sku,
        product_name_snapshot="Returnable Item",
        quantity=2,
        fulfilled_quantity=2,
        unit_price_cents=2000,
        line_total_cents=4000,
    )
    db.add(oi)
    await db.flush()

    ret = await returns_service.create_customer_return(
        db,
        ReturnRequestCreate(
            order_id=order.id,
            reason_code="damaged",
            customer_notes="Box crushed",
            items=[ReturnItemCreate(order_item_id=oi.id, quantity=1)],
        ),
        customer_user,
    )
    assert ret.status == ReturnStatus.REQUESTED.value

    ret = await returns_service.review_return(
        db, ret.id, ReturnReviewInput(approve=True, instructions="Send back"), admin_user
    )
    assert ret.status == ReturnStatus.APPROVED.value

    ret = await returns_service.receive_return(
        db,
        ret.id,
        ReturnReceiveInput(items=[ReturnReceiveItemInput(return_item_id=ret.items[0].id, received_quantity=1)]),
        admin_user,
    )
    assert ret.status == ReturnStatus.RECEIVED.value

    ret = await returns_service.inspect_and_resolve_return(
        db,
        ret.id,
        ReturnInspectInput(
            items=[
                ReturnInspectItemInput(
                    return_item_id=ret.items[0].id,
                    accepted_quantity=1,
                    rejected_quantity=0,
                    condition=ReturnItemCondition.LIKE_NEW,
                    restock_approved=True,
                    warehouse_id=wh.id,
                )
            ],
            resolution=ReturnResolution.REFUND,
        ),
        admin_user,
    )
    assert ret.status == ReturnStatus.RESOLVED.value
    await db.refresh(lvl)
    assert lvl.on_hand == 11  # Restocked exactly once

    # Simulated refund works and rejects excess amount
    refund = await returns_service.create_simulated_refund(
        db, RefundCreate(order_id=order.id, return_id=ret.id, amount_cents=2000), admin_user
    )
    assert refund.is_simulated is True
    await returns_service.update_simulated_refund_status(
        db, refund.id, RefundStatusUpdate(status=RefundStatus.SIMULATED_COMPLETED), admin_user
    )
    with pytest.raises(HTTPException) as exc:
        await returns_service.create_simulated_refund(
            db, RefundCreate(order_id=order.id, amount_cents=3000), admin_user
        )
    assert exc.value.status_code == 409

    # Outbox batch processes events cleanly
    res = await outbox_service.process_pending_outbox_batch(db)
    assert res["published"] >= 1


@pytest.mark.asyncio
async def test_support_internal_notes_hidden_from_customer(
    db: AsyncSession,
    admin_user,
    customer_user,
) -> None:
    """Staff internal notes must never appear in customer ticket responses."""
    from app.schemas.returns_support import TicketCreate, TicketReplyInput
    from app.services import support_service

    ticket = await support_service.create_customer_ticket(
        db,
        TicketCreate(subject="Where is my package?", description="Tracking has not moved."),
        customer_user,
    )
    await support_service.admin_reply_ticket(
        db,
        ticket.id,
        TicketReplyInput(body="Internal fraud check note", is_internal_note=True),
        admin_user,
        allow_internal_note=True,
    )
    await support_service.admin_reply_ticket(
        db,
        ticket.id,
        TicketReplyInput(body="We contacted the carrier for you.", is_internal_note=False),
        admin_user,
        allow_internal_note=True,
    )

    cust_view = await support_service.get_customer_ticket(db, ticket.id, customer_user.id)
    assert all(not m.is_internal_note for m in cust_view.messages)
    assert not any("Internal fraud check note" in m.body for m in cust_view.messages)
