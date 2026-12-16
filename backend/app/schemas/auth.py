from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.auth import EmploymentStatus


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=80)
    password: str = Field(..., min_length=4, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user_id: int
    username: str
    role: str
    employee_id: int | None = None


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=4)
    new_password: str = Field(..., min_length=6, max_length=128)


class CurrentUserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    role: str
    employee_id: int | None = None
    is_active: bool
    last_login_at: datetime | None = None


class RoleCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=50)
    description: str | None = None


class RoleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=50)
    description: str | None = None


class RoleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=80)
    password: str = Field(..., min_length=6, max_length=128)
    role_id: int
    employee_id: int | None = None


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    role_id: int
    role_name: str
    employee_id: int | None
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime


class EmployeeCreate(BaseModel):
    employee_code: str = Field(..., min_length=2, max_length=32)
    full_name: str = Field(..., min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=30)
    email: EmailStr | None = None
    role_id: int
    joining_date: date
    employment_status: EmploymentStatus = EmploymentStatus.ACTIVE
    initial_monthly_salary: Decimal | None = Field(default=None, ge=0)


class EmployeeUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=30)
    email: EmailStr | None = None
    role_id: int | None = None
    joining_date: date | None = None
    employment_status: EmploymentStatus | None = None


class EmployeeAppAccessRequest(BaseModel):
    grant_access: bool
    username: str | None = Field(default=None, min_length=3, max_length=80)
    password: str | None = Field(default=None, min_length=6, max_length=128)


class EmployeeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_code: str
    full_name: str
    phone: str | None
    email: str | None
    role_id: int
    role_name: str
    joining_date: date
    employment_status: EmploymentStatus
    has_app_access: bool
    is_active: bool
    username: str | None = None
    created_at: datetime
    updated_at: datetime
