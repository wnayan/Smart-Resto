from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user, require_roles
from app.core.exceptions import ConflictException, NotFoundException
from app.models.auth import User
from app.models.order import Bill, BillPaymentStatus, Order, OrderStatus
from app.models.restaurant import RestaurantTable
from app.schemas.restaurant import (
    TableCreate,
    TableLiveStatus,
    TableResponse,
    TableUpdate,
)
from app.utils.audit import record_audit_log

router = APIRouter(prefix="/tables", tags=["Restaurant Tables"])


def _get_occupied_table_ids(db: Session) -> set[int]:
    """Return table IDs currently occupied by active or unpaid orders."""
    active_orders = (
        db.query(Order)
        .filter(Order.status.in_([OrderStatus.PENDING, OrderStatus.PREPARING, OrderStatus.SERVED]))
        .all()
    )
    occupied = {o.table_id for o in active_orders}

    unpaid_billed = (
        db.query(Order.table_id)
        .join(Bill, Bill.order_id == Order.id)
        .filter(
            Order.status == OrderStatus.BILLED,
            Bill.payment_status.in_([BillPaymentStatus.UNPAID, BillPaymentStatus.PARTIAL]),
        )
        .all()
    )
    occupied.update(row[0] for row in unpaid_billed)
    return occupied


def _to_table_response(table: RestaurantTable, occupied_ids: set[int]) -> TableResponse:
    if not table.is_active:
        live_status = TableLiveStatus.INACTIVE
    elif table.id in occupied_ids:
        live_status = TableLiveStatus.OCCUPIED
    else:
        live_status = TableLiveStatus.AVAILABLE

    return TableResponse(
        id=table.id,
        table_number=table.table_number,
        capacity=table.capacity,
        description=table.description,
        is_active=table.is_active,
        status=live_status,
        created_at=table.created_at,
        updated_at=table.updated_at,
    )


@router.get("", response_model=list[TableResponse], summary="List all restaurant tables with live status")
def list_tables(
    include_inactive: bool = Query(default=True),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[TableResponse]:
    q = db.query(RestaurantTable)
    if not include_inactive:
        q = q.filter(RestaurantTable.is_active.is_(True))
    tables = q.order_by(RestaurantTable.table_number).all()
    occupied_ids = _get_occupied_table_ids(db)
    return [_to_table_response(t, occupied_ids) for t in tables]


@router.get("/{table_id}", response_model=TableResponse, summary="Get a single restaurant table")
def get_table(
    table_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> TableResponse:
    table = db.query(RestaurantTable).filter(RestaurantTable.id == table_id).first()
    if not table:
        raise NotFoundException("RestaurantTable", table_id)
    occupied_ids = _get_occupied_table_ids(db)
    return _to_table_response(table, occupied_ids)


@router.post(
    "",
    response_model=TableResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a new restaurant table",
)
def create_table(
    payload: TableCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> TableResponse:
    table_number = payload.table_number.strip()
    if db.query(RestaurantTable).filter(RestaurantTable.table_number == table_number).first():
        raise ConflictException(f"Table number '{table_number}' already exists")

    table = RestaurantTable(
        table_number=table_number,
        capacity=payload.capacity,
        description=payload.description,
        is_active=True,
        created_by=admin.id,
        updated_by=admin.id,
    )
    db.add(table)
    db.flush()
    record_audit_log(
        db,
        entity_type="RestaurantTable",
        entity_id=table.id,
        action="CREATE",
        actor_id=admin.id,
        changes={"table_number": table_number, "capacity": payload.capacity},
    )
    db.commit()
    db.refresh(table)
    return _to_table_response(table, set())


@router.patch("/{table_id}", response_model=TableResponse, summary="Edit restaurant table details")
def update_table(
    table_id: int,
    payload: TableUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> TableResponse:
    table = db.query(RestaurantTable).filter(RestaurantTable.id == table_id).first()
    if not table:
        raise NotFoundException("RestaurantTable", table_id)

    if payload.table_number is not None:
        table_number = payload.table_number.strip()
        dup = (
            db.query(RestaurantTable)
            .filter(RestaurantTable.table_number == table_number, RestaurantTable.id != table_id)
            .first()
        )
        if dup:
            raise ConflictException(f"Table number '{table_number}' already exists")
        table.table_number = table_number

    if payload.capacity is not None:
        table.capacity = payload.capacity
    if payload.description is not None:
        table.description = payload.description

    table.updated_by = admin.id
    record_audit_log(db, entity_type="RestaurantTable", entity_id=table.id, action="UPDATE", actor_id=admin.id)
    db.commit()
    db.refresh(table)
    occupied_ids = _get_occupied_table_ids(db)
    return _to_table_response(table, occupied_ids)


@router.patch(
    "/{table_id}/status",
    response_model=TableResponse,
    summary="Activate or deactivate a restaurant table (soft delete)",
)
def set_table_status(
    table_id: int,
    is_active: bool = Query(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> TableResponse:
    table = db.query(RestaurantTable).filter(RestaurantTable.id == table_id).first()
    if not table:
        raise NotFoundException("RestaurantTable", table_id)

    table.is_active = is_active
    table.updated_by = admin.id
    record_audit_log(
        db,
        entity_type="RestaurantTable",
        entity_id=table.id,
        action="REACTIVATE" if is_active else "DEACTIVATE",
        actor_id=admin.id,
    )
    db.commit()
    db.refresh(table)
    occupied_ids = _get_occupied_table_ids(db)
    return _to_table_response(table, occupied_ids)
