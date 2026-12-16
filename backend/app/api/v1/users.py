from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.core.security import hash_password
from app.models.auth import Role, User
from app.schemas.auth import RoleCreate, RoleResponse, RoleUpdate, UserCreate, UserResponse
from app.utils.audit import record_audit_log

router = APIRouter(tags=["Users and Roles"])


@router.get("/roles", response_model=list[RoleResponse], summary="List all roles")
def list_roles(
    include_inactive: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("ADMIN")),
) -> list[Role]:
    q = db.query(Role)
    if not include_inactive:
        q = q.filter(Role.is_active.is_(True))
    return q.order_by(Role.id).all()


@router.post(
    "/roles",
    response_model=RoleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new role",
)
def create_role(
    payload: RoleCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> Role:
    name = payload.name.strip().upper()
    if db.query(Role).filter(Role.name == name).first():
        raise ConflictException(f"Role '{name}' already exists")

    role = Role(
        name=name,
        description=payload.description,
        is_active=True,
        created_by=admin.id,
        updated_by=admin.id,
    )
    db.add(role)
    db.flush()
    record_audit_log(db, entity_type="Role", entity_id=role.id, action="CREATE", actor_id=admin.id)
    db.commit()
    db.refresh(role)
    return role


@router.patch("/roles/{role_id}", response_model=RoleResponse, summary="Update a role")
def update_role(
    role_id: int,
    payload: RoleUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> Role:
    role = db.query(Role).filter(Role.id == role_id).first()
    if not role:
        raise NotFoundException("Role", role_id)

    if payload.name is not None:
        name = payload.name.strip().upper()
        existing = db.query(Role).filter(Role.name == name, Role.id != role_id).first()
        if existing:
            raise ConflictException(f"Role '{name}' already exists")
        role.name = name
    if payload.description is not None:
        role.description = payload.description

    role.updated_by = admin.id
    record_audit_log(db, entity_type="Role", entity_id=role.id, action="UPDATE", actor_id=admin.id)
    db.commit()
    db.refresh(role)
    return role


@router.patch("/roles/{role_id}/status", response_model=RoleResponse, summary="Activate or deactivate a role")
def set_role_status(
    role_id: int,
    is_active: bool = Query(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> Role:
    role = db.query(Role).filter(Role.id == role_id).first()
    if not role:
        raise NotFoundException("Role", role_id)
    if role.name == "ADMIN" and not is_active:
        raise BadRequestException("Cannot deactivate the core ADMIN role")

    role.is_active = is_active
    role.updated_by = admin.id
    record_audit_log(
        db,
        entity_type="Role",
        entity_id=role.id,
        action="REACTIVATE" if is_active else "DEACTIVATE",
        actor_id=admin.id,
    )
    db.commit()
    db.refresh(role)
    return role


@router.get("/users", response_model=list[UserResponse], summary="List all system users")
def list_users(
    include_inactive: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("ADMIN")),
) -> list[UserResponse]:
    q = db.query(User).options(joinedload(User.role))
    if not include_inactive:
        q = q.filter(User.is_active.is_(True))
    users = q.order_by(User.id).all()
    return [
        UserResponse(
            id=u.id,
            username=u.username,
            role_id=u.role_id,
            role_name=u.role.name if u.role else "",
            employee_id=u.employee_id,
            is_active=u.is_active,
            last_login_at=u.last_login_at,
            created_at=u.created_at,
        )
        for u in users
    ]


@router.post(
    "/users",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a standalone system user (e.g. Admin or Cashier)",
)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> UserResponse:
    username = payload.username.strip()
    if db.query(User).filter(User.username == username).first():
        raise ConflictException(f"Username '{username}' is already taken")

    role = db.query(Role).filter(Role.id == payload.role_id, Role.is_active.is_(True)).first()
    if not role:
        raise BadRequestException("Specified role does not exist or is inactive")

    user = User(
        username=username,
        password_hash=hash_password(payload.password),
        role_id=role.id,
        employee_id=payload.employee_id,
        is_active=True,
        created_by=admin.id,
        updated_by=admin.id,
    )
    db.add(user)
    db.flush()
    record_audit_log(db, entity_type="User", entity_id=user.id, action="CREATE", actor_id=admin.id)
    db.commit()
    db.refresh(user)
    return UserResponse(
        id=user.id,
        username=user.username,
        role_id=user.role_id,
        role_name=role.name,
        employee_id=user.employee_id,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


@router.patch("/users/{user_id}/status", response_model=UserResponse, summary="Activate or deactivate a user")
def set_user_status(
    user_id: int,
    is_active: bool = Query(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> UserResponse:
    user = db.query(User).options(joinedload(User.role)).filter(User.id == user_id).first()
    if not user:
        raise NotFoundException("User", user_id)
    if user.id == admin.id and not is_active:
        raise BadRequestException("You cannot deactivate your own active admin account")

    user.is_active = is_active
    if not is_active:
        user.token_version += 1
    user.updated_by = admin.id
    record_audit_log(
        db,
        entity_type="User",
        entity_id=user.id,
        action="REACTIVATE" if is_active else "DEACTIVATE",
        actor_id=admin.id,
    )
    db.commit()
    db.refresh(user)
    return UserResponse(
        id=user.id,
        username=user.username,
        role_id=user.role_id,
        role_name=user.role.name if user.role else "",
        employee_id=user.employee_id,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )
