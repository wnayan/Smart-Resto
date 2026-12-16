import enum
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.mixins import AuditMixin, SoftDeleteMixin


class EmploymentStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    ON_LEAVE = "ON_LEAVE"
    TERMINATED = "TERMINATED"


class Role(Base, AuditMixin, SoftDeleteMixin):
    """System roles (e.g., ADMIN, CASHIER, WAITER)."""

    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    employees: Mapped[list["Employee"]] = relationship("Employee", back_populates="role")
    users: Mapped[list["User"]] = relationship("User", back_populates="role")


class Employee(Base, AuditMixin, SoftDeleteMixin):
    """Restaurant employee master record with explicit app access flag."""

    __tablename__ = "employees"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    employee_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    email: Mapped[str | None] = mapped_column(String(150), nullable=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"), nullable=False, index=True)
    joining_date: Mapped[date] = mapped_column(Date, nullable=False)
    employment_status: Mapped[EmploymentStatus] = mapped_column(
        Enum(EmploymentStatus, native_enum=False, length=20),
        default=EmploymentStatus.ACTIVE,
        nullable=False,
    )
    # Waiter / mobile app access is NEVER granted automatically on employee creation.
    has_app_access: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    role: Mapped["Role"] = relationship("Role", back_populates="employees")
    user: Mapped["User | None"] = relationship("User", back_populates="employee", uselist=False)
    salaries: Mapped[list["EmployeeSalary"]] = relationship(
        "EmployeeSalary", back_populates="employee", order_by="EmployeeSalary.effective_date.desc()"
    )
    payments: Mapped[list["EmployeePayment"]] = relationship("EmployeePayment", back_populates="employee")


class User(Base, AuditMixin, SoftDeleteMixin):
    """Authentication account linked optionally to an Employee."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    employee_id: Mapped[int | None] = mapped_column(
        ForeignKey("employees.id"), unique=True, nullable=True, index=True
    )
    username: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"), nullable=False, index=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    token_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    role: Mapped["Role"] = relationship("Role", back_populates="users")
    employee: Mapped["Employee | None"] = relationship("Employee", back_populates="user")
