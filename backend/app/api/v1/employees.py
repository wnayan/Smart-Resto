from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.core.security import hash_password
from app.models.auth import Employee, EmploymentStatus, Role, User
from app.models.salary import EmployeeSalary
from app.schemas.auth import (
    EmployeeAppAccessRequest,
    EmployeeCreate,
    EmployeeResponse,
    EmployeeUpdate,
)
from app.utils.audit import record_audit_log

router = APIRouter(prefix="/employees", tags=["Employee Management"])


def _to_employee_response(emp: Employee) -> EmployeeResponse:
    return EmployeeResponse(
        id=emp.id,
        employee_code=emp.employee_code,
        full_name=emp.full_name,
        phone=emp.phone,
        email=emp.email,
        role_id=emp.role_id,
        role_name=emp.role.name if emp.role else "",
        joining_date=emp.joining_date,
        employment_status=emp.employment_status,
        has_app_access=emp.has_app_access,
        is_active=emp.is_active,
        username=emp.user.username if emp.user else None,
        created_at=emp.created_at,
        updated_at=emp.updated_at,
    )


@router.get("", response_model=list[EmployeeResponse], summary="List all employees")
def list_employees(
    include_inactive: bool = Query(default=False),
    role_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("ADMIN")),
) -> list[EmployeeResponse]:
    q = db.query(Employee).options(joinedload(Employee.role), joinedload(Employee.user))
    if not include_inactive:
        q = q.filter(Employee.is_active.is_(True))
    if role_id is not None:
        q = q.filter(Employee.role_id == role_id)
    employees = q.order_by(Employee.id.desc()).all()
    return [_to_employee_response(e) for e in employees]


@router.get("/{employee_id}", response_model=EmployeeResponse, summary="Get employee details")
def get_employee(
    employee_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("ADMIN")),
) -> EmployeeResponse:
    emp = (
        db.query(Employee)
        .options(joinedload(Employee.role), joinedload(Employee.user))
        .filter(Employee.id == employee_id)
        .first()
    )
    if not emp:
        raise NotFoundException("Employee", employee_id)
    return _to_employee_response(emp)


@router.post(
    "",
    response_model=EmployeeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new employee (app access disabled by default)",
)
def create_employee(
    payload: EmployeeCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> EmployeeResponse:
    code = payload.employee_code.strip().upper()
    if db.query(Employee).filter(Employee.employee_code == code).first():
        raise ConflictException(f"Employee code '{code}' already exists")

    role = db.query(Role).filter(Role.id == payload.role_id, Role.is_active.is_(True)).first()
    if not role:
        raise BadRequestException("Assigned role does not exist or is inactive")

    emp = Employee(
        employee_code=code,
        full_name=payload.full_name.strip(),
        phone=payload.phone,
        email=payload.email,
        role_id=role.id,
        joining_date=payload.joining_date,
        employment_status=payload.employment_status,
        has_app_access=False,  # Must be explicitly granted by Admin
        is_active=True,
        created_by=admin.id,
        updated_by=admin.id,
    )
    db.add(emp)
    db.flush()

    if payload.initial_monthly_salary is not None:
        salary = EmployeeSalary(
            employee_id=emp.id,
            monthly_salary=payload.initial_monthly_salary,
            effective_date=payload.joining_date,
            notes="Initial salary on employee creation",
            created_by=admin.id,
            updated_by=admin.id,
        )
        db.add(salary)

    record_audit_log(
        db,
        entity_type="Employee",
        entity_id=emp.id,
        action="CREATE",
        actor_id=admin.id,
        changes={"employee_code": code, "role": role.name},
    )
    db.commit()
    db.refresh(emp)
    return _to_employee_response(emp)


@router.patch("/{employee_id}", response_model=EmployeeResponse, summary="Update employee details")
def update_employee(
    employee_id: int,
    payload: EmployeeUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> EmployeeResponse:
    emp = (
        db.query(Employee)
        .options(joinedload(Employee.role), joinedload(Employee.user))
        .filter(Employee.id == employee_id)
        .first()
    )
    if not emp:
        raise NotFoundException("Employee", employee_id)

    if payload.full_name is not None:
        emp.full_name = payload.full_name.strip()
    if payload.phone is not None:
        emp.phone = payload.phone
    if payload.email is not None:
        emp.email = payload.email
    if payload.joining_date is not None:
        emp.joining_date = payload.joining_date
    if payload.employment_status is not None:
        emp.employment_status = payload.employment_status
    if payload.role_id is not None:
        role = db.query(Role).filter(Role.id == payload.role_id, Role.is_active.is_(True)).first()
        if not role:
            raise BadRequestException("Assigned role does not exist or is inactive")
        emp.role_id = role.id
        if emp.user:
            emp.user.role_id = role.id
            emp.user.token_version += 1

    emp.updated_by = admin.id
    record_audit_log(db, entity_type="Employee", entity_id=emp.id, action="UPDATE", actor_id=admin.id)
    db.commit()
    db.refresh(emp)
    return _to_employee_response(emp)


@router.patch(
    "/{employee_id}/status",
    response_model=EmployeeResponse,
    summary="Deactivate or reactivate an employee (soft delete)",
)
def set_employee_status(
    employee_id: int,
    is_active: bool = Query(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> EmployeeResponse:
    emp = (
        db.query(Employee)
        .options(joinedload(Employee.role), joinedload(Employee.user))
        .filter(Employee.id == employee_id)
        .first()
    )
    if not emp:
        raise NotFoundException("Employee", employee_id)

    emp.is_active = is_active
    emp.employment_status = EmploymentStatus.ACTIVE if is_active else EmploymentStatus.INACTIVE
    if not is_active:
        emp.has_app_access = False
        if emp.user:
            emp.user.is_active = False
            emp.user.token_version += 1

    emp.updated_by = admin.id
    record_audit_log(
        db,
        entity_type="Employee",
        entity_id=emp.id,
        action="REACTIVATE" if is_active else "DEACTIVATE",
        actor_id=admin.id,
    )
    db.commit()
    db.refresh(emp)
    return _to_employee_response(emp)


@router.post(
    "/{employee_id}/app-access",
    response_model=EmployeeResponse,
    summary="Grant or revoke mobile/waiter application access for an employee",
)
def manage_employee_app_access(
    employee_id: int,
    payload: EmployeeAppAccessRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> EmployeeResponse:
    emp = (
        db.query(Employee)
        .options(joinedload(Employee.role), joinedload(Employee.user))
        .filter(Employee.id == employee_id)
        .first()
    )
    if not emp:
        raise NotFoundException("Employee", employee_id)

    if payload.grant_access:
        if not emp.is_active or emp.employment_status == EmploymentStatus.TERMINATED:
            raise BadRequestException("Cannot grant app access to an inactive or terminated employee")

        if emp.user is None:
            if not payload.username or not payload.password:
                raise BadRequestException(
                    "username and password are required when granting app access for the first time"
                )
            username = payload.username.strip()
            if db.query(User).filter(User.username == username).first():
                raise ConflictException(f"Username '{username}' is already taken")

            user = User(
                employee_id=emp.id,
                username=username,
                password_hash=hash_password(payload.password),
                role_id=emp.role_id,
                is_active=True,
                token_version=1,
                created_by=admin.id,
                updated_by=admin.id,
            )
            db.add(user)
        else:
            emp.user.is_active = True
            if payload.password:
                emp.user.password_hash = hash_password(payload.password)
                emp.user.token_version += 1
            emp.user.updated_by = admin.id

        emp.has_app_access = True
        action = "ACCESS_GRANT"
    else:
        emp.has_app_access = False
        if emp.user is not None:
            emp.user.is_active = False
            emp.user.token_version += 1
            emp.user.updated_by = admin.id
        action = "ACCESS_REVOKE"

    emp.updated_by = admin.id
    record_audit_log(
        db,
        entity_type="Employee",
        entity_id=emp.id,
        action=action,
        actor_id=admin.id,
        changes={"has_app_access": emp.has_app_access},
    )
    db.commit()
    db.refresh(emp)
    return _to_employee_response(emp)
