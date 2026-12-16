from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.auth import User
from app.models.inventory import InventoryCategory, InventoryPurchase, PurchaseStatus
from app.models.order import (
    Bill,
    BillPayment,
    BillPaymentStatus,
    Order,
    OrderItem,
    OrderItemStatus,
    OrderStatus,
    TransactionStatus,
)
from app.models.salary import EmployeePayment
from app.schemas.reports import (
    CategoryExpenditureItem,
    CategoryExpenditureReportResponse,
    DashboardOverviewResponse,
    MenuSalesItem,
    MenuSalesReportResponse,
    ProfitLossPoint,
    ProfitLossSeriesResponse,
)
from app.utils.date_filters import ReportPeriod, resolve_date_range

router = APIRouter(prefix="/reports", tags=["Dashboard and Reports"])


def _dt_bounds(start_d: date, end_d: date) -> tuple[datetime, datetime]:
    start_dt = datetime.combine(start_d, time.min, tzinfo=timezone.utc)
    end_dt = datetime.combine(end_d, time.max, tzinfo=timezone.utc)
    return start_dt, end_dt


@router.get(
    "/overview",
    response_model=DashboardOverviewResponse,
    summary="Dashboard overview: sales, revenue, expenditure, employee payments, and profit & loss",
)
def get_dashboard_overview(
    period: ReportPeriod = Query(default=ReportPeriod.MONTHLY),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("ADMIN")),
) -> DashboardOverviewResponse:
    s_date, e_date = resolve_date_range(period, start_date, end_date)
    start_dt, end_dt = _dt_bounds(s_date, e_date)

    billed_sales = (
        db.query(func.coalesce(func.sum(Bill.total_amount), 0))
        .filter(
            Bill.payment_status != BillPaymentStatus.VOID,
            Bill.created_at >= start_dt,
            Bill.created_at <= end_dt,
        )
        .scalar()
    )
    collected_revenue = (
        db.query(func.coalesce(func.sum(BillPayment.amount), 0))
        .filter(
            BillPayment.status == TransactionStatus.COMPLETED,
            BillPayment.paid_at >= start_dt,
            BillPayment.paid_at <= end_dt,
        )
        .scalar()
    )
    inventory_exp = (
        db.query(func.coalesce(func.sum(InventoryPurchase.total_cost), 0))
        .filter(
            InventoryPurchase.status == PurchaseStatus.RECORDED,
            InventoryPurchase.purchase_date >= s_date,
            InventoryPurchase.purchase_date <= e_date,
        )
        .scalar()
    )
    emp_payments = (
        db.query(func.coalesce(func.sum(EmployeePayment.amount_paid), 0))
        .filter(
            EmployeePayment.status == TransactionStatus.COMPLETED,
            EmployeePayment.payment_date >= s_date,
            EmployeePayment.payment_date <= e_date,
        )
        .scalar()
    )

    billed_dec = Decimal(str(billed_sales)).quantize(Decimal("0.01"))
    collected_dec = Decimal(str(collected_revenue)).quantize(Decimal("0.01"))
    inv_dec = Decimal(str(inventory_exp)).quantize(Decimal("0.01"))
    emp_dec = Decimal(str(emp_payments)).quantize(Decimal("0.01"))
    net_pl = (billed_dec - inv_dec - emp_dec).quantize(Decimal("0.01"))

    return DashboardOverviewResponse(
        period=period,
        start_date=s_date,
        end_date=e_date,
        total_billed_sales=billed_dec,
        total_collected_revenue=collected_dec,
        total_inventory_expenditure=inv_dec,
        total_employee_payments=emp_dec,
        net_profit_loss=net_pl,
    )


@router.get(
    "/menu-sales",
    response_model=MenuSalesReportResponse,
    summary="Menu-wise sales breakdown for the selected date range",
)
def get_menu_wise_sales(
    period: ReportPeriod = Query(default=ReportPeriod.MONTHLY),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("ADMIN")),
) -> MenuSalesReportResponse:
    s_date, e_date = resolve_date_range(period, start_date, end_date)
    start_dt, end_dt = _dt_bounds(s_date, e_date)

    rows = (
        db.query(
            OrderItem.menu_item_id,
            OrderItem.item_name_snapshot,
            func.sum(OrderItem.quantity).label("qty"),
            func.sum(OrderItem.line_total).label("sales"),
        )
        .join(Order, Order.id == OrderItem.order_id)
        .join(Bill, Bill.order_id == Order.id)
        .filter(
            OrderItem.status == OrderItemStatus.ACTIVE,
            Order.status != OrderStatus.CANCELLED,
            Bill.payment_status != BillPaymentStatus.VOID,
            Bill.created_at >= start_dt,
            Bill.created_at <= end_dt,
        )
        .group_by(OrderItem.menu_item_id, OrderItem.item_name_snapshot)
        .order_by(func.sum(OrderItem.line_total).desc())
        .all()
    )

    items = [
        MenuSalesItem(
            menu_item_id=r[0],
            item_name=r[1],
            quantity_sold=int(r[2] or 0),
            total_sales=Decimal(str(r[3] or 0)).quantize(Decimal("0.01")),
        )
        for r in rows
    ]
    total_sales = sum((i.total_sales for i in items), Decimal("0.00")).quantize(Decimal("0.01"))
    return MenuSalesReportResponse(
        period=period,
        start_date=s_date,
        end_date=e_date,
        total_sales=total_sales,
        items=items,
    )


@router.get(
    "/category-expenditure",
    response_model=CategoryExpenditureReportResponse,
    summary="Category-wise inventory expenditure breakdown for the selected date range",
)
def get_category_expenditure(
    period: ReportPeriod = Query(default=ReportPeriod.MONTHLY),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("ADMIN")),
) -> CategoryExpenditureReportResponse:
    s_date, e_date = resolve_date_range(period, start_date, end_date)

    rows = (
        db.query(
            InventoryCategory.id,
            InventoryCategory.name,
            func.count(InventoryPurchase.id).label("cnt"),
            func.sum(InventoryPurchase.total_cost).label("total"),
        )
        .join(InventoryPurchase, InventoryPurchase.category_id == InventoryCategory.id)
        .filter(
            InventoryPurchase.status == PurchaseStatus.RECORDED,
            InventoryPurchase.purchase_date >= s_date,
            InventoryPurchase.purchase_date <= e_date,
        )
        .group_by(InventoryCategory.id, InventoryCategory.name)
        .order_by(func.sum(InventoryPurchase.total_cost).desc())
        .all()
    )

    categories = [
        CategoryExpenditureItem(
            category_id=r[0],
            category_name=r[1],
            purchase_count=int(r[2] or 0),
            total_expenditure=Decimal(str(r[3] or 0)).quantize(Decimal("0.01")),
        )
        for r in rows
    ]
    total_exp = sum((c.total_expenditure for c in categories), Decimal("0.00")).quantize(Decimal("0.01"))
    return CategoryExpenditureReportResponse(
        period=period,
        start_date=s_date,
        end_date=e_date,
        total_expenditure=total_exp,
        categories=categories,
    )


def _build_buckets(
    period: ReportPeriod, s_date: date, e_date: date
) -> list[tuple[str, date, date]]:
    buckets: list[tuple[str, date, date]] = []
    if period == ReportPeriod.WEEKLY or (period == ReportPeriod.CUSTOM and (e_date - s_date).days <= 14):
        cur = s_date
        while cur <= e_date:
            buckets.append((cur.strftime("%a %d"), cur, cur))
            cur += timedelta(days=1)
        return buckets

    if period == ReportPeriod.MONTHLY or (period == ReportPeriod.CUSTOM and (e_date - s_date).days <= 62):
        cur = s_date
        week_idx = 1
        while cur <= e_date:
            b_end = min(e_date, cur + timedelta(days=6))
            buckets.append((f"W{week_idx} ({cur.day}-{b_end.day})", cur, b_end))
            cur = b_end + timedelta(days=1)
            week_idx += 1
        return buckets

    # Quarterly, Yearly, or long Custom -> monthly buckets
    cur_y, cur_m = s_date.year, s_date.month
    while (cur_y, cur_m) <= (e_date.year, e_date.month):
        import calendar

        last_d = calendar.monthrange(cur_y, cur_m)[1]
        m_start = max(s_date, date(cur_y, cur_m, 1))
        m_end = min(e_date, date(cur_y, cur_m, last_d))
        buckets.append((m_start.strftime("%b %Y"), m_start, m_end))
        if cur_m == 12:
            cur_y, cur_m = cur_y + 1, 1
        else:
            cur_m += 1
    return buckets


@router.get(
    "/profit-loss-series",
    response_model=ProfitLossSeriesResponse,
    summary="Period-bucketed Profit and Loss series for dashboard charts",
)
def get_profit_loss_series(
    period: ReportPeriod = Query(default=ReportPeriod.MONTHLY),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("ADMIN")),
) -> ProfitLossSeriesResponse:
    s_date, e_date = resolve_date_range(period, start_date, end_date)
    buckets = _build_buckets(period, s_date, e_date)
    points: list[ProfitLossPoint] = []

    for label, b_start, b_end in buckets:
        b_start_dt, b_end_dt = _dt_bounds(b_start, b_end)
        sales_val = (
            db.query(func.coalesce(func.sum(Bill.total_amount), 0))
            .filter(
                Bill.payment_status != BillPaymentStatus.VOID,
                Bill.created_at >= b_start_dt,
                Bill.created_at <= b_end_dt,
            )
            .scalar()
        )
        inv_val = (
            db.query(func.coalesce(func.sum(InventoryPurchase.total_cost), 0))
            .filter(
                InventoryPurchase.status == PurchaseStatus.RECORDED,
                InventoryPurchase.purchase_date >= b_start,
                InventoryPurchase.purchase_date <= b_end,
            )
            .scalar()
        )
        emp_val = (
            db.query(func.coalesce(func.sum(EmployeePayment.amount_paid), 0))
            .filter(
                EmployeePayment.status == TransactionStatus.COMPLETED,
                EmployeePayment.payment_date >= b_start,
                EmployeePayment.payment_date <= b_end,
            )
            .scalar()
        )

        sales_dec = Decimal(str(sales_val)).quantize(Decimal("0.01"))
        exp_dec = (Decimal(str(inv_val)) + Decimal(str(emp_val))).quantize(Decimal("0.01"))
        net = sales_dec - exp_dec
        profit_dec = net if net > Decimal("0.00") else Decimal("0.00")
        loss_dec = abs(net) if net < Decimal("0.00") else Decimal("0.00")

        points.append(
            ProfitLossPoint(
                label=label,
                sales=sales_dec,
                expenses=exp_dec,
                profit=profit_dec.quantize(Decimal("0.01")),
                loss=loss_dec.quantize(Decimal("0.01")),
            )
        )

    return ProfitLossSeriesResponse(
        period=period,
        start_date=s_date,
        end_date=e_date,
        points=points,
    )
