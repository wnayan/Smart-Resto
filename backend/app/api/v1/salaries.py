from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.core.exceptions import NotFoundException
from app.models.auth import Employee, User
from app.models.salary import EmployeeSalary
from app.schemas.salary import SalaryCreate, SalaryResponse
from app.utils.audit import record_audit_log

router = APIRouter(prefix="/employee-salaries", tags=["Employee Salary"])


@router.get(
    "/{employee_id}",
    response_model=list[SalaryResponse],
    summary="View immutable salary revision history for an employee",
)
def get_salary_history(
    employee_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("ADMIN")),
) -> list[EmployeeSalary]:
    emp = db.query(Employee).filter(Employee.id == employee_id).first()
    if not emp:
        raise NotFoundException("Employee", employee_id)

    return (
        db.query(EmployeeSalary)
        .filter(EmployeeSalary.employee_id == employee_id)
        .order_by(EmployeeSalary.effective_date.desc(), EmployeeSalary.id.desc())
        .all()
    )


@router.post(
    "/{employee_id}",
    response_model=SalaryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Define initial salary or add a salary revision with effective date",
)
def add_salary_revision(
    employee_id: int,
    payload: SalaryCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> EmployeeSalary:
    emp = db.query(Employee).filter(Employee.id == employee_id).first()
    if not emp:
        raise NotFoundException("Employee", employee_id)

    salary = EmployeeSalary(
        employee_id=emp.id,
        monthly_salary=payload.monthly_salary,
        effective_date=payload.effective_date,
        notes=payload.notes,
        created_by=admin.id,
        updated_by=admin.id,
    )
    db.add(salary)
    db.flush()
    record_audit_log(
        db,
        entity_type="EmployeeSalary",
        entity_id=salary.id,
        action="SALARY_REVISE",
        actor_id=admin.id,
        changes={
            "employee_id": emp.id,
            "monthly_salary": str(payload.monthly_salary),
            "effective_date": str(payload.effective_date),
        },
    )
    db.commit()
    db.refresh(salary)
    return salary
