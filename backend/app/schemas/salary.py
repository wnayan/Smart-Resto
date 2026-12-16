from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.order import PaymentMethod, TransactionStatus


class SalaryCreate(BaseModel):
    monthly_salary: Decimal = Field(..., ge=0)
    effective_date: date
    notes: str | None = None


class SalaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: int
    monthly_salary: Decimal
    effective_date: date
    notes: str | None
    created_at: datetime


class EmployeePaymentCreate(BaseModel):
    employee_id: int
    payment_year: int = Field(..., ge=2000, le=2100)
    payment_month: int = Field(..., ge=1, le=12)
    payment_date: date
    amount_paid: Decimal = Field(..., gt=0)
    payment_method: PaymentMethod = PaymentMethod.CASH
    reference_number: str | None = Field(default=None, max_length=100)
    notes: str | None = None


class EmployeePaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: int
    payment_year: int
    payment_month: int
    payment_date: date
    amount_paid: Decimal
    regular_portion: Decimal
    advance_portion: Decimal
    payment_method: PaymentMethod
    reference_number: str | None
    notes: str | None
    status: TransactionStatus
    void_reason: str | None
    created_at: datetime


class MonthlySalarySummaryResponse(BaseModel):
    employee_id: int
    employee_code: str
    employee_name: str
    year: int
    month: int
    monthly_salary: Decimal
    adjusted_from_previous_months: Decimal
    total_paid: Decimal
    remaining_amount: Decimal
    extra_payment_or_advance: Decimal
    advance_carry_forward: Decimal
    final_outstanding_balance: Decimal
    payments: list[EmployeePaymentResponse]
