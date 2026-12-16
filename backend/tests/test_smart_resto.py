from datetime import date

from fastapi.testclient import TestClient

from app.core.config import get_settings
from tests.conftest import auth_headers


def _login_admin(client: TestClient) -> str:
    settings = get_settings()
    resp = client.post(
        "/api/v1/auth/login",
        json={
            "username": settings.DEFAULT_ADMIN_USERNAME,
            "password": settings.DEFAULT_ADMIN_PASSWORD,
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_swagger_docs_and_openapi_tags(client: TestClient) -> None:
    docs_resp = client.get("/docs")
    assert docs_resp.status_code == 200

    openapi = client.get("/api/v1/openapi.json")
    # Default FastAPI openapi.json is at /openapi.json
    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200
    spec = openapi.json()

    expected_tags = {
        "Authentication",
        "Users and Roles",
        "Restaurant Tables",
        "Menu Management",
        "Order Management",
        "Billing and Payments",
        "Inventory Categories",
        "Inventory Purchases",
        "Employee Management",
        "Employee Salary",
        "Employee Payments",
        "Dashboard and Reports",
    }
    tag_names = {t["name"] for t in spec.get("tags", [])}
    assert expected_tags.issubset(tag_names)
    assert "HTTPBearer" in spec["components"]["securitySchemes"]


def test_waiter_app_access_grant_and_immediate_revoke(client: TestClient) -> None:
    admin_token = _login_admin(client)
    roles = client.get("/api/v1/roles", headers=auth_headers(admin_token)).json()
    waiter_role_id = next(r["id"] for r in roles if r["name"] == "WAITER")

    # Create employee: app access must be False by default
    emp_resp = client.post(
        "/api/v1/employees",
        headers=auth_headers(admin_token),
        json={
            "employee_code": "EMP-W1",
            "full_name": "John Waiter",
            "role_id": waiter_role_id,
            "joining_date": "2026-01-01",
        },
    )
    assert emp_resp.status_code == 201, emp_resp.text
    emp = emp_resp.json()
    assert emp["has_app_access"] is False

    # Grant app access
    grant_resp = client.post(
        f"/api/v1/employees/{emp['id']}/app-access",
        headers=auth_headers(admin_token),
        json={
            "grant_access": True,
            "username": "john_waiter",
            "password": "Password123",
        },
    )
    assert grant_resp.status_code == 200, grant_resp.text
    assert grant_resp.json()["has_app_access"] is True

    # Waiter can now log in and access /auth/me
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"username": "john_waiter", "password": "Password123"},
    )
    assert login_resp.status_code == 200, login_resp.text
    waiter_token = login_resp.json()["access_token"]

    me_resp = client.get("/api/v1/auth/me", headers=auth_headers(waiter_token))
    assert me_resp.status_code == 200

    # Admin revokes waiter access -> existing token must immediately fail
    revoke_resp = client.post(
        f"/api/v1/employees/{emp['id']}/app-access",
        headers=auth_headers(admin_token),
        json={"grant_access": False},
    )
    assert revoke_resp.status_code == 200
    assert revoke_resp.json()["has_app_access"] is False

    blocked_me = client.get("/api/v1/auth/me", headers=auth_headers(waiter_token))
    assert blocked_me.status_code in (401, 403)

    blocked_login = client.post(
        "/api/v1/auth/login",
        json={"username": "john_waiter", "password": "Password123"},
    )
    assert blocked_login.status_code == 403


def test_tables_menu_orders_billing_and_price_snapshot(client: TestClient) -> None:
    admin_token = _login_admin(client)
    hdrs = auth_headers(admin_token)

    # Create table & prevent duplicate
    t1 = client.post("/api/v1/tables", headers=hdrs, json={"table_number": "T-01", "capacity": 4}).json()
    dup_t = client.post("/api/v1/tables", headers=hdrs, json={"table_number": "T-01", "capacity": 2})
    assert dup_t.status_code == 409
    assert t1["status"] == "Available"

    # Create menu category & item
    cat = client.post("/api/v1/menu/categories", headers=hdrs, json={"name": "Mains"}).json()
    item = client.post(
        "/api/v1/menu/items",
        headers=hdrs,
        json={"category_id": cat["id"], "name": "Pasta", "price": "12.50"},
    ).json()

    # Create order -> table becomes Occupied
    order = client.post(
        "/api/v1/orders",
        headers=hdrs,
        json={"table_id": t1["id"], "items": [{"menu_item_id": item["id"], "quantity": 2}]},
    ).json()
    assert order["active_subtotal"] == "25.00"

    t1_now = client.get(f"/api/v1/tables/{t1['id']}", headers=hdrs).json()
    assert t1_now["status"] == "Occupied"

    # Change menu item price and deactivate item -> historical order retains 12.50
    client.patch(f"/api/v1/menu/items/{item['id']}", headers=hdrs, json={"price": "20.00"})
    client.patch(f"/api/v1/menu/items/{item['id']}/status?is_active=false", headers=hdrs)

    hist_order = client.get(f"/api/v1/orders/{order['id']}", headers=hdrs).json()
    assert hist_order["items"][0]["unit_price_snapshot"] == "12.50"

    # Inactive item cannot be ordered
    bad_order = client.post(
        "/api/v1/orders",
        headers=hdrs,
        json={"table_id": t1["id"], "items": [{"menu_item_id": item["id"], "quantity": 1}]},
    )
    assert bad_order.status_code == 400

    # Generate bill & pay -> table returns to Available
    bill = client.post(
        "/api/v1/billing/bills",
        headers=hdrs,
        json={"order_id": order["id"], "tax_amount": "2.50", "discount_amount": "0.00"},
    ).json()
    assert bill["total_amount"] == "27.50"

    paid_bill = client.post(
        f"/api/v1/billing/bills/{bill['id']}/payments",
        headers=hdrs,
        json={"amount": "27.50", "payment_method": "CARD"},
    ).json()
    assert paid_bill["payment_status"] == "PAID"

    t1_after = client.get(f"/api/v1/tables/{t1['id']}", headers=hdrs).json()
    assert t1_after["status"] == "Available"

    # Deactivate table -> Inactive and blocked from new orders, order history remains
    deact = client.patch(f"/api/v1/tables/{t1['id']}/status?is_active=false", headers=hdrs).json()
    assert deact["status"] == "Inactive"
    blocked_order = client.post(
        "/api/v1/orders",
        headers=hdrs,
        json={"table_id": t1["id"], "items": [{"menu_item_id": item["id"], "quantity": 1}]},
    )
    assert blocked_order.status_code == 400
    assert client.get(f"/api/v1/orders/{order['id']}", headers=hdrs).status_code == 200


def test_salary_revision_and_advance_carry_forward_and_reports(client: TestClient) -> None:
    admin_token = _login_admin(client)
    hdrs = auth_headers(admin_token)

    roles = client.get("/api/v1/roles", headers=hdrs).json()
    cashier_role_id = next(r["id"] for r in roles if r["name"] == "CASHIER")

    emp = client.post(
        "/api/v1/employees",
        headers=hdrs,
        json={
            "employee_code": "EMP-C1",
            "full_name": "Alice Cashier",
            "role_id": cashier_role_id,
            "joining_date": "2026-01-01",
            "initial_monthly_salary": "1000.00",
        },
    ).json()

    # Revise salary effective March 2026
    rev = client.post(
        f"/api/v1/employee-salaries/{emp['id']}",
        headers=hdrs,
        json={"monthly_salary": "1200.00", "effective_date": "2026-03-01", "notes": "Raise"},
    )
    assert rev.status_code == 201

    # Multiple payments in Feb 2026: 600 + 700 = 1300 (1000 salary + 300 advance)
    p1 = client.post(
        "/api/v1/employee-payments",
        headers=hdrs,
        json={
            "employee_id": emp["id"],
            "payment_year": 2026,
            "payment_month": 2,
            "payment_date": "2026-02-10",
            "amount_paid": "600.00",
            "payment_method": "CASH",
        },
    ).json()
    assert p1["regular_portion"] == "600.00"
    assert p1["advance_portion"] == "0.00"

    p2 = client.post(
        "/api/v1/employee-payments",
        headers=hdrs,
        json={
            "employee_id": emp["id"],
            "payment_year": 2026,
            "payment_month": 2,
            "payment_date": "2026-02-20",
            "amount_paid": "700.00",
            "payment_method": "BANK_TRANSFER",
        },
    ).json()
    assert p2["regular_portion"] == "400.00"
    assert p2["advance_portion"] == "300.00"

    feb_summary = client.get(
        f"/api/v1/employee-payments/summary?employee_id={emp['id']}&year=2026&month=2",
        headers=hdrs,
    ).json()
    assert feb_summary["monthly_salary"] == "1000.00"
    assert feb_summary["total_paid"] == "1300.00"
    assert feb_summary["remaining_amount"] == "0.00"
    assert feb_summary["extra_payment_or_advance"] == "300.00"
    assert feb_summary["advance_carry_forward"] == "300.00"

    # March 2026: salary is 1200.00, 300.00 adjusted from Feb -> remaining 900.00
    mar_summary = client.get(
        f"/api/v1/employee-payments/summary?employee_id={emp['id']}&year=2026&month=3",
        headers=hdrs,
    ).json()
    assert mar_summary["monthly_salary"] == "1200.00"
    assert mar_summary["adjusted_from_previous_months"] == "300.00"
    assert mar_summary["remaining_amount"] == "900.00"
    assert mar_summary["final_outstanding_balance"] == "900.00"

    # Inventory category & purchase
    inv_cat = client.post("/api/v1/inventory-categories", headers=hdrs, json={"name": "Produce"}).json()
    client.post(
        "/api/v1/inventory-purchases",
        headers=hdrs,
        json={
            "category_id": inv_cat["id"],
            "item_name": "Tomatoes",
            "quantity": "10",
            "unit": "kg",
            "unit_cost": "5.00",
            "purchase_date": date.today().isoformat(),
        },
    )

    # Reports with custom & monthly filters
    overview = client.get(
        f"/api/v1/reports/overview?period=custom&start_date=2026-01-01&end_date=2026-12-31",
        headers=hdrs,
    )
    assert overview.status_code == 200
    ov = overview.json()
    assert ov["total_employee_payments"] == "1300.00"

    cat_exp = client.get("/api/v1/reports/category-expenditure?period=yearly", headers=hdrs)
    assert cat_exp.status_code == 200
    assert cat_exp.json()["total_expenditure"] == "50.00"

    pl_series = client.get("/api/v1/reports/profit-loss-series?period=monthly", headers=hdrs)
    assert pl_series.status_code == 200
    assert len(pl_series.json()["points"]) >= 4


def test_direct_bill_and_add_items_to_bill_at_payment_time(client: TestClient) -> None:
    admin_token = _login_admin(client)
    hdrs = auth_headers(admin_token)

    t1 = client.post("/api/v1/tables", headers=hdrs, json={"table_number": "T-WALK", "capacity": 2}).json()
    cat = client.post("/api/v1/menu/categories", headers=hdrs, json={"name": "Beverages"}).json()
    coffee = client.post(
        "/api/v1/menu/items",
        headers=hdrs,
        json={"category_id": cat["id"], "name": "Coffee", "price": "5.00"},
    ).json()
    cake = client.post(
        "/api/v1/menu/items",
        headers=hdrs,
        json={"category_id": cat["id"], "name": "Cake", "price": "8.00"},
    ).json()

    # 1. Admin creates direct order + partial payment in one step
    direct = client.post(
        "/api/v1/billing/bills/direct",
        headers=hdrs,
        json={
            "table_id": t1["id"],
            "items": [{"menu_item_id": coffee["id"], "quantity": 2}],
            "tax_amount": "0.00",
            "discount_amount": "0.00",
            "payment_amount": "5.00",
            "payment_method": "CASH",
        },
    )
    assert direct.status_code == 201, direct.text
    bill = direct.json()
    assert bill["total_amount"] == "10.00"
    assert bill["paid_amount"] == "5.00"
    assert bill["balance_due"] == "5.00"
    assert bill["payment_status"] == "PARTIAL"

    # 2. Add another item directly to the bill before final payment
    updated_bill = client.post(
        f"/api/v1/billing/bills/{bill['id']}/add-items",
        headers=hdrs,
        json={"items": [{"menu_item_id": cake["id"], "quantity": 1}]},
    )
    assert updated_bill.status_code == 200, updated_bill.text
    b2 = updated_bill.json()
    assert b2["subtotal"] == "18.00"
    assert b2["total_amount"] == "18.00"
    assert b2["balance_due"] == "13.00"
    assert b2["payment_status"] == "PARTIAL"

    # 3. Pay remaining balance -> PAID, and further add-items is blocked
    paid = client.post(
        f"/api/v1/billing/bills/{bill['id']}/payments",
        headers=hdrs,
        json={"amount": "13.00", "payment_method": "CARD"},
    ).json()
    assert paid["payment_status"] == "PAID"

    blocked = client.post(
        f"/api/v1/billing/bills/{bill['id']}/add-items",
        headers=hdrs,
        json={"items": [{"menu_item_id": coffee["id"], "quantity": 1}]},
    )
    assert blocked.status_code == 400

