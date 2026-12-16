from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.inventory import PurchaseStatus
from app.models.order import (
    BillPaymentStatus,
    OrderItemStatus,
    OrderStatus,
    PaymentMethod,
    TransactionStatus,
)


class OrderItemInput(BaseModel):
    menu_item_id: int
    quantity: int = Field(..., ge=1, le=500)


class OrderCreate(BaseModel):
    table_id: int
    items: list[OrderItemInput] = Field(..., min_length=1)
    notes: str | None = None


class OrderAddItemsRequest(BaseModel):
    items: list[OrderItemInput] = Field(..., min_length=1)


class OrderStatusUpdate(BaseModel):
    status: OrderStatus
    cancelled_reason: str | None = None


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    menu_item_id: int
    item_name_snapshot: str
    unit_price_snapshot: Decimal
    quantity: int
    line_total: Decimal
    status: OrderItemStatus


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_number: str
    table_id: int
    table_number: str
    waiter_id: int | None
    status: OrderStatus
    notes: str | None
    cancelled_reason: str | None
    items: list[OrderItemResponse]
    active_subtotal: Decimal
    created_at: datetime
    updated_at: datetime


class BillCreate(BaseModel):
    order_id: int
    tax_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    discount_amount: Decimal = Field(default=Decimal("0.00"), ge=0)


class DirectBillCreate(BaseModel):
    table_id: int
    items: list[OrderItemInput] = Field(..., min_length=1)
    notes: str | None = None
    tax_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    discount_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    payment_amount: Decimal | None = Field(default=None, gt=0)
    payment_method: PaymentMethod | None = None
    reference_number: str | None = Field(default=None, max_length=100)


class BillAddItemsRequest(BaseModel):
    items: list[OrderItemInput] = Field(..., min_length=1)


class BillPaymentCreate(BaseModel):
    amount: Decimal = Field(..., gt=0)
    payment_method: PaymentMethod
    reference_number: str | None = Field(default=None, max_length=100)


class VoidRequest(BaseModel):
    reason: str = Field(..., min_length=2, max_length=500)


class BillPaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    bill_id: int
    amount: Decimal
    payment_method: PaymentMethod
    reference_number: str | None
    status: TransactionStatus
    paid_at: datetime
    void_reason: str | None


class BillResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    bill_number: str
    order_id: int
    subtotal: Decimal
    tax_amount: Decimal
    discount_amount: Decimal
    total_amount: Decimal
    paid_amount: Decimal
    balance_due: Decimal
    payment_status: BillPaymentStatus
    void_reason: str | None
    payments: list[BillPaymentResponse]
    created_at: datetime
    updated_at: datetime


class InventoryPurchaseCreate(BaseModel):
    category_id: int
    item_name: str = Field(..., min_length=1, max_length=150)
    quantity: Decimal = Field(..., gt=0)
    unit: str = Field(..., min_length=1, max_length=30)
    unit_cost: Decimal = Field(..., ge=0)
    supplier_name: str | None = Field(default=None, max_length=150)
    purchase_date: date
    notes: str | None = None


class InventoryPurchaseUpdate(BaseModel):
    category_id: int | None = None
    item_name: str | None = Field(default=None, min_length=1, max_length=150)
    quantity: Decimal | None = Field(default=None, gt=0)
    unit: str | None = Field(default=None, min_length=1, max_length=30)
    unit_cost: Decimal | None = Field(default=None, ge=0)
    supplier_name: str | None = Field(default=None, max_length=150)
    purchase_date: date | None = None
    notes: str | None = None


class InventoryPurchaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category_id: int
    category_name: str
    item_name: str
    quantity: Decimal
    unit: str
    unit_cost: Decimal
    total_cost: Decimal
    supplier_name: str | None
    purchase_date: date
    notes: str | None
    status: PurchaseStatus
    void_reason: str | None
    created_at: datetime
    updated_at: datetime
