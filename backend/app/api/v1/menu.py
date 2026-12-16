from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.dependencies import get_current_user, require_roles
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.models.auth import User
from app.models.restaurant import MenuCategory, MenuItem
from app.schemas.restaurant import (
    MenuCategoryCreate,
    MenuCategoryResponse,
    MenuCategoryUpdate,
    MenuItemCreate,
    MenuItemResponse,
    MenuItemUpdate,
)
from app.utils.audit import record_audit_log

router = APIRouter(prefix="/menu", tags=["Menu Management"])


def _to_menu_item_response(item: MenuItem) -> MenuItemResponse:
    return MenuItemResponse(
        id=item.id,
        category_id=item.category_id,
        category_name=item.category.name if item.category else "",
        name=item.name,
        description=item.description,
        price=item.price,
        is_available=item.is_available,
        is_active=item.is_active,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


@router.get("/categories", response_model=list[MenuCategoryResponse], summary="List menu categories")
def list_categories(
    include_inactive: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[MenuCategory]:
    q = db.query(MenuCategory)
    if not include_inactive:
        q = q.filter(MenuCategory.is_active.is_(True))
    return q.order_by(MenuCategory.display_order, MenuCategory.name).all()


@router.post(
    "/categories",
    response_model=MenuCategoryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a menu category",
)
def create_category(
    payload: MenuCategoryCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> MenuCategory:
    name = payload.name.strip()
    if db.query(MenuCategory).filter(MenuCategory.name == name).first():
        raise ConflictException(f"Menu category '{name}' already exists")

    cat = MenuCategory(
        name=name,
        description=payload.description,
        display_order=payload.display_order,
        is_active=True,
        created_by=admin.id,
        updated_by=admin.id,
    )
    db.add(cat)
    db.flush()
    record_audit_log(db, entity_type="MenuCategory", entity_id=cat.id, action="CREATE", actor_id=admin.id)
    db.commit()
    db.refresh(cat)
    return cat


@router.patch("/categories/{category_id}", response_model=MenuCategoryResponse, summary="Update a menu category")
def update_category(
    category_id: int,
    payload: MenuCategoryUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> MenuCategory:
    cat = db.query(MenuCategory).filter(MenuCategory.id == category_id).first()
    if not cat:
        raise NotFoundException("MenuCategory", category_id)

    if payload.name is not None:
        name = payload.name.strip()
        dup = db.query(MenuCategory).filter(MenuCategory.name == name, MenuCategory.id != category_id).first()
        if dup:
            raise ConflictException(f"Menu category '{name}' already exists")
        cat.name = name
    if payload.description is not None:
        cat.description = payload.description
    if payload.display_order is not None:
        cat.display_order = payload.display_order

    cat.updated_by = admin.id
    record_audit_log(db, entity_type="MenuCategory", entity_id=cat.id, action="UPDATE", actor_id=admin.id)
    db.commit()
    db.refresh(cat)
    return cat


@router.patch(
    "/categories/{category_id}/status",
    response_model=MenuCategoryResponse,
    summary="Activate or deactivate a menu category (soft delete)",
)
def set_category_status(
    category_id: int,
    is_active: bool = Query(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> MenuCategory:
    cat = db.query(MenuCategory).filter(MenuCategory.id == category_id).first()
    if not cat:
        raise NotFoundException("MenuCategory", category_id)

    cat.is_active = is_active
    cat.updated_by = admin.id
    record_audit_log(
        db,
        entity_type="MenuCategory",
        entity_id=cat.id,
        action="REACTIVATE" if is_active else "DEACTIVATE",
        actor_id=admin.id,
    )
    db.commit()
    db.refresh(cat)
    return cat


@router.get("/items", response_model=list[MenuItemResponse], summary="List menu items")
def list_menu_items(
    include_inactive: bool = Query(default=False),
    category_id: int | None = Query(default=None),
    available_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[MenuItemResponse]:
    q = db.query(MenuItem).options(joinedload(MenuItem.category))
    if not include_inactive:
        q = q.filter(MenuItem.is_active.is_(True))
    if category_id is not None:
        q = q.filter(MenuItem.category_id == category_id)
    if available_only:
        q = q.filter(MenuItem.is_available.is_(True))
    items = q.order_by(MenuItem.name).all()
    return [_to_menu_item_response(i) for i in items]


@router.post(
    "/items",
    response_model=MenuItemResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a new menu item",
)
def create_menu_item(
    payload: MenuItemCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> MenuItemResponse:
    cat = (
        db.query(MenuCategory)
        .filter(MenuCategory.id == payload.category_id, MenuCategory.is_active.is_(True))
        .first()
    )
    if not cat:
        raise BadRequestException("Menu category does not exist or is inactive")

    item = MenuItem(
        category_id=cat.id,
        name=payload.name.strip(),
        description=payload.description,
        price=payload.price,
        is_available=payload.is_available,
        is_active=True,
        created_by=admin.id,
        updated_by=admin.id,
    )
    db.add(item)
    db.flush()
    record_audit_log(
        db,
        entity_type="MenuItem",
        entity_id=item.id,
        action="CREATE",
        actor_id=admin.id,
        changes={"name": item.name, "price": str(item.price)},
    )
    db.commit()
    db.refresh(item)
    item.category = cat
    return _to_menu_item_response(item)


@router.patch("/items/{item_id}", response_model=MenuItemResponse, summary="Update a menu item")
def update_menu_item(
    item_id: int,
    payload: MenuItemUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> MenuItemResponse:
    item = db.query(MenuItem).options(joinedload(MenuItem.category)).filter(MenuItem.id == item_id).first()
    if not item:
        raise NotFoundException("MenuItem", item_id)

    if payload.category_id is not None:
        cat = (
            db.query(MenuCategory)
            .filter(MenuCategory.id == payload.category_id, MenuCategory.is_active.is_(True))
            .first()
        )
        if not cat:
            raise BadRequestException("Target menu category does not exist or is inactive")
        item.category_id = cat.id

    if payload.name is not None:
        item.name = payload.name.strip()
    if payload.description is not None:
        item.description = payload.description
    if payload.price is not None:
        item.price = payload.price
    if payload.is_available is not None:
        item.is_available = payload.is_available

    item.updated_by = admin.id
    record_audit_log(db, entity_type="MenuItem", entity_id=item.id, action="UPDATE", actor_id=admin.id)
    db.commit()
    db.refresh(item)
    return _to_menu_item_response(item)


@router.patch(
    "/items/{item_id}/status",
    response_model=MenuItemResponse,
    summary="Activate or deactivate (soft delete) a menu item",
)
def set_menu_item_status(
    item_id: int,
    is_active: bool = Query(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> MenuItemResponse:
    item = db.query(MenuItem).options(joinedload(MenuItem.category)).filter(MenuItem.id == item_id).first()
    if not item:
        raise NotFoundException("MenuItem", item_id)

    item.is_active = is_active
    item.updated_by = admin.id
    record_audit_log(
        db,
        entity_type="MenuItem",
        entity_id=item.id,
        action="REACTIVATE" if is_active else "DEACTIVATE",
        actor_id=admin.id,
    )
    db.commit()
    db.refresh(item)
    return _to_menu_item_response(item)
