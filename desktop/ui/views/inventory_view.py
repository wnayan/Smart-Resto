from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from api.client import ApiClient, ApiError
from ui.i18n import i18n, tr
from ui.widgets import set_table_rows, setup_table, show_error


class _PurchaseDialog(QDialog):
    def __init__(self, categories: list[dict], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("record_purchase"))
        self.setFixedWidth(400)
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.cat_combo = QComboBox()
        for c in categories:
            if c["is_active"]:
                self.cat_combo.addItem(c["name"], c["id"])

        self.item_edit = QLineEdit()
        self.qty_spin = QDoubleSpinBox()
        self.qty_spin.setRange(0.001, 999999.0)
        self.qty_spin.setDecimals(3)
        self.qty_spin.setValue(1.0)
        self.unit_edit = QLineEdit("kg")
        self.cost_spin = QDoubleSpinBox()
        self.cost_spin.setRange(0.0, 9999999.99)
        self.cost_spin.setDecimals(2)
        self.supplier_edit = QLineEdit()
        self.date_edit = QDateEdit(QDate.currentDate())
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("yyyy-MM-dd")

        form.addRow(tr("col_category") + ":", self.cat_combo)
        form.addRow(tr("item_name"), self.item_edit)
        form.addRow(tr("quantity"), self.qty_spin)
        form.addRow(tr("unit"), self.unit_edit)
        form.addRow(tr("unit_cost"), self.cost_spin)
        form.addRow(tr("supplier"), self.supplier_edit)
        form.addRow(tr("purchase_date"), self.date_edit)
        layout.addLayout(form)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)


class InventoryView(QWidget):
    """Admin Inventory Categories & Purchases view with live i18n."""

    def __init__(self, api_client: ApiClient, parent=None) -> None:
        super().__init__(parent)
        self.api_client = api_client
        self._categories: list[dict] = []
        self._purchases: list[dict] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        self.title_lbl = QLabel()
        self.title_lbl.setObjectName("PageTitle")
        layout.addWidget(self.title_lbl)

        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)

        p_tab = QWidget()
        pl = QVBoxLayout(p_tab)
        p_bar = QHBoxLayout()
        self.add_p_btn = QPushButton()
        self.add_p_btn.clicked.connect(self._add_purchase)
        self.void_p_btn = QPushButton()
        self.void_p_btn.setObjectName("DangerBtn")
        self.void_p_btn.clicked.connect(self._void_purchase)
        self.ref_btn = QPushButton()
        self.ref_btn.setObjectName("SecondaryBtn")
        self.ref_btn.clicked.connect(self.refresh_data)
        p_bar.addWidget(self.add_p_btn)
        p_bar.addWidget(self.void_p_btn)
        p_bar.addStretch()
        p_bar.addWidget(self.ref_btn)
        pl.addLayout(p_bar)

        self.purchases_table = QTableWidget()
        setup_table(
            self.purchases_table,
            [""] * 10,
            stretch_cols=[2, 3, 8],
            compact_cols=[0, 1, 4, 5, 6, 7, 9],
        )
        pl.addWidget(self.purchases_table, 1)
        self.tabs.addTab(p_tab, "")

        c_tab = QWidget()
        cl = QVBoxLayout(c_tab)
        c_bar = QHBoxLayout()
        self.add_c_btn = QPushButton()
        self.add_c_btn.clicked.connect(self._add_category)
        self.tog_c_btn = QPushButton()
        self.tog_c_btn.setObjectName("DangerBtn")
        self.tog_c_btn.clicked.connect(self._toggle_category)
        c_bar.addWidget(self.add_c_btn)
        c_bar.addWidget(self.tog_c_btn)
        c_bar.addStretch()
        cl.addLayout(c_bar)

        self.cats_table = QTableWidget()
        setup_table(
            self.cats_table,
            ["", "", "", ""],
            stretch_cols=[1, 3],
            compact_cols=[0, 2],
        )
        cl.addWidget(self.cats_table, 1)
        self.tabs.addTab(c_tab, "")

        i18n.language_changed.connect(self.apply_translations)
        self.apply_translations()

    def apply_translations(self) -> None:
        self.title_lbl.setText(tr("inventory_title"))
        self.tabs.setTabText(0, tr("tab_inv_purchases"))
        self.tabs.setTabText(1, tr("tab_inv_cats"))
        self.add_p_btn.setText(tr("record_purchase"))
        self.void_p_btn.setText(tr("void_purchase"))
        self.ref_btn.setText(tr("refresh"))
        self.add_c_btn.setText(tr("add_category"))
        self.tog_c_btn.setText(tr("activate_deactivate"))

        self.purchases_table.setHorizontalHeaderLabels(
            [
                tr("col_id"),
                tr("col_date"),
                tr("col_category"),
                tr("col_item"),
                tr("col_qty"),
                tr("col_unit"),
                tr("col_unit_cost"),
                tr("col_total"),
                tr("col_supplier"),
                tr("status"),
            ]
        )
        self.cats_table.setHorizontalHeaderLabels(
            [tr("col_id"), tr("col_name"), tr("active"), tr("description")]
        )
        self._render_rows()

    def _render_rows(self) -> None:
        set_table_rows(
            self.purchases_table,
            [
                [
                    p["id"],
                    p["purchase_date"],
                    p["category_name"],
                    p["item_name"],
                    p["quantity"],
                    p["unit"],
                    p["unit_cost"],
                    p["total_cost"],
                    p.get("supplier_name") or "",
                    p["status"],
                ]
                for p in self._purchases
            ],
        )
        set_table_rows(
            self.cats_table,
            [
                [
                    c["id"],
                    c["name"],
                    tr("yes") if c["is_active"] else tr("no"),
                    c.get("description") or "",
                ]
                for c in self._categories
            ],
        )

    def refresh_data(self) -> None:
        try:
            self._categories = self.api_client.list_inventory_categories(include_inactive=True)
            self._purchases = self.api_client.list_inventory_purchases(include_void=True)
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)
            return
        self._render_rows()

    def _add_category(self) -> None:
        name, ok = QInputDialog.getText(self, tr("add_category"), tr("cat_name"))
        if not ok or not name.strip():
            return
        try:
            self.api_client.create_inventory_category(name.strip())
            self.refresh_data()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)

    def _toggle_category(self) -> None:
        row = self.cats_table.currentRow()
        if row < 0 or row >= len(self._categories):
            show_error(self, tr("selection_required"), tr("selection_required"))
            return
        cat = self._categories[row]
        try:
            self.api_client.set_inventory_category_status(cat["id"], not cat["is_active"])
            self.refresh_data()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)

    def _add_purchase(self) -> None:
        if not any(c["is_active"] for c in self._categories):
            show_error(self, tr("error"), tr("cat_name"))
            return
        dlg = _PurchaseDialog(self._categories, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.api_client.create_inventory_purchase(
                {
                    "category_id": dlg.cat_combo.currentData(),
                    "item_name": dlg.item_edit.text().strip(),
                    "quantity": f"{dlg.qty_spin.value():.3f}",
                    "unit": dlg.unit_edit.text().strip(),
                    "unit_cost": f"{dlg.cost_spin.value():.2f}",
                    "supplier_name": dlg.supplier_edit.text().strip() or None,
                    "purchase_date": dlg.date_edit.date().toString("yyyy-MM-dd"),
                }
            )
            self.refresh_data()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)

    def _void_purchase(self) -> None:
        row = self.purchases_table.currentRow()
        if row < 0 or row >= len(self._purchases):
            show_error(self, tr("selection_required"), tr("selection_required"))
            return
        p = self._purchases[row]
        reason, ok = QInputDialog.getText(self, tr("void_purchase"), tr("reason") + ":")
        if not ok or not reason.strip():
            return
        try:
            self.api_client.void_inventory_purchase(p["id"], reason.strip())
            self.refresh_data()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)
