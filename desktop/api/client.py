from typing import Any
import httpx


class ApiError(Exception):
    """Raised when the FastAPI backend returns a non-2xx response or cannot be reached."""

    def __init__(self, message: str, status_code: int = 0) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class ApiClient:
    """Synchronous HTTP client for the Smart-Resto FastAPI backend."""

    def __init__(
        self,
        base_url: str = "http://localhost:8000",
        http_client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.token: str | None = None
        self.user: dict[str, Any] | None = None
        self._client = http_client or httpx.Client(base_url=self.base_url, timeout=15.0)

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: Any = None,
    ) -> Any:
        clean_params = {k: v for k, v in (params or {}).items() if v is not None}
        try:
            resp = self._client.request(
                method,
                path,
                params=clean_params or None,
                json=json,
                headers=self._headers(),
            )
        except httpx.HTTPError as exc:
            raise ApiError(f"Connection error: {exc}") from exc

        if resp.status_code >= 400:
            msg = f"HTTP {resp.status_code}"
            try:
                body = resp.json()
                detail = body.get("detail")
                if isinstance(detail, dict):
                    msg = detail.get("message") or str(detail)
                elif isinstance(detail, str):
                    msg = detail
                elif isinstance(detail, list) and detail:
                    msg = "; ".join(
                        f"{'.'.join(str(x) for x in err.get('loc', []))}: {err.get('msg', '')}"
                        for err in detail
                    )
            except Exception:
                msg = resp.text or msg
            raise ApiError(msg, status_code=resp.status_code)

        if resp.status_code == 204 or not resp.content:
            return None
        return resp.json()

    # ---------------- Auth ----------------
    def login(self, username: str, password: str) -> dict[str, Any]:
        data = self._request(
            "POST",
            "/api/v1/auth/login",
            json={"username": username, "password": password},
        )
        self.token = data["access_token"]
        self.user = data
        return data

    def logout(self) -> None:
        self.token = None
        self.user = None

    @property
    def role(self) -> str:
        return (self.user or {}).get("role", "").upper()

    @property
    def is_admin(self) -> bool:
        return self.role == "ADMIN"

    # ---------------- Roles ----------------
    def list_roles(self, include_inactive: bool = False) -> list[dict[str, Any]]:
        return self._request("GET", "/api/v1/roles", params={"include_inactive": include_inactive})

    # ---------------- Tables ----------------
    def list_tables(self, include_inactive: bool = True) -> list[dict[str, Any]]:
        return self._request("GET", "/api/v1/tables", params={"include_inactive": include_inactive})

    def create_table(self, table_number: str, capacity: int, description: str | None) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/tables",
            json={"table_number": table_number, "capacity": capacity, "description": description},
        )

    def update_table(self, table_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("PATCH", f"/api/v1/tables/{table_id}", json=payload)

    def set_table_status(self, table_id: int, is_active: bool) -> dict[str, Any]:
        return self._request("PATCH", f"/api/v1/tables/{table_id}/status", params={"is_active": is_active})

    # ---------------- Menu ----------------
    def list_menu_categories(self, include_inactive: bool = True) -> list[dict[str, Any]]:
        return self._request("GET", "/api/v1/menu/categories", params={"include_inactive": include_inactive})

    def create_menu_category(self, name: str, description: str | None, display_order: int = 0) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/menu/categories",
            json={"name": name, "description": description, "display_order": display_order},
        )

    def set_menu_category_status(self, category_id: int, is_active: bool) -> dict[str, Any]:
        return self._request(
            "PATCH", f"/api/v1/menu/categories/{category_id}/status", params={"is_active": is_active}
        )

    def list_menu_items(
        self,
        include_inactive: bool = True,
        category_id: int | None = None,
        available_only: bool = False,
    ) -> list[dict[str, Any]]:
        return self._request(
            "GET",
            "/api/v1/menu/items",
            params={
                "include_inactive": include_inactive,
                "category_id": category_id,
                "available_only": available_only,
            },
        )

    def create_menu_item(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/api/v1/menu/items", json=payload)

    def update_menu_item(self, item_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("PATCH", f"/api/v1/menu/items/{item_id}", json=payload)

    def set_menu_item_status(self, item_id: int, is_active: bool) -> dict[str, Any]:
        return self._request(
            "PATCH", f"/api/v1/menu/items/{item_id}/status", params={"is_active": is_active}
        )

    # ---------------- Orders ----------------
    def list_orders(self, status_filter: str | None = None) -> list[dict[str, Any]]:
        return self._request("GET", "/api/v1/orders", params={"status": status_filter})

    def create_order(self, table_id: int, items: list[dict[str, Any]], notes: str | None = None) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/orders",
            json={"table_id": table_id, "items": items, "notes": notes},
        )

    def add_order_items(self, order_id: int, items: list[dict[str, Any]]) -> dict[str, Any]:
        return self._request("POST", f"/api/v1/orders/{order_id}/items", json={"items": items})

    def cancel_order_item(self, order_id: int, item_id: int) -> dict[str, Any]:
        return self._request("PATCH", f"/api/v1/orders/{order_id}/items/{item_id}/cancel")

    def update_order_status(
        self, order_id: int, status_value: str, cancelled_reason: str | None = None
    ) -> dict[str, Any]:
        return self._request(
            "PATCH",
            f"/api/v1/orders/{order_id}/status",
            json={"status": status_value, "cancelled_reason": cancelled_reason},
        )

    # ---------------- Billing & Payments ----------------
    def list_bills(self, payment_status: str | None = None) -> list[dict[str, Any]]:
        return self._request("GET", "/api/v1/billing/bills", params={"payment_status": payment_status})

    def create_bill(self, order_id: int, tax_amount: str = "0.00", discount_amount: str = "0.00") -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/billing/bills",
            json={
                "order_id": order_id,
                "tax_amount": tax_amount,
                "discount_amount": discount_amount,
            },
        )

    def create_direct_bill(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/api/v1/billing/bills/direct", json=payload)

    def add_items_to_bill(self, bill_id: int, items: list[dict[str, Any]]) -> dict[str, Any]:
        return self._request(
            "POST", f"/api/v1/billing/bills/{bill_id}/add-items", json={"items": items}
        )

    def record_bill_payment(
        self, bill_id: int, amount: str, payment_method: str, reference_number: str | None = None
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/api/v1/billing/bills/{bill_id}/payments",
            json={
                "amount": amount,
                "payment_method": payment_method,
                "reference_number": reference_number,
            },
        )

    def void_bill(self, bill_id: int, reason: str) -> dict[str, Any]:
        return self._request("POST", f"/api/v1/billing/bills/{bill_id}/void", json={"reason": reason})

    def void_bill_payment(self, bill_id: int, payment_id: int, reason: str) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/api/v1/billing/bills/{bill_id}/payments/{payment_id}/void",
            json={"reason": reason},
        )

    # ---------------- Inventory ----------------
    def list_inventory_categories(self, include_inactive: bool = True) -> list[dict[str, Any]]:
        return self._request(
            "GET", "/api/v1/inventory-categories", params={"include_inactive": include_inactive}
        )

    def create_inventory_category(self, name: str, description: str | None = None) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/inventory-categories",
            json={"name": name, "description": description},
        )

    def set_inventory_category_status(self, category_id: int, is_active: bool) -> dict[str, Any]:
        return self._request(
            "PATCH",
            f"/api/v1/inventory-categories/{category_id}/status",
            params={"is_active": is_active},
        )

    def list_inventory_purchases(self, include_void: bool = True) -> list[dict[str, Any]]:
        return self._request(
            "GET", "/api/v1/inventory-purchases", params={"include_void": include_void}
        )

    def create_inventory_purchase(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/api/v1/inventory-purchases", json=payload)

    def void_inventory_purchase(self, purchase_id: int, reason: str) -> dict[str, Any]:
        return self._request(
            "POST", f"/api/v1/inventory-purchases/{purchase_id}/void", json={"reason": reason}
        )

    # ---------------- Employees, Salaries & Payments ----------------
    def list_employees(self, include_inactive: bool = True) -> list[dict[str, Any]]:
        return self._request("GET", "/api/v1/employees", params={"include_inactive": include_inactive})

    def create_employee(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/api/v1/employees", json=payload)

    def update_employee(self, employee_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("PATCH", f"/api/v1/employees/{employee_id}", json=payload)

    def set_employee_status(self, employee_id: int, is_active: bool) -> dict[str, Any]:
        return self._request(
            "PATCH", f"/api/v1/employees/{employee_id}/status", params={"is_active": is_active}
        )

    def set_employee_app_access(
        self,
        employee_id: int,
        grant_access: bool,
        username: str | None = None,
        password: str | None = None,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/api/v1/employees/{employee_id}/app-access",
            json={
                "grant_access": grant_access,
                "username": username,
                "password": password,
            },
        )

    def get_salary_history(self, employee_id: int) -> list[dict[str, Any]]:
        return self._request("GET", f"/api/v1/employee-salaries/{employee_id}")

    def add_salary_revision(self, employee_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", f"/api/v1/employee-salaries/{employee_id}", json=payload)

    def get_monthly_salary_summary(self, employee_id: int, year: int, month: int) -> dict[str, Any]:
        return self._request(
            "GET",
            "/api/v1/employee-payments/summary",
            params={"employee_id": employee_id, "year": year, "month": month},
        )

    def create_employee_payment(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/api/v1/employee-payments", json=payload)

    def void_employee_payment(self, payment_id: int, reason: str) -> dict[str, Any]:
        return self._request(
            "POST", f"/api/v1/employee-payments/{payment_id}/void", json={"reason": reason}
        )

    # ---------------- Reports ----------------
    def get_dashboard_overview(
        self, period: str, start_date: str | None = None, end_date: str | None = None
    ) -> dict[str, Any]:
        return self._request(
            "GET",
            "/api/v1/reports/overview",
            params={"period": period, "start_date": start_date, "end_date": end_date},
        )

    def get_menu_sales(
        self, period: str, start_date: str | None = None, end_date: str | None = None
    ) -> dict[str, Any]:
        return self._request(
            "GET",
            "/api/v1/reports/menu-sales",
            params={"period": period, "start_date": start_date, "end_date": end_date},
        )

    def get_category_expenditure(
        self, period: str, start_date: str | None = None, end_date: str | None = None
    ) -> dict[str, Any]:
        return self._request(
            "GET",
            "/api/v1/reports/category-expenditure",
            params={"period": period, "start_date": start_date, "end_date": end_date},
        )

    def get_profit_loss_series(
        self, period: str, start_date: str | None = None, end_date: str | None = None
    ) -> dict[str, Any]:
        return self._request(
            "GET",
            "/api/v1/reports/profit-loss-series",
            params={"period": period, "start_date": start_date, "end_date": end_date},
        )
