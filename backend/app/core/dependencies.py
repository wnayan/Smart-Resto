from collections.abc import Callable

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.exceptions import ForbiddenException, UnauthorizedException
from app.core.security import decode_access_token
from app.models.auth import EmploymentStatus, User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Validate JWT Bearer token and enforce live user, employee, and app-access status."""
    if credentials is None or not credentials.credentials:
        raise UnauthorizedException("Missing Bearer authentication token")

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
        token_version = int(payload.get("tv", -1))
    except (jwt.PyJWTError, KeyError, ValueError, TypeError) as exc:
        raise UnauthorizedException("Invalid or expired authentication token") from exc

    user = (
        db.query(User)
        .options(joinedload(User.role), joinedload(User.employee))
        .filter(User.id == user_id)
        .first()
    )
    if not user or not user.is_active:
        raise UnauthorizedException("User account is inactive or does not exist")

    if not user.role or not user.role.is_active:
        raise ForbiddenException("Assigned role is inactive")

    if user.token_version != token_version:
        raise UnauthorizedException("Session has been revoked; please log in again")

    if user.employee is not None:
        if not user.employee.is_active or user.employee.employment_status == EmploymentStatus.TERMINATED:
            raise ForbiddenException("Employee account is deactivated or terminated")
        if not user.employee.has_app_access:
            raise ForbiddenException("Application access has been revoked for this employee")

    return user


def require_roles(*allowed_roles: str) -> Callable[[User], User]:
    """Dependency factory enforcing that the authenticated user holds one of the allowed roles."""
    normalized = {r.upper() for r in allowed_roles}

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        role_name = current_user.role.name.upper() if current_user.role else ""
        if role_name not in normalized:
            raise ForbiddenException(
                f"Role '{role_name}' is not authorized for this operation"
            )
        return current_user

    return _checker
