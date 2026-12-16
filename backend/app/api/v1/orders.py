from datetime import datetime, timezone
from decimal import Decimal
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.core.exceptions import BadRequestException, NotFoundException
from app.models.auth import User
from app.models.order import Order, OrderItem, OrderItemStatus, OrderStatus
from app.models.restaurant import MenuItem, RestaurantTable
from app.schemas.transactions import (
    OrderAddItemsRequest,
    OrderCreate,
    OrderItemInput,
    OrderItemResponse,
    OrderResponse,
    OrderStatusUpdate,
)
from app.utils.audit import record_audit_log

router = APIRouter(prefix="/orders", tags=["Order Management"])


def _generate_order_number() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    suffix = uuid.uuid4().hex[:5].upper()
    return f"ORD-{stamp}-{suffix}"


def _validate_and_prepare_items(
    db: Session,
    inputs: list[OrderItemInput],
) -> list[tuple[MenuItem, int, Decimal]]:
    prepared: list[tuple[MenuItem, int, Decimal]] = []
    for entry in inputs:
        menu_item = (
            db.query(MenuItem)
            .options(joinedload(MenuItem.category))
            .filter(MenuItem.id == entry.menu_item_id)
            .first()
        )
        if not menu_item:
            raise NotFoundException("MenuItem", entry.menu_item_id)
        if not menu_item.is_active or (menu_item.category and not menu_item.category.is_active):
            raise BadRequestException(
                f"Menu item '{menu_item.name}' is inactive and cannot be ordered"
            )
        if not menu_item.is_available:
            raise BadRequestException(
                f"Menu item '{menu_item.name}' is currently unavailable"
            )

        line_total = (menu_item.price * Decimal(entry.quantity)).quantize(Decimal("0.01"))
        prepared.append((menu_item, entry.quantity, line_total))
    return prepared


def _build_order_items(
    db: Session,
    order_id: int,
    inputs: list[OrderItemInput],
    actor_id: int,
) -> list[OrderItem]:
    prepared = _validate_and_prepare_items(db, inputs)
    created_items: list[OrderItem] = []
    for menu_item, quantity, line_total in prepared:
        oi = OrderItem(
            order_id=order_id,
            menu_item_id=menu_item.id,
            item_name_snapshot=menu_item.name,
            unit_price_snapshot=menu_item.price,
            quantity=quantity,
            line_total=line_total,
            status=OrderItemStatus.ACTIVE,
            created_by=actor_id,
            updated_by=actor_id,
        )
        db.add(oi)
        created_items.append(oi)
    return created_items


def _to_order_response(order: Order) -> OrderResponse:
    active_subtotal = sum(
        (i.line_total for i in order.items if i.status == OrderItemStatus.ACTIVE),
        Decimal("0.00"),
    )
    return OrderResponse(
        id=order.id,
        order_number=order.order_number,
        table_id=order.table_id,
        table_number=order.table.table_number if order.table else "",
        waiter_id=order.waiter_id,
        status=order.status,
        notes=order.notes,
        cancelled_reason=order.cancelled_reason,
        items=[
            OrderItemResponse(
                id=i.id,
                menu_item_id=i.menu_item_id,
                item_name_snapshot=i.item_name_snapshot,
                unit_price_snapshot=i.unit_price_snapshot,
                quantity=i.quantity,
                line_total=i.line_total,
                status=i.status,
            )
            for i in order.items
        ],
        active_subtotal=active_subtotal,
        created_at=order.created_at,
        updated_at=order.updated_at,
    )


@router.get("", response_model=list[OrderResponse], summary="List orders")
def list_orders(
    status_filter: OrderStatus | None = Query(default=None, alias="status"),
    table_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("ADMIN", "CASHIER", "WAITER")),
) -> list[OrderResponse]:
    q = db.query(Order).options(joinedload(Order.table), joinedload(Order.items))
    if status_filter is not None:
        q = q.filter(Order.status == status_filter)
    if table_id is not None:
        q = q.filter(Order.table_id == table_id)
    orders = q.order_by(Order.id.desc()).all()
    return [_to_order_response(o) for o in orders]


@router.get("/{order_id}", response_model=OrderResponse, summary="Get order details")
def get_order(
    order_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("ADMIN", "CASHIER", "WAITER")),
) -> OrderResponse:
    order = (
        db.query(Order)
        .options(joinedload(Order.table), joinedload(Order.items))
        .filter(Order.id == order_id)
        .first()
    )
    if not order:
        raise NotFoundException("Order", order_id)
    return _to_order_response(order)


@router.post(
    "",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new restaurant order",
)
def create_order(
    payload: OrderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN", "CASHIER", "WAITER")),
) -> OrderResponse:
    table = db.query(RestaurantTable).filter(RestaurantTable.id == payload.table_id).first()
    if not table:
        raise NotFoundException("RestaurantTable", payload.table_id)
    if not table.is_active:
        raise BadRequestException(
            f"Table '{table.table_number}' is deactivated and cannot accept new orders"
        )

    _validate_and_prepare_items(db, payload.items)

    order = Order(
        order_number=_generate_order_number(),
        table_id=table.id,
        waiter_id=current_user.employee_id,
        status=OrderStatus.PENDING,
        notes=payload.notes,
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(order)
    db.flush()

    _build_build = _build_order_items(db, order.id, payload.items, current_user.id)
    db.flush()

    record_audit_log(
        db,
        entity_type="Order",
        entity_id=order.id,
        action="CREATE",
        actor_id=current_user.id,
        changes={"table_id": table.id, "item_count": len(_build_build)},
    )
    db.commit()

    order = (
        db.query(Order)
        .options(joinedload(Order.table), joinedload(Order.items))
        .filter(Order.id == order.id)
        .first()
    )
    return _to_order_response(order)


@router.post("/{order_id}/items", response_model=OrderResponse, summary="Add items to an open order")
def add_order_items(
    order_id: int,
    payload: OrderAddItemsRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN", "CASHIER", "WAITER")),
) -> OrderResponse:
    order = (
        db.query(Order)
        .options(joinedload(Order.table), joinedload(Order.items))
        .filter(Order.id == order_id)
        .first()
    )
    if not order:
        raise NotFoundException("Order", order_id)
    if order.status in (OrderStatus.BILLED, OrderStatus.CANCELLED):
        raise BadRequestException(f"Cannot add items to an order in '{order.status.value}' status")

    _build_order_items(db, order.id, payload.items, current_user.id)
    order.updated_by = current_user.id
    record_audit_log(
        db,
        entity_type="Order",
        entity_id=order.id,
        action="UPDATE",
        actor_id=current_user.id,
        changes={"added_items": len(payload.items)},
    )
    db.commit()
    db.refresh(order)
    return _to_order_response(order)


@router.patch(
    "/{order_id}/items/{order_item_id}/cancel",
    response_model=OrderResponse,
    summary="Cancel a single item in an open order (no hard delete)",
)
def cancel_order_item(
    order_id: int,
    order_item_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN", "CASHIER", "WAITER")),
) -> OrderResponse:
    order = (
        db.query(Order)
        .options(joinedload(Order.table), joinedload(Order.items))
        .filter(Order.id == order_id)
        .first()
    )
    if not order:
        raise NotFoundException("Order", order_id)
    if order.status in (OrderStatus.BILLED, OrderStatus.CANCELLED):
        raise BadRequestException(f"Cannot modify items on an order in '{order.status.value}' status")

    item = next((i for i in order.items if i.id == order_item_id), None)
    if not item:
        raise NotFoundException("OrderItem", order_item_id)

    item.status = OrderItemStatus.CANCELLED
    item.updated_by = current_user.id
    order.updated_by = current_user.id
    record_audit_log(
        db,
        entity_type="OrderItem",
        entity_id=item.id,
        action="CANCEL",
        actor_id=current_user.id,
    )
    db.commit()
    db.refresh(order)
    return _to_order_response(order)


@router.patch("/{order_id}/status", response_model=OrderResponse, summary="Update order status or cancel order")
def update_order_status(
    order_id: int,
    payload: OrderStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN", "CASHIER", "WAITER")),
) -> OrderResponse:
    order = (
        db.query(Order)
        .options(joinedload(Order.table), joinedload(Order.items))
        .filter(Order.id == order_id)
        .first()
    )
    if not order:
        raise NotFoundException("Order", order_id)

    if order.status == OrderStatus.CANCELLED:
        raise BadRequestException("Order is already cancelled")

    if payload.status == OrderStatus.CANCELLED:
        if order.status == OrderStatus.BILLED:
            raise BadRequestException("Cannot cancel an order that has already been billed; void the bill instead")
        order.cancelled_reason = payload.cancelled_reason or "Cancelled by staff"

    order.status = payload.status
    order.updated_by = current_user.id
    record_audit_log(
        db,
        entity_type="Order",
        entity_id=order.id,
        action="CANCEL" if payload.status == OrderStatus.CANCELLED else "UPDATE",
        actor_id=current_user.id,
        changes={"status": payload.status.value},
    )
    db.commit()
    db.refresh(order)
    return _to_order_response(order)
