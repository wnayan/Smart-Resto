from fastapi import APIRouter

from app.api.v1 import (
    auth,
    billing,
    employee_payments,
    employees,
    inventory_categories,
    inventory_purchases,
    menu,
    orders,
    reports,
    salaries,
    tables,
    users,
)

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(tables.router)
api_router.include_router(menu.router)
api_router.include_router(orders.router)
api_router.include_router(billing.router)
api_router.include_router(inventory_categories.router)
api_router.include_router(inventory_purchases.router)
api_router.include_router(employees.router)
api_router.include_router(salaries.router)
api_router.include_router(employee_payments.router)
api_router.include_router(reports.router)
