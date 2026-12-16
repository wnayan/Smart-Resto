from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.core.exceptions import BadRequestException, NotFoundException
from app.models.auth import User
from app.models.inventory import InventoryCategory, InventoryPurchase, PurchaseStatus
from app.schemas.transactions import (
    InventoryPurchaseCreate,
    InventoryPurchaseResponse,
    InventoryPurchaseUpdate,
    VoidRequest,
)
from app.utils.audit import record_audit_log

router = APIRouter(prefix="/inventory-purchases", tags=["Inventory Purchases"])


def _to_purchase_response(p: InventoryPurchase) -> InventoryPurchaseResponse:
    return InventoryPurchaseResponse(
        id=p.id,
        category_id=p.category_id,
        category_name=p.category.name if p.category else "",
        item_name=p.item_name,
        quantity=p.quantity,
        unit=p.unit,
        unit_cost=p.unit_cost,
        total_cost=p.total_cost,
        supplier_name=p.supplier_name,
        purchase_date=p.purchase_date,
        notes=p.notes,
        status=p.status,
        void_reason=p.void_reason,
        created_at=p.created_at,
        updated_at=p.updated_at,
    )


@router.get("", response_model=list[InventoryPurchaseResponse], summary="List inventory purchases")
def list_purchases(
    category_id: int | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    include_void: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("ADMIN")),
) -> list[InventoryPurchaseResponse]:
    q = db.query(InventoryPurchase).options(joinedload(InventoryPurchase.category))
    if not include_void:
        q = q.filter(InventoryPurchase.status == PurchaseStatus.RECORDED)
    if category_id is not None:
        q = q.filter(InventoryPurchase.category_id == category_id)
    if start_date is not None:
        q = q.filter(InventoryPurchase.purchase_date >= start_date)
    if end_date is not None:
        q = q.filter(InventoryPurchase.purchase_date <= end_date)
    rows = q.order_by(InventoryPurchase.purchase_date.desc(), InventoryPurchase.id.desc()).all()
    return [_to_purchase_response(r) for r in rows]


@router.post(
    "",
    response_model=InventoryPurchaseResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record a new inventory purchase",
)
def create_purchase(
    payload: InventoryPurchaseCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> InventoryPurchaseResponse:
    cat = (
        db.query(InventoryCategory)
        .filter(InventoryCategory.id == payload.category_id, InventoryCategory.is_active.is_(True))
        .first()
    )
    if not cat:
        raise BadRequestException("Inventory category does not exist or is inactive")

    total_cost = (payload.quantity * payload.unit_cost).quantize(Decimal("0.01"))
    purchase = InventoryPurchase(
        category_id=cat.id,
        item_name=payload.item_name.strip(),
        quantity=payload.quantity,
        unit=payload.unit.strip(),
        unit_cost=payload.unit_cost,
        total_cost=total_cost,
        supplier_name=payload.supplier_name,
        purchase_date=payload.purchase_date,
        notes=payload.notes,
        status=PurchaseStatus.RECORDED,
        created_by=admin.id,
        updated_by=admin.id,
    )
    db.add(purchase)
    db.flush()
    record_audit_log(
        db,
        entity_type="InventoryPurchase",
        entity_id=purchase.id,
        action="CREATE",
        actor_id=admin.id,
        changes={"item_name": purchase.item_name, "total_cost": str(total_cost)},
    )
    db.commit()
    db.refresh(purchase)
    purchase.category = cat
    return _to_purchase_response(purchase)


@router.patch("/{purchase_id}", response_model=InventoryPurchaseResponse, summary="Update an inventory purchase")
def update_purchase(
    purchase_id: int,
    payload: InventoryPurchaseUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> InventoryPurchaseResponse:
    purchase = (
        db.query(InventoryPurchase)
        .options(joinedload(InventoryPurchase.category))
        .filter(InventoryPurchase.id == purchase_id)
        .first()
    )
    if not purchase:
        raise NotFoundException("InventoryPurchase", purchase_id)
    if purchase.status == PurchaseStatus.VOID:
        raise BadRequestException("Cannot edit a voided inventory purchase")

    if payload.category_id is not None:
        cat = (
            db.query(InventoryCategory)
            .filter(InventoryCategory.id == payload.category_id, InventoryCategory.is_active.is_(True))
            .first()
        )
        if not cat:
            raise BadRequestException("Target inventory category does not exist or is inactive")
        purchase.category_id = cat.id

    if payload.item_name is not None:
        purchase.item_name = payload.item_name.strip()
    if payload.quantity is not None:
        purchase.quantity = payload.quantity
    if payload.unit is not None:
        purchase.unit = payload.unit.strip()
    if payload.unit_cost is not None:
        purchase.unit_cost = payload.unit_cost
    if payload.supplier_name is not None:
        purchase.supplier_name = payload.supplier_name
    if payload.purchase_date is not None:
        purchase.purchase_date = payload.purchase_date
    if payload.notes is not None:
        purchase.notes = payload.notes

    purchase.total_cost = (purchase.quantity * purchase.unit_cost).quantize(Decimal("0.01"))
    purchase.updated_by = admin.id
    record_audit_log(db, entity_type="InventoryPurchase", entity_id=purchase.id, action="UPDATE", actor_id=admin.id)
    db.commit()
    db.refresh(purchase)
    return _to_purchase_response(purchase)


@router.post(
    "/{purchase_id}/void",
    response_model=InventoryPurchaseResponse,
    summary="Void an inventory purchase (no hard delete)",
)
def void_purchase(
    purchase_id: int,
    payload: VoidRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> InventoryPurchaseResponse:
    purchase = (
        db.query(InventoryPurchase)
        .options(joinedload(InventoryPurchase.category))
        .filter(InventoryPurchase.id == purchase_id)
        .first()
    )
    if not purchase:
        raise NotFoundException("InventoryPurchase", purchase_id)
    if purchase.status == PurchaseStatus.VOID:
        raise BadRequestException("Inventory purchase is already voided")

    purchase.status = PurchaseStatus.VOID
    purchase.void_reason = payload.reason
    purchase.updated_by = admin.id
    record_audit_log(
        db,
        entity_type="InventoryPurchase",
        entity_id=purchase.id,
        action="VOID",
        actor_id=admin.id,
        changes={"reason": payload.reason},
    )
    db.commit()
    db.refresh(purchase)
    return _to_purchase_response(purchase)
