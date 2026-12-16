from datetime import datetime, timezone
from decimal import Decimal
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session, joinedload

from app.api.v1.orders import _build_order_items, _generate_order_number, _validate_and_prepare_items
from app.core.database import get_db
from app.core.dependencies import require_roles
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.models.auth import User
from app.models.order import (
    Bill,
    BillPayment,
    BillPaymentStatus,
    Order,
    OrderItemStatus,
    OrderStatus,
    TransactionStatus,
)
from app.models.restaurant import RestaurantTable
from app.schemas.transactions import (
    BillAddItemsRequest,
    BillCreate,
    BillPaymentCreate,
    BillPaymentResponse,
    BillResponse,
    DirectBillCreate,
    VoidRequest,
)
from app.utils.audit import record_audit_log

router = APIRouter(prefix="/billing", tags=["Billing and Payments"])


def _generate_bill_number() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    suffix = uuid.uuid4().hex[:5].upper()
    return f"BILL-{stamp}-{suffix}"


def _recalculate_bill_status(bill: Bill) -> Decimal:
    paid = sum(
        (p.amount for p in bill.payments if p.status == TransactionStatus.COMPLETED),
        Decimal("0.00"),
    )
    if bill.payment_status == BillPaymentStatus.VOID:
        return paid
    if paid >= bill.total_amount:
        bill.payment_status = BillPaymentStatus.PAID
    elif paid > Decimal("0.00"):
        bill.payment_status = BillPaymentStatus.PARTIAL
    else:
        bill.payment_status = BillPaymentStatus.UNPAID
    return paid


def _to_bill_response(bill: Bill) -> BillResponse:
    paid = sum(
        (p.amount for p in bill.payments if p.status == TransactionStatus.COMPLETED),
        Decimal("0.00"),
    )
    balance_due = max(Decimal("0.00"), bill.total_amount - paid)
    return BillResponse(
        id=bill.id,
        bill_number=bill.bill_number,
        order_id=bill.order_id,
        subtotal=bill.subtotal,
        tax_amount=bill.tax_amount,
        discount_amount=bill.discount_amount,
        total_amount=bill.total_amount,
        paid_amount=paid,
        balance_due=balance_due,
        payment_status=bill.payment_status,
        void_reason=bill.void_reason,
        payments=[
            BillPaymentResponse(
                id=p.id,
                bill_id=p.bill_id,
                amount=p.amount,
                payment_method=p.payment_method,
                reference_number=p.reference_number,
                status=p.status,
                paid_at=p.paid_at,
                void_reason=p.void_reason,
            )
            for p in bill.payments
        ],
        created_at=bill.created_at,
        updated_at=bill.updated_at,
    )


@router.get("/bills", response_model=list[BillResponse], summary="List all bills")
def list_bills(
    payment_status: BillPaymentStatus | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("ADMIN", "CASHIER")),
) -> list[BillResponse]:
    q = db.query(Bill).options(joinedload(Bill.payments))
    if payment_status is not None:
        q = q.filter(Bill.payment_status == payment_status)
    bills = q.order_by(Bill.id.desc()).all()
    return [_to_bill_response(b) for b in bills]


@router.get("/bills/{bill_id}", response_model=BillResponse, summary="Get bill details")
def get_bill(
    bill_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("ADMIN", "CASHIER")),
) -> BillResponse:
    bill = db.query(Bill).options(joinedload(Bill.payments)).filter(Bill.id == bill_id).first()
    if not bill:
        raise NotFoundException("Bill", bill_id)
    return _to_bill_response(bill)


@router.post(
    "/bills",
    response_model=BillResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate a bill from an order",
)
def create_bill(
    payload: BillCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN", "CASHIER")),
) -> BillResponse:
    order = (
        db.query(Order)
        .options(joinedload(Order.items), joinedload(Order.bill))
        .filter(Order.id == payload.order_id)
        .first()
    )
    if not order:
        raise NotFoundException("Order", payload.order_id)
    if order.status == OrderStatus.CANCELLED:
        raise BadRequestException("Cannot generate a bill for a cancelled order")
    if order.bill is not None and order.bill.payment_status != BillPaymentStatus.VOID:
        raise ConflictException(f"Order {order.order_number} already has an active bill")

    active_items = [i for i in order.items if i.status == OrderItemStatus.ACTIVE]
    if not active_items:
        raise BadRequestException("Order has no active items to bill")

    subtotal = sum((i.line_total for i in active_items), Decimal("0.00"))
    total_amount = (subtotal + payload.tax_amount - payload.discount_amount).quantize(Decimal("0.01"))
    if total_amount < Decimal("0.00"):
        raise BadRequestException("Discount cannot exceed subtotal plus tax")

    bill = Bill(
        bill_number=_generate_bill_number(),
        order_id=order.id,
        subtotal=subtotal,
        tax_amount=payload.tax_amount,
        discount_amount=payload.discount_amount,
        total_amount=total_amount,
        payment_status=BillPaymentStatus.UNPAID,
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    order.status = OrderStatus.BILLED
    order.updated_by = current_user.id

    db.add(bill)
    db.flush()
    record_audit_log(
        db,
        entity_type="Bill",
        entity_id=bill.id,
        action="CREATE",
        actor_id=current_user.id,
        changes={"order_id": order.id, "total_amount": str(total_amount)},
    )
    db.commit()
    db.refresh(bill)
    return _to_bill_response(bill)


@router.post(
    "/bills/direct",
    response_model=BillResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an order, generate a bill, and optionally record payment in one step",
)
def create_direct_bill(
    payload: DirectBillCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN", "CASHIER")),
) -> BillResponse:
    table = db.query(RestaurantTable).filter(RestaurantTable.id == payload.table_id).first()
    if not table:
        raise NotFoundException("RestaurantTable", payload.table_id)
    if not table.is_active:
        raise BadRequestException(
            f"Table '{table.table_number}' is deactivated and cannot accept new orders"
        )

    prepared = _validate_and_prepare_items(db, payload.items)
    subtotal = sum((line_total for _, _, line_total in prepared), Decimal("0.00"))
    total_amount = (subtotal + payload.tax_amount - payload.discount_amount).quantize(Decimal("0.01"))
    if total_amount < Decimal("0.00"):
        raise BadRequestException("Discount cannot exceed subtotal plus tax")

    if payload.payment_amount is not None:
        if payload.payment_method is None:
            raise BadRequestException("payment_method is required when payment_amount is provided")
        if payload.payment_amount > total_amount:
            raise BadRequestException(
                f"Payment amount ({payload.payment_amount}) exceeds total bill amount ({total_amount})"
            )

    order = Order(
        order_number=_generate_order_number(),
        table_id=table.id,
        waiter_id=current_user.employee_id,
        status=OrderStatus.BILLED,
        notes=payload.notes,
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(order)
    db.flush()
    _build_order_items(db, order.id, payload.items, current_user.id)

    bill = Bill(
        bill_number=_generate_bill_number(),
        order_id=order.id,
        subtotal=subtotal,
        tax_amount=payload.tax_amount,
        discount_amount=payload.discount_amount,
        total_amount=total_amount,
        payment_status=BillPaymentStatus.UNPAID,
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(bill)
    db.flush()

    if payload.payment_amount is not None and payload.payment_method is not None:
        payment = BillPayment(
            bill_id=bill.id,
            amount=payload.payment_amount.quantize(Decimal("0.01")),
            payment_method=payload.payment_method,
            reference_number=payload.reference_number,
            status=TransactionStatus.COMPLETED,
            created_by=current_user.id,
            updated_by=current_user.id,
        )
        db.add(payment)
        db.flush()
        db.refresh(bill)
        _recalculate_bill_status(bill)

    record_audit_log(
        db,
        entity_type="Bill",
        entity_id=bill.id,
        action="CREATE",
        actor_id=current_user.id,
        changes={
            "direct_order_id": order.id,
            "table_id": table.id,
            "total_amount": str(total_amount),
        },
    )
    db.commit()
    db.refresh(bill)
    return _to_bill_response(bill)


@router.post(
    "/bills/{bill_id}/add-items",
    response_model=BillResponse,
    summary="Add extra order items directly to an unpaid/partial bill",
)
def add_items_to_bill(
    bill_id: int,
    payload: BillAddItemsRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN", "CASHIER")),
) -> BillResponse:
    bill = (
        db.query(Bill)
        .options(
            joinedload(Bill.payments),
            joinedload(Bill.order).joinedload(Order.items),
        )
        .filter(Bill.id == bill_id)
        .first()
    )
    if not bill:
        raise NotFoundException("Bill", bill_id)
    if bill.payment_status == BillPaymentStatus.VOID:
        raise BadRequestException("Cannot add items to a voided bill")
    if bill.payment_status == BillPaymentStatus.PAID:
        raise BadRequestException("Cannot add items to an already paid bill")

    _build_order_items(db, bill.order_id, payload.items, current_user.id)
    db.flush()
    db.refresh(bill.order)

    active_items = [i for i in bill.order.items if i.status == OrderItemStatus.ACTIVE]
    bill.subtotal = sum((i.line_total for i in active_items), Decimal("0.00"))
    bill.total_amount = (bill.subtotal + bill.tax_amount - bill.discount_amount).quantize(Decimal("0.01"))
    bill.updated_by = current_user.id
    _recalculate_bill_status(bill)

    record_audit_log(
        db,
        entity_type="Bill",
        entity_id=bill.id,
        action="UPDATE",
        actor_id=current_user.id,
        changes={"added_items": len(payload.items), "new_total": str(bill.total_amount)},
    )
    db.commit()
    db.refresh(bill)
    return _to_bill_response(bill)


@router.post(
    "/bills/{bill_id}/payments",
    response_model=BillResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record a payment against a bill",
)
def record_bill_payment(
    bill_id: int,
    payload: BillPaymentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN", "CASHIER")),
) -> BillResponse:
    bill = db.query(Bill).options(joinedload(Bill.payments)).filter(Bill.id == bill_id).first()
    if not bill:
        raise NotFoundException("Bill", bill_id)
    if bill.payment_status == BillPaymentStatus.VOID:
        raise BadRequestException("Cannot accept payment on a voided bill")
    if bill.payment_status == BillPaymentStatus.PAID:
        raise BadRequestException("Bill is already fully paid")

    paid_so_far = sum(
        (p.amount for p in bill.payments if p.status == TransactionStatus.COMPLETED),
        Decimal("0.00"),
    )
    remaining = bill.total_amount - paid_so_far
    if payload.amount > remaining:
        raise BadRequestException(
            f"Payment amount ({payload.amount}) exceeds remaining bill balance ({remaining})"
        )

    payment = BillPayment(
        bill_id=bill.id,
        amount=payload.amount,
        payment_method=payload.payment_method,
        reference_number=payload.reference_number,
        status=TransactionStatus.COMPLETED,
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(payment)
    db.flush()
    db.refresh(bill)
    _recalculate_bill_status(bill)
    bill.updated_by = current_user.id

    record_audit_log(
        db,
        entity_type="BillPayment",
        entity_id=payment.id,
        action="PAYMENT",
        actor_id=current_user.id,
        changes={"bill_id": bill.id, "amount": str(payload.amount)},
    )
    db.commit()
    db.refresh(bill)
    return _to_bill_response(bill)


@router.post("/bills/{bill_id}/void", response_model=BillResponse, summary="Void a bill (no hard delete)")
def void_bill(
    bill_id: int,
    payload: VoidRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> BillResponse:
    bill = db.query(Bill).options(joinedload(Bill.payments)).filter(Bill.id == bill_id).first()
    if not bill:
        raise NotFoundException("Bill", bill_id)
    if bill.payment_status == BillPaymentStatus.VOID:
        raise BadRequestException("Bill is already voided")

    bill.payment_status = BillPaymentStatus.VOID
    bill.void_reason = payload.reason
    bill.updated_by = admin.id
    for p in bill.payments:
        if p.status == TransactionStatus.COMPLETED:
            p.status = TransactionStatus.VOID
            p.void_reason = f"Parent bill voided: {payload.reason}"
            p.updated_by = admin.id

    record_audit_log(
        db,
        entity_type="Bill",
        entity_id=bill.id,
        action="VOID",
        actor_id=admin.id,
        changes={"reason": payload.reason},
    )
    db.commit()
    db.refresh(bill)
    return _to_bill_response(bill)


@router.post(
    "/bills/{bill_id}/payments/{payment_id}/void",
    response_model=BillResponse,
    summary="Void an individual bill payment (no hard delete)",
)
def void_bill_payment(
    bill_id: int,
    payment_id: int,
    payload: VoidRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> BillResponse:
    bill = db.query(Bill).options(joinedload(Bill.payments)).filter(Bill.id == bill_id).first()
    if not bill:
        raise NotFoundException("Bill", bill_id)
    payment = next((p for p in bill.payments if p.id == payment_id), None)
    if not payment:
        raise NotFoundException("BillPayment", payment_id)
    if payment.status == TransactionStatus.VOID:
        raise BadRequestException("Payment is already voided")

    payment.status = TransactionStatus.VOID
    payment.void_reason = payload.reason
    payment.updated_by = admin.id
    _recalculate_bill_status(bill)
    bill.updated_by = admin.id

    record_audit_log(
        db,
        entity_type="BillPayment",
        entity_id=payment.id,
        action="VOID",
        actor_id=admin.id,
        changes={"reason": payload.reason},
    )
    db.commit()
    db.refresh(bill)
    return _to_bill_response(bill)
