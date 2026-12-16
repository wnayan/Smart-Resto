from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.exceptions import BadRequestException, ForbiddenException, UnauthorizedException
from app.core.security import create_access_token, hash_password, verify_password
from app.models.auth import EmploymentStatus, User
from app.schemas.auth import (
    ChangePasswordRequest,
    CurrentUserResponse,
    LoginRequest,
    TokenResponse,
)
from app.utils.audit import record_audit_log

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Authenticate user and issue JWT Bearer token",
)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Authenticate Admin, Cashier, or authorized Waiter and return a JWT access token."""
    user = (
        db.query(User)
        .options(joinedload(User.role), joinedload(User.employee))
        .filter(User.username == payload.username.strip())
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        raise UnauthorizedException("Invalid username or password")

    if not user.is_active:
        raise ForbiddenException("User account is deactivated")
    if not user.role or not user.role.is_active:
        raise ForbiddenException("Assigned role is inactive")

    if user.employee is not None:
        if not user.employee.is_active or user.employee.employment_status == EmploymentStatus.TERMINATED:
            raise ForbiddenException("Employee account is deactivated or terminated")
        if not user.employee.has_app_access:
            raise ForbiddenException(
                "Application access is not enabled for this employee. Contact an administrator."
            )

    user.last_login_at = datetime.now(timezone.utc)
    record_audit_log(
        db,
        entity_type="User",
        entity_id=user.id,
        action="LOGIN",
        actor_id=user.id,
        changes={"username": user.username, "role": user.role.name},
    )
    db.commit()

    settings = get_settings()
    token = create_access_token(
        subject=user.id,
        extra_claims={
            "role": user.role.name,
            "tv": user.token_version,
            "emp_id": user.employee_id,
        },
    )
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user_id=user.id,
        username=user.username,
        role=user.role.name,
        employee_id=user.employee_id,
    )


@router.get(
    "/me",
    response_model=CurrentUserResponse,
    summary="Get current authenticated user profile",
)
def get_me(current_user: User = Depends(get_current_user)) -> CurrentUserResponse:
    return CurrentUserResponse(
        id=current_user.id,
        username=current_user.username,
        role=current_user.role.name,
        employee_id=current_user.employee_id,
        is_active=current_user.is_active,
        last_login_at=current_user.last_login_at,
    )


@router.post(
    "/change-password",
    status_code=status.HTTP_200_OK,
    summary="Change password for the currently authenticated user",
)
def change_password(
    payload: ChangePasswordRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    if not verify_password(payload.current_password, current_user.password_hash):
        raise BadRequestException("Current password is incorrect")

    current_user.password_hash = hash_password(payload.new_password)
    current_user.token_version += 1
    current_user.updated_by = current_user.id
    record_audit_log(
        db,
        entity_type="User",
        entity_id=current_user.id,
        action="PASSWORD_CHANGE",
        actor_id=current_user.id,
    )
    db.commit()
    return {"message": "Password updated successfully. Please log in again with your new password."}
