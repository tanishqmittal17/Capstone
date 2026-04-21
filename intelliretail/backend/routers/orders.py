"""
This router handles order tracking for IntelliRetail customers.
It connects to core/database.py to look up orders and delivery info.
Routes: GET /orders/{order_id}/track, GET /orders (list customer orders)
"""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.auth import require_customer
from backend.core.database import get_db_session
from backend.models.db_models import CustomerProfile, DeliveryOrder, Order, OrderItem, Product
from backend.models.schemas import OrderItemOut, OrderOut, OrderTrackResponse, TrackingUpdate

router = APIRouter()


# Look up the customer profile for the logged-in user.
async def get_customer_profile(user_id: uuid.UUID, db_session: AsyncSession):
    """Return the CustomerProfile row for the given user, or raise 404."""
    result = await db_session.execute(
        select(CustomerProfile).where(CustomerProfile.user_id == user_id)
    )
    profile = result.scalar_one_or_none()
    if not profile:
        raise HTTPException(status_code=404, detail="Customer profile not found")
    return profile


# Build tracking update events based on the order status.
def build_tracking_updates(order: Order) -> list[TrackingUpdate]:
    """Return a list of timeline events based on current order status."""
    updates = [TrackingUpdate(time=str(order.placed_at), message="Order placed successfully")]

    status_messages = {
        "processing": "Your order is being processed",
        "shipped": "Your order has been shipped",
        "delivered": "Your order has been delivered",
        "cancelled": "Your order was cancelled",
    }

    for status_step in ["processing", "shipped", "delivered"]:
        if order.status in ("processing", "shipped", "delivered") and status_step == "processing":
            updates.append(TrackingUpdate(time="", message=status_messages["processing"]))
        if order.status in ("shipped", "delivered") and status_step == "shipped":
            updates.append(TrackingUpdate(time="", message=status_messages["shipped"]))
        if order.status == "delivered" and status_step == "delivered":
            updates.append(TrackingUpdate(time="", message=status_messages["delivered"]))

    if order.status == "cancelled":
        updates.append(TrackingUpdate(time="", message=status_messages["cancelled"]))

    return updates


# GET /orders/{order_id}/track — get full tracking details for one order.
@router.get("/{order_id}/track", response_model=OrderTrackResponse)
async def track_order(
    order_id: uuid.UUID,
    current_user=Depends(require_customer),
    db_session: AsyncSession = Depends(get_db_session),
) -> OrderTrackResponse:
    """Return full tracking info including status timeline and delivery details."""
    customer_profile = await get_customer_profile(current_user.id, db_session)

    # Fetch the order and make sure it belongs to this customer.
    order_result = await db_session.execute(
        select(Order).where(Order.id == order_id, Order.customer_id == customer_profile.id)
    )
    order = order_result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    # Fetch the line items for this order.
    items_result = await db_session.execute(
        select(OrderItem).where(OrderItem.order_id == order_id)
    )
    order_items = items_result.scalars().all()

    # Enrich each item with the product name.
    enriched_items = []
    for item in order_items:
        product_result = await db_session.execute(select(Product).where(Product.id == item.product_id))
        product = product_result.scalar_one_or_none()
        enriched_items.append(OrderItemOut(
            id=item.id,
            product_id=item.product_id,
            product_name=product.name if product else "Unknown",
            quantity=item.quantity,
            unit_price=item.unit_price,
        ))

    # Fetch the delivery record for this order.
    delivery_result = await db_session.execute(
        select(DeliveryOrder).where(DeliveryOrder.order_id == order_id)
    )
    delivery = delivery_result.scalar_one_or_none()

    tracking_updates = build_tracking_updates(order)

    return OrderTrackResponse(
        order_id=order.id,
        status=order.status,
        placed_at=order.placed_at,
        total_price=order.total_price,
        items=enriched_items,
        delivery_type=delivery.delivery_type if delivery else "standard",
        estimated_delivery=delivery.estimated_delivery if delivery else None,
        tracking_updates=tracking_updates,
    )


# GET /orders — list all orders for the current customer.
@router.get("/", response_model=list[OrderOut])
async def list_customer_orders(
    current_user=Depends(require_customer),
    db_session: AsyncSession = Depends(get_db_session),
) -> list[OrderOut]:
    """Return all orders placed by the logged-in customer, newest first."""
    customer_profile = await get_customer_profile(current_user.id, db_session)

    result = await db_session.execute(
        select(Order)
        .where(Order.customer_id == customer_profile.id)
        .order_by(Order.placed_at.desc())
        .limit(50)
    )
    orders = result.scalars().all()
    return [OrderOut.model_validate(o) for o in orders]
