from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user, require_roles
from app.core.exceptions import ConflictException, NotFoundException
from app.models.auth import User
from app.models.inventory import InventoryCategory
from app.schemas.restaurant import (
    InventoryCategoryCreate,
    InventoryCategoryResponse,
    InventoryCategoryUpdate,
)
from app.utils.audit import record_audit_log

router = APIRouter(prefix="/inventory-categories", tags=["Inventory Categories"])


@router.get("", response_model=list[InventoryCategoryResponse], summary="List inventory categories")
def list_inventory_categories(
    include_inactive: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[InventoryCategory]:
    q = db.query(InventoryCategory)
    if not include_inactive:
        q = q.filter(InventoryCategory.is_active.is_(True))
    return q.order_by(InventoryCategory.name).all()


@router.post(
    "",
    response_model=InventoryCategoryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an inventory category",
)
def create_inventory_category(
    payload: InventoryCategoryCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> InventoryCategory:
    name = payload.name.strip()
    if db.query(InventoryCategory).filter(InventoryCategory.name == name).first():
        raise ConflictException(f"Inventory category '{name}' already exists")

    cat = InventoryCategory(
        name=name,
        description=payload.description,
        is_active=True,
        created_by=admin.id,
        updated_by=admin.id,
    )
    db.add(cat)
    db.flush()
    record_audit_log(db, entity_type="InventoryCategory", entity_id=cat.id, action="CREATE", actor_id=admin.id)
    db.commit()
    db.refresh(cat)
    return cat


@router.patch(
    "/{category_id}",
    response_model=InventoryCategoryResponse,
    summary="Update an inventory category",
)
def update_inventory_category(
    category_id: int,
    payload: InventoryCategoryUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> InventoryCategory:
    cat = db.query(InventoryCategory).filter(InventoryCategory.id == category_id).first()
    if not cat:
        raise NotFoundException("InventoryCategory", category_id)

    if payload.name is not None:
        name = payload.name.strip()
        dup = (
            db.query(InventoryCategory)
            .filter(InventoryCategory.name == name, InventoryCategory.id != category_id)
            .first()
        )
        if dup:
            raise ConflictException(f"Inventory category '{name}' already exists")
        cat.name = name
    if payload.description is not None:
        cat.description = payload.description

    cat.updated_by = admin.id
    record_audit_log(db, entity_type="InventoryCategory", entity_id=cat.id, action="UPDATE", actor_id=admin.id)
    db.commit()
    db.refresh(cat)
    return cat


@router.patch(
    "/{category_id}/status",
    response_model=InventoryCategoryResponse,
    summary="Activate or deactivate an inventory category (soft delete)",
)
def set_inventory_category_status(
    category_id: int,
    is_active: bool = Query(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> InventoryCategory:
    cat = db.query(InventoryCategory).filter(InventoryCategory.id == category_id).first()
    if not cat:
        raise NotFoundException("InventoryCategory", category_id)

    cat.is_active = is_active
    cat.updated_by = admin.id
    record_audit_log(
        db,
        entity_type="InventoryCategory",
        entity_id=cat.id,
        action="REACTIVATE" if is_active else "DEACTIVATE",
        actor_id=admin.id,
    )
    db.commit()
    db.refresh(cat)
    return cat
