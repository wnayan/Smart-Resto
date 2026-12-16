import calendar
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundException
from app.models.auth import Employee
from app.models.order import TransactionStatus
from app.models.salary import EmployeePayment, EmployeeSalary
from app.schemas.salary import MonthlySalarySummaryResponse


def _next_month(year: int, month: int) -> tuple[int, int]:
    if month == 12:
        return year + 1, 1
    return year, month + 1


def get_effective_salary_for_month(
    salaries: list[EmployeeSalary],
    year: int,
    month: int,
) -> Decimal:
    """Resolve the effective monthly salary for (year, month) from immutable salary history."""
    last_day = calendar.monthrange(year, month)[1]
    month_end = date(year, month, last_day)
    applicable = [s for s in salaries if s.effective_date <= month_end]
    if not applicable:
        return Decimal("0.00")
    applicable.sort(key=lambda s: (s.effective_date, s.id), reverse=True)
    return Decimal(applicable[0].monthly_salary).quantize(Decimal("0.01"))


def compute_monthly_salary_summary(
    db: Session,
    employee_id: int,
    year: int,
    month: int,
) -> MonthlySalarySummaryResponse:
    """Compute deterministic monthly salary, advance adjustments, and outstanding balance."""
    emp = db.query(Employee).filter(Employee.id == employee_id).first()
    if not emp:
        raise NotFoundException("Employee", employee_id)

    salaries = (
        db.query(EmployeeSalary)
        .filter(EmployeeSalary.employee_id == employee_id)
        .order_by(EmployeeSalary.effective_date.asc(), EmployeeSalary.id.asc())
        .all()
    )
    all_payments = (
        db.query(EmployeePayment)
        .filter(EmployeePayment.employee_id == employee_id)
        .order_by(EmployeePayment.payment_date.asc(), EmployeePayment.id.asc())
        .all()
    )

    completed_by_ym: dict[tuple[int, int], Decimal] = {}
    target_payments: list[EmployeePayment] = []
    for p in all_payments:
        if p.payment_year == year and p.payment_month == month:
            target_payments.append(p)
        if p.status == TransactionStatus.COMPLETED:
            ym = (p.payment_year, p.payment_month)
            completed_by_ym[ym] = completed_by_ym.get(ym, Decimal("0.00")) + Decimal(p.amount_paid)

    # Determine earliest month to start carry-forward ledger
    candidate_starts: list[tuple[int, int]] = [(emp.joining_date.year, emp.joining_date.month)]
    if salaries:
        candidate_starts.append((salaries[0].effective_date.year, salaries[0].effective_date.month))
    if completed_by_ym:
        candidate_starts.append(min(completed_by_ym.keys()))
    start_ym = min(candidate_starts)
    target_ym = (year, month)

    if start_ym > target_ym:
        start_ym = target_ym

    carried_advance = Decimal("0.00")
    cur_y, cur_m = start_ym

    monthly_salary = Decimal("0.00")
    adjusted_from_prev = Decimal("0.00")
    total_paid = Decimal("0.00")
    remaining_amount = Decimal("0.00")
    extra_payment = Decimal("0.00")

    while (cur_y, cur_m) <= target_ym:
        monthly_salary = get_effective_salary_for_month(salaries, cur_y, cur_m)
        adjusted_from_prev = min(monthly_salary, carried_advance)
        net_payable = monthly_salary - adjusted_from_prev
        unabsorbed_prev_advance = carried_advance - adjusted_from_prev

        total_paid = completed_by_ym.get((cur_y, cur_m), Decimal("0.00")).quantize(Decimal("0.01"))
        remaining_amount = max(Decimal("0.00"), net_payable - total_paid)
        extra_payment = max(Decimal("0.00"), total_paid - net_payable)
        carried_advance = unabsorbed_prev_advance + extra_payment

        if (cur_y, cur_m) == target_ym:
            break
        cur_y, cur_m = _next_month(cur_y, cur_m)

    final_outstanding_balance = (remaining_amount - carried_advance).quantize(Decimal("0.01"))

    return MonthlySalarySummaryResponse(
        employee_id=emp.id,
        employee_code=emp.employee_code,
        employee_name=emp.full_name,
        year=year,
        month=month,
        monthly_salary=monthly_salary.quantize(Decimal("0.01")),
        adjusted_from_previous_months=adjusted_from_prev.quantize(Decimal("0.01")),
        total_paid=total_paid.quantize(Decimal("0.01")),
        remaining_amount=remaining_amount.quantize(Decimal("0.01")),
        extra_payment_or_advance=extra_payment.quantize(Decimal("0.01")),
        advance_carry_forward=carried_advance.quantize(Decimal("0.01")),
        final_outstanding_balance=final_outstanding_balance,
        payments=target_payments,  # type: ignore[arg-type]
    )
