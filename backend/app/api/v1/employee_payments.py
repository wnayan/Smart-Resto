from decimal import Decimal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.core.exceptions import BadRequestException, NotFoundException
from app.models.auth import Employee, User
from app.models.order import TransactionStatus
from app.models.salary import EmployeePayment
from app.schemas.salary import (
    EmployeePaymentCreate,
    EmployeePaymentResponse,
    MonthlySalarySummaryResponse,
)
from app.schemas.transactions import VoidRequest
from app.services.salary_service import compute_monthly_salary_summary
from app.utils.audit import record_audit_log

router = APIRouter(prefix="/employee-payments", tags=["Employee Payments"])


@router.get(
    "",
    response_model=list[EmployeePaymentResponse],
    summary="List employee payments with optional filters",
)
def list_employee_payments(
    employee_id: int | None = Query(default=None),
    year: int | None = Query(default=None, ge=2000, le=2100),
    month: int | None = Query(default=None, ge=1, le=12),
    include_void: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("ADMIN")),
) -> list[EmployeePayment]:
    q = db.query(EmployeePayment)
    if employee_id is not None:
        q = q.filter(EmployeePayment.employee_id == employee_id)
    if year is not None:
        q = q.filter(EmployeePayment.payment_year == year)
    if month is not None:
        q = q.filter(EmployeePayment.payment_month == month)
    if not include_void:
        q = q.filter(EmployeePayment.status == TransactionStatus.COMPLETED)
    return q.order_by(EmployeePayment.payment_date.desc(), EmployeePayment.id.desc()).all()


@router.get(
    "/summary",
    response_model=MonthlySalarySummaryResponse,
    summary="Get monthly salary & advance-adjusted payment summary for an employee",
)
def get_monthly_summary(
    employee_id: int = Query(...),
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("ADMIN")),
) -> MonthlySalarySummaryResponse:
    return compute_monthly_salary_summary(db, employee_id, year, month)


@router.post(
    "",
    response_model=EmployeePaymentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record an employee salary or advance payment (supports multiple payments per month)",
)
def create_employee_payment(
    payload: EmployeePaymentCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> EmployeePayment:
    emp = db.query(Employee).filter(Employee.id == payload.employee_id).first()
    if not emp:
        raise NotFoundException("Employee", payload.employee_id)

    summary_before = compute_monthly_salary_summary(
        db, payload.employee_id, payload.payment_year, payload.payment_month
    )
    remaining_before = summary_before.remaining_amount

    regular_portion = min(payload.amount_paid, remaining_before).quantize(Decimal("0.01"))
    advance_portion = (payload.amount_paid - regular_portion).quantize(Decimal("0.01"))

    payment = EmployeePayment(
        employee_id=emp.id,
        payment_year=payload.payment_year,
        payment_month=payload.payment_month,
        payment_date=payload.payment_date,
        amount_paid=payload.amount_paid.quantize(Decimal("0.01")),
        regular_portion=regular_portion,
        advance_portion=advance_portion,
        payment_method=payload.payment_method,
        reference_number=payload.reference_number,
        notes=payload.notes,
        status=TransactionStatus.COMPLETED,
        created_by=admin.id,
        updated_by=admin.id,
    )
    db.add(payment)
    db.flush()
    record_audit_log(
        db,
        entity_type="EmployeePayment",
        entity_id=payment.id,
        action="PAYMENT",
        actor_id=admin.id,
        changes={
            "employee_id": emp.id,
            "year": payload.payment_year,
            "month": payload.payment_month,
            "amount_paid": str(payment.amount_paid),
            "regular_portion": str(regular_portion),
            "advance_portion": str(advance_portion),
        },
    )
    db.commit()
    db.refresh(payment)
    return payment


@router.post(
    "/{payment_id}/void",
    response_model=EmployeePaymentResponse,
    summary="Void an erroneous employee payment (no hard delete)",
)
def void_employee_payment(
    payment_id: int,
    payload: VoidRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> EmployeePayment:
    payment = db.query(EmployeePayment).filter(EmployeePayment.id == payment_id).first()
    if not payment:
        raise NotFoundException("EmployeePayment", payment_id)
    if payment.status == TransactionStatus.VOID:
        raise BadRequestException("Employee payment is already voided")

    payment.status = TransactionStatus.VOID
    payment.void_reason = payload.reason
    payment.updated_by = admin.id
    record_audit_log(
        db,
        entity_type="EmployeePayment",
        entity_id=payment.id,
        action="VOID",
        actor_id=admin.id,
        changes={"reason": payload.reason},
    )
    db.commit()
    db.refresh(payment)
    return payment
