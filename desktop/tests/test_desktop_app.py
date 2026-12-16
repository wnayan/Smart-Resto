import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import httpx
from PySide6.QtWidgets import QApplication

from api.client import ApiClient
from ui.i18n import i18n
from ui.login_dialog import LoginDialog
from ui.main_window import MainWindow
from ui.styles import apply_theme_for_language


def _mock_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/v1/auth/login" and request.method == "POST":
            body = json.loads(request.content.decode("utf-8"))
            username = body["username"]
            role_map = {"admin": "ADMIN", "cashier1": "CASHIER", "waiter1": "WAITER"}
            role = role_map.get(username, "WAITER")
            return httpx.Response(
                200,
                json={
                    "access_token": f"token-{username}",
                    "token_type": "bearer",
                    "expires_in_minutes": 720,
                    "user_id": 1,
                    "username": username,
                    "role": role,
                    "employee_id": None if role == "ADMIN" else 2,
                },
            )
        if path == "/api/v1/reports/overview":
            return httpx.Response(
                200,
                json={
                    "period": "monthly",
                    "start_date": "2026-12-01",
                    "end_date": "2026-12-31",
                    "total_billed_sales": "0.00",
                    "total_collected_revenue": "0.00",
                    "total_inventory_expenditure": "0.00",
                    "total_employee_payments": "0.00",
                    "net_profit_loss": "0.00",
                },
            )
        if path in ("/api/v1/reports/menu-sales",):
            return httpx.Response(
                200,
                json={
                    "period": "monthly",
                    "start_date": "2026-12-01",
                    "end_date": "2026-12-31",
                    "total_sales": "250.00",
                    "items": [
                        {"menu_item_id": 1, "item_name": "Paneer Tikka", "quantity_sold": 12, "total_sales": "180.00"},
                        {"menu_item_id": 2, "item_name": "Masala Chai", "quantity_sold": 20, "total_sales": "70.00"},
                    ],
                },
            )
        if path == "/api/v1/reports/profit-loss-series":
            return httpx.Response(
                200,
                json={
                    "period": "monthly",
                    "start_date": "2026-12-01",
                    "end_date": "2026-12-31",
                    "points": [
                        {"label": "W1 (1-7)", "sales": "500.00", "expenses": "300.00", "profit": "200.00", "loss": "0.00"},
                        {"label": "W2 (8-14)", "sales": "200.00", "expenses": "350.00", "profit": "0.00", "loss": "150.00"},
                    ],
                },
            )
        if path in ("/api/v1/reports/category-expenditure",):
            return httpx.Response(
                200,
                json={
                    "period": "monthly",
                    "start_date": "2026-12-01",
                    "end_date": "2026-12-31",
                    "total_expenditure": "0.00",
                    "categories": [],
                },
            )
        return httpx.Response(200, json=[])

    return httpx.MockTransport(handler)


def _make_mock_client() -> ApiClient:
    http_client = httpx.Client(base_url="http://mockserver", transport=_mock_transport())
    return ApiClient(base_url="http://mockserver", http_client=http_client)


def test_desktop_admin_cashier_and_waiter_block() -> None:
    qt_app = QApplication.instance() or QApplication([])
    i18n.set_language("en")

    # 1. Admin -> 7 sections
    admin_client = _make_mock_client()
    a_dlg = LoginDialog(admin_client)
    a_dlg.username_input.setText("admin")
    a_dlg.password_input.setText("Admin@123")
    a_dlg._handle_login()
    assert admin_client.is_admin is True
    a_win = MainWindow(admin_client)
    assert len(a_win._views) == 7
    a_win.close()

    # 2. Cashier -> 3 sections
    cashier_client = _make_mock_client()
    c_dlg = LoginDialog(cashier_client)
    c_dlg.username_input.setText("cashier1")
    c_dlg.password_input.setText("Password123")
    c_dlg._handle_login()
    assert cashier_client.role == "CASHIER"
    c_win = MainWindow(cashier_client)
    assert len(c_win._views) == 3
    c_win.close()

    # 3. Waiter -> blocked from Desktop
    waiter_client = _make_mock_client()
    w_dlg = LoginDialog(waiter_client)
    w_dlg.username_input.setText("waiter1")
    w_dlg.password_input.setText("Password123")
    w_dlg._handle_login()
    assert waiter_client.token is None
    assert "ADMIN and CASHIER" in w_dlg.error_label.text()

    qt_app.processEvents()


def test_marathi_and_english_toggle_across_pages() -> None:
    qt_app = QApplication.instance() or QApplication([])
    i18n.set_language("en")
    apply_theme_for_language(qt_app, "en")
    i18n.language_changed.connect(lambda lang: apply_theme_for_language(qt_app, lang))

    client = _make_mock_client()
    dlg = LoginDialog(client)
    assert dlg.login_btn.text() == "Sign In"

    # Toggle to Marathi on Login screen -> switches to Nirmala UI font
    dlg.lang_toggle.btn_mr.click()
    assert i18n.language == "mr"
    assert qt_app.font().family() == "Nirmala UI"
    assert dlg.login_btn.text() == "लॉगिन करा"

    # Log in as Admin and verify MainWindow + persistent toggle + pages in Marathi
    dlg.username_input.setText("admin")
    dlg.password_input.setText("Admin@123")
    dlg._handle_login()

    win = MainWindow(client)
    assert win.lang_toggle.isVisibleTo(win) or not win.lang_toggle.isHidden()
    assert win.logout_btn.text() == "बाहेर पडा"
    assert "डॅशबोर्ड आणि अहवाल" in win._nav_items[0][2].text()
    assert len(win._views[0].pl_chart._points) == 2
    assert len(win._views[0].top_chart._items) == 2

    # Switch to Orders & POS page while in Marathi
    win._switch_page(1)
    assert win.page_breadcrumb.text() == "ऑर्डर आणि POS"

    # Toggle back to English from inside the page
    win.lang_toggle.btn_en.click()
    assert i18n.language == "en"
    assert win.page_breadcrumb.text() == "Orders & POS"
    assert win.logout_btn.text() == "Sign Out"

    win.close()
    qt_app.processEvents()


def test_smart_table_styling_and_column_modes() -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QHeaderView, QTableWidget

    from ui.widgets import set_table_rows, setup_table

    qt_app = QApplication.instance() or QApplication([])
    table = QTableWidget()
    setup_table(
        table,
        ["ID", "Item", "Qty", "Amount", "Status"],
        stretch_cols=[1],
        compact_cols=[0, 2, 3, 4],
    )

    assert table.showGrid() is False
    assert table.verticalHeader().defaultSectionSize() == 40
    assert table.horizontalHeader().sectionResizeMode(1) == QHeaderView.ResizeMode.Stretch
    assert table.horizontalHeader().sectionResizeMode(0) == QHeaderView.ResizeMode.ResizeToContents
    assert table.horizontalHeader().sectionResizeMode(4) == QHeaderView.ResizeMode.ResizeToContents

    set_table_rows(
        table,
        [
            [1, "Paneer Tikka", 2, "360.00", "PAID"],
            [2, "Masala Chai", 1, "35.00", "PENDING"],
            [3, "Cold Coffee", 1, "90.00", "CANCELLED"],
        ],
    )

    # Numeric column right-aligned, ID centered, status color-coded
    assert table.item(0, 0).textAlignment() == Qt.AlignmentFlag.AlignCenter
    assert table.item(0, 3).textAlignment() == (Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    assert table.item(0, 4).foreground().color().name() == "#15803d"
    assert table.item(1, 4).foreground().color().name() == "#b45309"
    assert table.item(2, 4).foreground().color().name() == "#b91c1c"
    assert table.item(0, 1).toolTip() == "Paneer Tikka"
    qt_app.processEvents()
