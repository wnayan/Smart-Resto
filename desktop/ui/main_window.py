from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from api.client import ApiClient
from ui.i18n import i18n, tr
from ui.views.billing_view import BillingView
from ui.views.dashboard_view import DashboardView
from ui.views.inventory_view import InventoryView
from ui.views.menu_view import MenuView
from ui.views.orders_pos_view import OrdersPosView
from ui.views.staff_view import StaffView
from ui.views.tables_view import TablesView
from ui.widgets import LanguageToggleWidget


class MainWindow(QMainWindow):
    """Role-adaptive Desktop Main Window supporting ADMIN and CASHIER with live i18n."""

    logout_requested = Signal()

    def __init__(self, api_client: ApiClient, parent=None) -> None:
        super().__init__(parent)
        self.api_client = api_client
        user = api_client.user or {}
        self._username = user.get("username", "User")
        self._role = api_client.role
        self.resize(1280, 820)

        root = QWidget()
        self.setCentralWidget(root)
        main_layout = QHBoxLayout(root)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # ---- Sidebar ----
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(235)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(0, 0, 0, 14)
        sb_layout.setSpacing(2)

        self.lbl_title = QLabel()
        self.lbl_title.setObjectName("SidebarTitle")
        self.lbl_sub = QLabel(f"{self._username} • {self._role}")
        self.lbl_sub.setObjectName("SidebarSubtitle")
        sb_layout.addWidget(self.lbl_title)
        sb_layout.addWidget(self.lbl_sub)

        self.stack = QStackedWidget()
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self._views: list[QWidget] = []
        self._nav_items: list[tuple[str, str, QPushButton]] = []

        if api_client.is_admin:
            sections: list[tuple[str, str, QWidget]] = [
                ("nav_dashboard", "📊", DashboardView(api_client)),
                ("nav_orders", "🧾", OrdersPosView(api_client)),
                ("nav_billing", "💳", BillingView(api_client)),
                ("nav_tables", "🍽️", TablesView(api_client)),
                ("nav_menu", "📋", MenuView(api_client)),
                ("nav_inventory", "📦", InventoryView(api_client)),
                ("nav_staff", "👥", StaffView(api_client)),
            ]
        else:
            sections = [
                ("nav_orders", "🧾", OrdersPosView(api_client)),
                ("nav_billing", "💳", BillingView(api_client)),
                ("nav_tables", "🍽️", TablesView(api_client)),
            ]

        for idx, (tr_key, icon, view) in enumerate(sections):
            btn = QPushButton()
            btn.setObjectName("NavButton")
            btn.setCheckable(True)
            btn.clicked.connect(lambda _checked, i=idx: self._switch_page(i))
            self.nav_group.addButton(btn, idx)
            sb_layout.addWidget(btn)
            self.stack.addWidget(view)
            self._views.append(view)
            self._nav_items.append((tr_key, icon, btn))

        sb_layout.addStretch()

        self.logout_btn = QPushButton()
        self.logout_btn.setObjectName("DangerBtn")
        self.logout_btn.setStyleSheet("margin: 0 12px;")
        self.logout_btn.clicked.connect(self._handle_logout)
        sb_layout.addWidget(self.logout_btn)

        # ---- Right Content Area with Persistent Top Bar (Language Toggle on every page) ----
        right_container = QWidget()
        right_layout = QVBoxLayout(right_container)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        top_bar = QFrame()
        top_bar.setStyleSheet("background-color: #ffffff; border-bottom: 1px solid #e2e8f0;")
        tb_layout = QHBoxLayout(top_bar)
        tb_layout.setContentsMargins(20, 10, 20, 10)
        self.page_breadcrumb = QLabel()
        self.page_breadcrumb.setStyleSheet(
            "color: #312e81; background-color: #eef2ff; padding: 5px 12px; "
            "border-radius: 6px; font-weight: 700;"
        )
        tb_layout.addWidget(self.page_breadcrumb)
        tb_layout.addStretch()
        self.lang_toggle = LanguageToggleWidget()
        tb_layout.addWidget(self.lang_toggle)

        right_layout.addWidget(top_bar)
        right_layout.addWidget(self.stack, 1)

        main_layout.addWidget(sidebar)
        main_layout.addWidget(right_container, 1)

        i18n.language_changed.connect(self.apply_translations)
        self.apply_translations()

        if self._nav_items:
            self._nav_items[0][2].setChecked(True)
            self._switch_page(0)

    def apply_translations(self) -> None:
        self.setWindowTitle(f"{tr('app_name')} — {self._username} ({self._role})")
        self.lbl_title.setText(tr("app_name"))
        self.logout_btn.setText(tr("sign_out"))
        for tr_key, icon, btn in self._nav_items:
            btn.setText(f" {icon}  {tr(tr_key)}")
        current_idx = self.stack.currentIndex()
        if 0 <= current_idx < len(self._nav_items):
            self.page_breadcrumb.setText(tr(self._nav_items[current_idx][0]))

    def _switch_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        if 0 <= index < len(self._nav_items):
            self.page_breadcrumb.setText(tr(self._nav_items[index][0]))
        view = self._views[index]
        if hasattr(view, "refresh_data"):
            view.refresh_data()

    def _handle_logout(self) -> None:
        self.api_client.logout()
        self.logout_requested.emit()
        self.close()
