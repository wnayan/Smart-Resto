from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from api.client import ApiClient, ApiError
from ui.i18n import i18n, tr
from ui.widgets import set_table_rows, setup_table, show_error, show_info


class _GenerateBillDialog(QDialog):
    def __init__(self, order_number: str, subtotal: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{tr('generate_bill')} — {order_number}")
        self.setFixedWidth(340)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.addRow(tr("order_subtotal"), QLabel(subtotal))
        self.tax_spin = QDoubleSpinBox()
        self.tax_spin.setRange(0, 999999.99)
        self.tax_spin.setDecimals(2)
        self.disc_spin = QDoubleSpinBox()
        self.disc_spin.setRange(0, 999999.99)
        self.disc_spin.setDecimals(2)
        form.addRow(tr("tax_amount"), self.tax_spin)
        form.addRow(tr("discount_amount"), self.disc_spin)
        layout.addLayout(form)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)


class OrdersPosView(QWidget):
    """POS & Order Management view for Cashier and Admin with live i18n."""

    def __init__(self, api_client: ApiClient, parent=None) -> None:
        super().__init__(parent)
        self.api_client = api_client
        self._orders: list[dict] = []
        self._tables: list[dict] = []
        self._menu_items: list[dict] = []
        self._cart: list[dict] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        header = QHBoxLayout()
        self.title_lbl = QLabel()
        self.title_lbl.setObjectName("PageTitle")
        header.addWidget(self.title_lbl)
        header.addStretch()
        self.refresh_btn = QPushButton()
        self.refresh_btn.setObjectName("SecondaryBtn")
        self.refresh_btn.clicked.connect(self.refresh_data)
        header.addWidget(self.refresh_btn)
        layout.addLayout(header)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        left_card = QFrame()
        left_card.setObjectName("Card")
        ll = QVBoxLayout(left_card)
        self.existing_orders_lbl = QLabel()
        ll.addWidget(self.existing_orders_lbl)

        self.orders_table = QTableWidget()
        setup_table(
            self.orders_table,
            ["", "", "", "", ""],
            stretch_cols=[1, 2],
            compact_cols=[0, 3, 4],
        )
        self.orders_table.itemSelectionChanged.connect(self._on_order_selected)
        ll.addWidget(self.orders_table, 1)

        self.selected_items_lbl = QLabel()
        ll.addWidget(self.selected_items_lbl)
        self.order_items_table = QTableWidget()
        setup_table(
            self.order_items_table,
            ["", "", "", "", "", ""],
            stretch_cols=[1],
            compact_cols=[0, 2, 3, 4, 5],
        )
        ll.addWidget(self.order_items_table, 1)

        order_actions = QHBoxLayout()
        self.status_combo = QComboBox()
        self.status_combo.addItems(["PENDING", "PREPARING", "SERVED", "CANCELLED"])
        self.upd_status_btn = QPushButton()
        self.upd_status_btn.setObjectName("SecondaryBtn")
        self.upd_status_btn.clicked.connect(self._update_status)
        self.cancel_item_btn = QPushButton()
        self.cancel_item_btn.setObjectName("DangerBtn")
        self.cancel_item_btn.clicked.connect(self._cancel_selected_item)
        self.gen_bill_btn = QPushButton()
        self.gen_bill_btn.clicked.connect(self._generate_bill)

        order_actions.addWidget(self.status_combo)
        order_actions.addWidget(self.upd_status_btn)
        order_actions.addWidget(self.cancel_item_btn)
        order_actions.addWidget(self.gen_bill_btn)
        ll.addLayout(order_actions)

        right_card = QFrame()
        right_card.setObjectName("Card")
        rl = QVBoxLayout(right_card)
        self.create_order_lbl = QLabel()
        rl.addWidget(self.create_order_lbl)

        form = QFormLayout()
        self.table_combo = QComboBox()
        self.menu_combo = QComboBox()
        self.qty_spin = QSpinBox()
        self.qty_spin.setRange(1, 100)
        self.notes_edit = QLineEdit()

        self.lbl_table = QLabel()
        self.lbl_menu = QLabel()
        self.lbl_qty = QLabel()
        self.lbl_notes = QLabel()
        form.addRow(self.lbl_table, self.table_combo)
        form.addRow(self.lbl_menu, self.menu_combo)
        form.addRow(self.lbl_qty, self.qty_spin)
        form.addRow(self.lbl_notes, self.notes_edit)
        rl.addLayout(form)

        cart_btns = QHBoxLayout()
        self.add_cart_btn = QPushButton()
        self.add_cart_btn.clicked.connect(self._add_to_cart)
        self.clear_cart_btn = QPushButton()
        self.clear_cart_btn.setObjectName("SecondaryBtn")
        self.clear_cart_btn.clicked.connect(self._clear_cart)
        cart_btns.addWidget(self.add_cart_btn)
        cart_btns.addWidget(self.clear_cart_btn)
        rl.addLayout(cart_btns)

        self.cart_table = QTableWidget()
        setup_table(
            self.cart_table,
            ["", "", "", ""],
            stretch_cols=[0],
            compact_cols=[1, 2, 3],
        )
        rl.addWidget(self.cart_table, 1)

        submit_row = QHBoxLayout()
        self.submit_btn = QPushButton()
        self.submit_btn.clicked.connect(self._place_order)
        self.add_to_order_btn = QPushButton()
        self.add_to_order_btn.setObjectName("SecondaryBtn")
        self.add_to_order_btn.clicked.connect(self._add_cart_to_selected_order)
        submit_row.addWidget(self.submit_btn)
        submit_row.addWidget(self.add_to_order_btn)
        rl.addLayout(submit_row)

        splitter.addWidget(left_card)
        splitter.addWidget(right_card)
        splitter.setSizes([600, 400])
        layout.addWidget(splitter, 1)

        i18n.language_changed.connect(self.apply_translations)
        self.apply_translations()

    def apply_translations(self) -> None:
        self.title_lbl.setText(tr("orders_title"))
        self.refresh_btn.setText(tr("refresh"))
        self.existing_orders_lbl.setText(tr("existing_orders"))
        self.selected_items_lbl.setText(tr("selected_order_items"))
        self.create_order_lbl.setText(tr("create_new_order"))
        self.lbl_table.setText(tr("active_table"))
        self.lbl_menu.setText(tr("menu_item"))
        self.lbl_qty.setText(tr("quantity"))
        self.lbl_notes.setText(tr("notes") + ":")
        self.add_cart_btn.setText(tr("add_to_cart"))
        self.clear_cart_btn.setText(tr("clear_cart"))
        self.submit_btn.setText(tr("place_new_order"))
        self.add_to_order_btn.setText(tr("add_cart_to_order"))
        self.upd_status_btn.setText(tr("update_status"))
        self.cancel_item_btn.setText(tr("cancel_item"))
        self.gen_bill_btn.setText(tr("generate_bill"))

        self.orders_table.setHorizontalHeaderLabels(
            [tr("col_id"), tr("col_order_no"), tr("col_table"), tr("status"), tr("col_subtotal")]
        )
        self.order_items_table.setHorizontalHeaderLabels(
            [
                tr("col_item_id"),
                tr("col_item"),
                tr("col_price"),
                tr("col_qty"),
                tr("col_total"),
                tr("status"),
            ]
        )
        self.cart_table.setHorizontalHeaderLabels(
            [tr("col_item"), tr("col_unit_price"), tr("col_qty"), tr("col_line_total")]
        )

    def refresh_data(self) -> None:
        try:
            self._orders = self.api_client.list_orders()
            self._tables = self.api_client.list_tables(include_inactive=False)
            self._menu_items = self.api_client.list_menu_items(
                include_inactive=False, available_only=True
            )
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)
            return

        set_table_rows(
            self.orders_table,
            [
                [o["id"], o["order_number"], o["table_number"], o["status"], o["active_subtotal"]]
                for o in self._orders
            ],
        )

        self.table_combo.clear()
        for t in self._tables:
            self.table_combo.addItem(f"{t['table_number']} ({t['status']})", t["id"])

        self.menu_combo.clear()
        for m in self._menu_items:
            self.menu_combo.addItem(f"{m['name']} — {m['price']}", m["id"])

        self._on_order_selected()

    def _selected_order(self) -> dict | None:
        row = self.orders_table.currentRow()
        if row < 0 or row >= len(self._orders):
            return None
        return self._orders[row]

    def _on_order_selected(self) -> None:
        order = self._selected_order()
        if not order:
            set_table_rows(self.order_items_table, [])
            return
        set_table_rows(
            self.order_items_table,
            [
                [
                    i["id"],
                    i["item_name_snapshot"],
                    i["unit_price_snapshot"],
                    i["quantity"],
                    i["line_total"],
                    i["status"],
                ]
                for i in order.get("items", [])
            ],
        )

    def _add_to_cart(self) -> None:
        item_id = self.menu_combo.currentData()
        if item_id is None:
            show_error(self, tr("error"), tr("menu_item"))
            return
        menu_item = next((m for m in self._menu_items if m["id"] == item_id), None)
        if not menu_item:
            return
        qty = self.qty_spin.value()
        for entry in self._cart:
            if entry["menu_item_id"] == item_id:
                entry["quantity"] += qty
                break
        else:
            self._cart.append(
                {
                    "menu_item_id": item_id,
                    "name": menu_item["name"],
                    "price": float(menu_item["price"]),
                    "quantity": qty,
                }
            )
        self._refresh_cart_table()

    def _clear_cart(self) -> None:
        self._cart.clear()
        self._refresh_cart_table()

    def _refresh_cart_table(self) -> None:
        set_table_rows(
            self.cart_table,
            [
                [c["name"], f"{c['price']:.2f}", c["quantity"], f"{c['price'] * c['quantity']:.2f}"]
                for c in self._cart
            ],
        )

    def _place_order(self) -> None:
        table_id = self.table_combo.currentData()
        if table_id is None or not self._cart:
            show_error(self, tr("error"), tr("selection_required"))
            return
        try:
            self.api_client.create_order(
                table_id=table_id,
                items=[{"menu_item_id": c["menu_item_id"], "quantity": c["quantity"]} for c in self._cart],
                notes=self.notes_edit.text().strip() or None,
            )
            self._cart.clear()
            self._refresh_cart_table()
            self.notes_edit.clear()
            self.refresh_data()
            show_info(self, tr("success"), tr("place_new_order"))
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)

    def _add_cart_to_selected_order(self) -> None:
        order = self._selected_order()
        if not order or not self._cart:
            show_error(self, tr("selection_required"), tr("selection_required"))
            return
        try:
            self.api_client.add_order_items(
                order["id"],
                [{"menu_item_id": c["menu_item_id"], "quantity": c["quantity"]} for c in self._cart],
            )
            self._cart.clear()
            self._refresh_cart_table()
            self.refresh_data()
            show_info(self, tr("success"), order["order_number"])
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)

    def _update_status(self) -> None:
        order = self._selected_order()
        if not order:
            show_error(self, tr("selection_required"), tr("selection_required"))
            return
        new_status = self.status_combo.currentText()
        reason = None
        if new_status == "CANCELLED":
            text, ok = QInputDialog.getText(self, tr("cancel"), tr("reason") + ":")
            if not ok or not text.strip():
                return
            reason = text.strip()
        try:
            self.api_client.update_order_status(order["id"], new_status, reason)
            self.refresh_data()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)

    def _cancel_selected_item(self) -> None:
        order = self._selected_order()
        if not order:
            show_error(self, tr("selection_required"), tr("selection_required"))
            return
        item_row = self.order_items_table.currentRow()
        items = order.get("items", [])
        if item_row < 0 or item_row >= len(items):
            show_error(self, tr("selection_required"), tr("selection_required"))
            return
        try:
            self.api_client.cancel_order_item(order["id"], items[item_row]["id"])
            self.refresh_data()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)

    def _generate_bill(self) -> None:
        order = self._selected_order()
        if not order:
            show_error(self, tr("selection_required"), tr("selection_required"))
            return
        dlg = _GenerateBillDialog(order["order_number"], str(order["active_subtotal"]), parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            bill = self.api_client.create_bill(
                order["id"],
                f"{dlg.tax_spin.value():.2f}",
                f"{dlg.disc_spin.value():.2f}",
            )
            self.refresh_data()
            show_info(self, tr("success"), f"{bill['bill_number']} — {bill['total_amount']}")
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)
