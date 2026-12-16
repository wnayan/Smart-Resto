from datetime import date
from decimal import Decimal

from pydantic import BaseModel

from app.utils.date_filters import ReportPeriod


class DashboardOverviewResponse(BaseModel):
    period: ReportPeriod
    start_date: date
    end_date: date
    total_billed_sales: Decimal
    total_collected_revenue: Decimal
    total_inventory_expenditure: Decimal
    total_employee_payments: Decimal
    net_profit_loss: Decimal


class MenuSalesItem(BaseModel):
    menu_item_id: int
    item_name: str
    quantity_sold: int
    total_sales: Decimal


class MenuSalesReportResponse(BaseModel):
    period: ReportPeriod
    start_date: date
    end_date: date
    total_sales: Decimal
    items: list[MenuSalesItem]


class CategoryExpenditureItem(BaseModel):
    category_id: int
    category_name: str
    purchase_count: int
    total_expenditure: Decimal


class CategoryExpenditureReportResponse(BaseModel):
    period: ReportPeriod
    start_date: date
    end_date: date
    total_expenditure: Decimal
    categories: list[CategoryExpenditureItem]


class ProfitLossPoint(BaseModel):
    label: str
    sales: Decimal
    expenses: Decimal
    profit: Decimal
    loss: Decimal


class ProfitLossSeriesResponse(BaseModel):
    period: ReportPeriod
    start_date: date
    end_date: date
    points: list[ProfitLossPoint]
