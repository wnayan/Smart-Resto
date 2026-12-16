from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.seed import seed_initial_data

OPENAPI_TAGS = [
    {"name": "Authentication", "description": "JWT Bearer login, profile, and password management"},
    {"name": "Users and Roles", "description": "Role and user account management"},
    {"name": "Restaurant Tables", "description": "Table setup, live occupancy status, and soft-delete"},
    {"name": "Menu Management", "description": "Menu categories, items, availability, and soft-delete"},
    {"name": "Order Management", "description": "Table orders with item/price snapshotting"},
    {"name": "Billing and Payments", "description": "Bill generation, partial/full payments, and voiding"},
    {"name": "Inventory Categories", "description": "Inventory expenditure categories"},
    {"name": "Inventory Purchases", "description": "Inventory purchase entries and voiding"},
    {"name": "Employee Management", "description": "Employee records, roles, and waiter app access"},
    {"name": "Employee Salary", "description": "Initial salary and effective-dated salary revisions"},
    {"name": "Employee Payments", "description": "Multi-payment monthly salaries and advance carry-forward"},
    {"name": "Dashboard and Reports", "description": "Date-filtered P&L, sales, and expenditure reports"},
]


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        db = SessionLocal()
        try:
            seed_initial_data(db)
        finally:
            db.close()
    except Exception:
        # Allow app startup even if DB is not yet migrated (e.g., OpenAPI inspection or tests)
        pass
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "Modular FastAPI + MySQL backend for Smart-Resto.\n\n"
            "Authenticate via `POST /api/v1/auth/login` and click **Authorize** with your Bearer token."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_tags=OPENAPI_TAGS,
        lifespan=lifespan,
    )
    app.include_router(api_router)

    @app.get("/health", tags=["Authentication"], summary="Health check")
    def health_check() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
