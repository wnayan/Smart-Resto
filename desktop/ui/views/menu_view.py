from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from api.client import ApiClient, ApiError
from ui.i18n import i18n, tr
from ui.widgets import set_table_rows, setup_table, show_error


class _CategoryDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("add_category"))
        self.setFixedWidth(360)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name_edit = QLineEdit()
        self.desc_edit = QLineEdit()
        self.order_spin = QSpinBox()
        self.order_spin.setRange(0, 999)
        form.addRow(tr("cat_name"), self.name_edit)
        form.addRow(tr("description") + ":", self.desc_edit)
        form.addRow(tr("display_order"), self.order_spin)
        layout.addLayout(form)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)


class _MenuItemDialog(QDialog):
    def __init__(self, categories: list[dict], existing: dict | None = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("edit_menu_item") if existing else tr("add_menu_item"))
        self.setFixedWidth(380)
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.cat_combo = QComboBox()
        for c in categories:
            if c["is_active"]:
                self.cat_combo.addItem(c["name"], c["id"])
        if existing:
            idx = self.cat_combo.findData(existing["category_id"])
            if idx >= 0:
                self.cat_combo.setCurrentIndex(idx)

        self.name_edit = QLineEdit(existing["name"] if existing else "")
        self.desc_edit = QLineEdit(existing.get("description") or "" if existing else "")
        self.price_spin = QDoubleSpinBox()
        self.price_spin.setRange(0.01, 999999.99)
        self.price_spin.setDecimals(2)
        self.price_spin.setValue(float(existing["price"]) if existing else 10.0)
        self.avail_cb = QCheckBox(tr("available_for_order"))
        self.avail_cb.setChecked(existing["is_available"] if existing else True)

        form.addRow(tr("col_category") + ":", self.cat_combo)
        form.addRow(tr("item_name"), self.name_edit)
        form.addRow(tr("description") + ":", self.desc_edit)
        form.addRow(tr("price"), self.price_spin)
        form.addRow("", self.avail_cb)
        layout.addLayout(form)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)


class MenuView(QWidget):
    """Admin Menu Management view (Categories & Items) with live i18n."""

    def __init__(self, api_client: ApiClient, parent=None) -> None:
        super().__init__(parent)
        self.api_client = api_client
        self._categories: list[dict] = []
        self._items: list[dict] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        self.title_lbl = QLabel()
        self.title_lbl.setObjectName("PageTitle")
        layout.addWidget(self.title_lbl)

        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)

        items_tab = QWidget()
        il = QVBoxLayout(items_tab)
        item_bar = QHBoxLayout()
        self.add_item_btn = QPushButton()
        self.add_item_btn.clicked.connect(self._add_item)
        self.edit_item_btn = QPushButton()
        self.edit_item_btn.setObjectName("SecondaryBtn")
        self.edit_item_btn.clicked.connect(self._edit_item)
        self.toggle_item_btn = QPushButton()
        self.toggle_item_btn.setObjectName("DangerBtn")
        self.toggle_item_btn.clicked.connect(self._toggle_item)
        self.refresh_items_btn = QPushButton()
        self.refresh_items_btn.setObjectName("SecondaryBtn")
        self.refresh_items_btn.clicked.connect(self.refresh_data)
        item_bar.addWidget(self.add_item_btn)
        item_bar.addWidget(self.edit_item_btn)
        item_bar.addWidget(self.toggle_item_btn)
        item_bar.addStretch()
        item_bar.addWidget(self.refresh_items_btn)
        il.addLayout(item_bar)

        self.items_table = QTableWidget()
        setup_table(
            self.items_table,
            ["", "", "", "", "", ""],
            stretch_cols=[1, 2],
            compact_cols=[0, 3, 4, 5],
        )
        il.addWidget(self.items_table, 1)
        self.tabs.addTab(items_tab, "")

        cat_tab = QWidget()
        cl = QVBoxLayout(cat_tab)
        cat_bar = QHBoxLayout()
        self.add_cat_btn = QPushButton()
        self.add_cat_btn.clicked.connect(self._add_category)
        self.toggle_cat_btn = QPushButton()
        self.toggle_cat_btn.setObjectName("DangerBtn")
        self.toggle_cat_btn.clicked.connect(self._toggle_category)
        cat_bar.addWidget(self.add_cat_btn)
        cat_bar.addWidget(self.toggle_cat_btn)
        cat_bar.addStretch()
        cl.addLayout(cat_bar)

        self.cats_table = QTableWidget()
        setup_table(
            self.cats_table,
            ["", "", "", "", ""],
            stretch_cols=[1, 4],
            compact_cols=[0, 2, 3],
        )
        cl.addWidget(self.cats_table, 1)
        self.tabs.addTab(cat_tab, "")

        i18n.language_changed.connect(self.apply_translations)
        self.apply_translations()

    def apply_translations(self) -> None:
        self.title_lbl.setText(tr("menu_title"))
        self.tabs.setTabText(0, tr("tab_menu_items"))
        self.tabs.setTabText(1, tr("tab_menu_cats"))
        self.add_item_btn.setText(tr("add_menu_item"))
        self.edit_item_btn.setText(tr("edit_selected"))
        self.toggle_item_btn.setText(tr("activate_deactivate"))
        self.refresh_items_btn.setText(tr("refresh"))
        self.add_cat_btn.setText(tr("add_category"))
        self.toggle_cat_btn.setText(tr("activate_deactivate"))
        self.items_table.setHorizontalHeaderLabels(
            [
                tr("col_id"),
                tr("col_name"),
                tr("col_category"),
                tr("col_price"),
                tr("col_available"),
                tr("active"),
            ]
        )
        self.cats_table.setHorizontalHeaderLabels(
            [tr("col_id"), tr("col_name"), tr("col_order"), tr("active"), tr("description")]
        )
        self._render_rows()

    def _render_rows(self) -> None:
        set_table_rows(
            self.items_table,
            [
                [
                    i["id"],
                    i["name"],
                    i["category_name"],
                    i["price"],
                    tr("yes") if i["is_available"] else tr("no"),
                    tr("yes") if i["is_active"] else tr("no"),
                ]
                for i in self._items
            ],
        )
        set_table_rows(
            self.cats_table,
            [
                [
                    c["id"],
                    c["name"],
                    c["display_order"],
                    tr("yes") if c["is_active"] else tr("no"),
                    c.get("description") or "",
                ]
                for c in self._categories
            ],
        )

    def refresh_data(self) -> None:
        try:
            self._categories = self.api_client.list_menu_categories(include_inactive=True)
            self._items = self.api_client.list_menu_items(include_inactive=True)
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)
            return
        self._render_rows()

    def _add_category(self) -> None:
        dlg = _CategoryDialog(parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.api_client.create_menu_category(
                dlg.name_edit.text().strip(),
                dlg.desc_edit.text().strip() or None,
                dlg.order_spin.value(),
            )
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
            self.api_client.set_menu_category_status(cat["id"], not cat["is_active"])
            self.refresh_data()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)

    def _add_item(self) -> None:
        if not any(c["is_active"] for c in self._categories):
            show_error(self, tr("error"), tr("cat_name"))
            return
        dlg = _MenuItemDialog(self._categories, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.api_client.create_menu_item(
                {
                    "category_id": dlg.cat_combo.currentData(),
                    "name": dlg.name_edit.text().strip(),
                    "description": dlg.desc_edit.text().strip() or None,
                    "price": f"{dlg.price_spin.value():.2f}",
                    "is_available": dlg.avail_cb.isChecked(),
                }
            )
            self.refresh_data()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)

    def _edit_item(self) -> None:
        row = self.items_table.currentRow()
        if row < 0 or row >= len(self._items):
            show_error(self, tr("selection_required"), tr("selection_required"))
            return
        item = self._items[row]
        dlg = _MenuItemDialog(self._categories, existing=item, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.api_client.update_menu_item(
                item["id"],
                {
                    "category_id": dlg.cat_combo.currentData(),
                    "name": dlg.name_edit.text().strip(),
                    "description": dlg.desc_edit.text().strip() or None,
                    "price": f"{dlg.price_spin.value():.2f}",
                    "is_available": dlg.avail_cb.isChecked(),
                },
            )
            self.refresh_data()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)

    def _toggle_item(self) -> None:
        row = self.items_table.currentRow()
        if row < 0 or row >= len(self._items):
            show_error(self, tr("selection_required"), tr("selection_required"))
            return
        item = self._items[row]
        try:
            self.api_client.set_menu_item_status(item["id"], not item["is_active"])
            self.refresh_data()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)
