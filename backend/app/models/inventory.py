import enum
from datetime import date
from decimal import Decimal

from sqlalchemy import Date, Enum, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.mixins import AuditMixin, SoftDeleteMixin


class PurchaseStatus(str, enum.Enum):
    RECORDED = "RECORDED"
    VOID = "VOID"


class InventoryCategory(Base, AuditMixin, SoftDeleteMixin):
    """Inventory expenditure category master record."""

    __tablename__ = "inventory_categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    purchases: Mapped[list["InventoryPurchase"]] = relationship("InventoryPurchase", back_populates="category")


class InventoryPurchase(Base, AuditMixin):
    """Inventory purchase / expenditure entry."""

    __tablename__ = "inventory_purchases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("inventory_categories.id"), nullable=False, index=True)
    item_name: Mapped[str] = mapped_column(String(150), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    unit: Mapped[str] = mapped_column(String(30), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    total_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    supplier_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    purchase_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[PurchaseStatus] = mapped_column(
        Enum(PurchaseStatus, native_enum=False, length=20),
        default=PurchaseStatus.RECORDED,
        nullable=False,
        index=True,
    )
    void_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    category: Mapped["InventoryCategory"] = relationship("InventoryCategory", back_populates="purchases")
