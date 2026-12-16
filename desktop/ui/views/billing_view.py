from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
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


class _DirectBillDialog(QDialog):
    def __init__(self, tables: list[dict], menu_items: list[dict], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("quick_order_bill"))
        self.setMinimumSize(520, 480)
        self._menu_items = menu_items
        self._cart: list[dict] = []

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.table_combo = QComboBox()
        for t in tables:
            self.table_combo.addItem(f"{t['table_number']} ({t['status']})", t["id"])

        self.menu_combo = QComboBox()
        for m in menu_items:
            self.menu_combo.addItem(f"{m['name']} — {m['price']}", m["id"])

        self.qty_spin = QSpinBox()
        self.qty_spin.setRange(1, 100)

        item_row = QHBoxLayout()
        item_row.addWidget(self.menu_combo, 1)
        item_row.addWidget(self.qty_spin)
        add_btn = QPushButton(tr("add_to_cart"))
        add_btn.clicked.connect(self._add_item)
        item_row.addWidget(add_btn)

        form.addRow(tr("active_table"), self.table_combo)
        form.addRow(tr("menu_item"), item_row)
        layout.addLayout(form)

        self.cart_table = QTableWidget()
        setup_table(
            self.cart_table,
            [tr("col_item"), tr("col_unit_price"), tr("col_qty"), tr("col_line_total")],
            stretch_cols=[0],
            compact_cols=[1, 2, 3],
        )
        layout.addWidget(self.cart_table, 1)

        totals_form = QFormLayout()
        self.tax_spin = QDoubleSpinBox()
        self.tax_spin.setRange(0, 999999.99)
        self.tax_spin.setDecimals(2)
        self.disc_spin = QDoubleSpinBox()
        self.disc_spin.setRange(0, 999999.99)
        self.disc_spin.setDecimals(2)
        self.pay_now_cb = QCheckBox(tr("record_pay_now"))
        self.pay_now_cb.setChecked(True)
        self.pay_amount_spin = QDoubleSpinBox()
        self.pay_amount_spin.setRange(0.01, 9999999.99)
        self.pay_amount_spin.setDecimals(2)
        self.pay_method_combo = QComboBox()
        self.pay_method_combo.addItems(["CASH", "CARD", "UPI", "BANK_TRANSFER", "OTHER"])

        self.pay_now_cb.toggled.connect(self.pay_amount_spin.setEnabled)
        self.pay_now_cb.toggled.connect(self.pay_method_combo.setEnabled)
        self.tax_spin.valueChanged.connect(self._sync_default_pay_amount)
        self.disc_spin.valueChanged.connect(self._sync_default_pay_amount)

        totals_form.addRow(tr("tax_amount"), self.tax_spin)
        totals_form.addRow(tr("discount_amount"), self.disc_spin)
        totals_form.addRow("", self.pay_now_cb)
        totals_form.addRow(tr("payment_amount"), self.pay_amount_spin)
        totals_form.addRow(tr("payment_method"), self.pay_method_combo)
        layout.addLayout(totals_form)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def _add_item(self) -> None:
        item_id = self.menu_combo.currentData()
        if item_id is None:
            return
        m = next((x for x in self._menu_items if x["id"] == item_id), None)
        if not m:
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
                    "name": m["name"],
                    "price": float(m["price"]),
                    "quantity": qty,
                }
            )
        set_table_rows(
            self.cart_table,
            [
                [c["name"], f"{c['price']:.2f}", c["quantity"], f"{c['price'] * c['quantity']:.2f}"]
                for c in self._cart
            ],
        )
        self._sync_default_pay_amount()

    def _sync_default_pay_amount(self) -> None:
        subtotal = sum(c["price"] * c["quantity"] for c in self._cart)
        total = max(0.01, subtotal + self.tax_spin.value() - self.disc_spin.value())
        self.pay_amount_spin.setValue(total)


class _AddItemsToBillDialog(QDialog):
    def __init__(self, bill_number: str, menu_items: list[dict], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{tr('add_items_bill')} — {bill_number}")
        self.setMinimumSize(460, 360)
        self._menu_items = menu_items
        self._cart: list[dict] = []

        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        self.menu_combo = QComboBox()
        for m in menu_items:
            self.menu_combo.addItem(f"{m['name']} — {m['price']}", m["id"])
        self.qty_spin = QSpinBox()
        self.qty_spin.setRange(1, 100)
        add_btn = QPushButton(tr("add_to_cart"))
        add_btn.clicked.connect(self._add_item)
        row.addWidget(self.menu_combo, 1)
        row.addWidget(self.qty_spin)
        row.addWidget(add_btn)
        layout.addLayout(row)

        self.cart_table = QTableWidget()
        setup_table(
            self.cart_table,
            [tr("col_item"), tr("col_unit_price"), tr("col_qty"), tr("col_line_total")],
            stretch_cols=[0],
            compact_cols=[1, 2, 3],
        )
        layout.addWidget(self.cart_table, 1)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def _add_item(self) -> None:
        item_id = self.menu_combo.currentData()
        if item_id is None:
            return
        m = next((x for x in self._menu_items if x["id"] == item_id), None)
        if not m:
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
                    "name": m["name"],
                    "price": float(m["price"]),
                    "quantity": qty,
                }
            )
        set_table_rows(
            self.cart_table,
            [
                [c["name"], f"{c['price']:.2f}", c["quantity"], f"{c['price'] * c['quantity']:.2f}"]
                for c in self._cart
            ],
        )


class _PaymentDialog(QDialog):
    def __init__(self, bill_number: str, balance_due: float, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{tr('record_payment')} — {bill_number}")
        self.setFixedWidth(360)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.amount_spin = QDoubleSpinBox()
        self.amount_spin.setRange(0.01, max(0.01, balance_due))
        self.amount_spin.setDecimals(2)
        self.amount_spin.setValue(max(0.01, balance_due))
        self.method_combo = QComboBox()
        self.method_combo.addItems(["CASH", "CARD", "UPI", "BANK_TRANSFER", "OTHER"])
        self.ref_edit = QLineEdit()
        form.addRow(tr("payment_amount"), self.amount_spin)
        form.addRow(tr("payment_method"), self.method_combo)
        form.addRow(tr("reference_no"), self.ref_edit)
        layout.addLayout(form)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)


class BillingView(QWidget):
    """Billing & Payments view for Cashier and Admin with live i18n."""

    def __init__(self, api_client: ApiClient, parent=None) -> None:
        super().__init__(parent)
        self.api_client = api_client
        self._bills: list[dict] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        header = QHBoxLayout()
        self.title_lbl = QLabel()
        self.title_lbl.setObjectName("PageTitle")
        header.addWidget(self.title_lbl)
        header.addStretch()

        self.status_lbl = QLabel()
        self.status_filter = QComboBox()
        self.status_filter.addItems(["ALL", "UNPAID", "PARTIAL", "PAID", "VOID"])
        self.status_filter.currentTextChanged.connect(self.refresh_data)
        header.addWidget(self.status_lbl)
        header.addWidget(self.status_filter)

        self.pay_btn = QPushButton()
        self.pay_btn.clicked.connect(self._record_payment)
        header.addWidget(self.pay_btn)

        self.quick_bill_btn = QPushButton()
        self.quick_bill_btn.clicked.connect(self._quick_order_and_bill)
        header.addWidget(self.quick_bill_btn)

        self.add_items_btn = QPushButton()
        self.add_items_btn.setObjectName("SecondaryBtn")
        self.add_items_btn.clicked.connect(self._add_items_to_bill)
        header.addWidget(self.add_items_btn)

        self.void_bill_btn = QPushButton()
        self.void_bill_btn.setObjectName("DangerBtn")
        self.void_bill_btn.clicked.connect(self._void_bill)
        self.void_bill_btn.setVisible(self.api_client.is_admin)
        header.addWidget(self.void_bill_btn)

        self.refresh_btn = QPushButton()
        self.refresh_btn.setObjectName("SecondaryBtn")
        self.refresh_btn.clicked.connect(self.refresh_data)
        header.addWidget(self.refresh_btn)
        layout.addLayout(header)

        splitter = QSplitter(Qt.Orientation.Vertical)

        self.bills_table = QTableWidget()
        setup_table(
            self.bills_table,
            [""] * 10,
            stretch_cols=[1],
            compact_cols=[0, 2, 3, 4, 5, 6, 7, 8, 9],
        )
        self.bills_table.itemSelectionChanged.connect(self._on_bill_selected)
        splitter.addWidget(self.bills_table)

        bottom = QWidget()
        bl = QVBoxLayout(bottom)
        bl.setContentsMargins(0, 6, 0, 0)
        b_hdr = QHBoxLayout()
        self.payments_lbl = QLabel()
        b_hdr.addWidget(self.payments_lbl)
        b_hdr.addStretch()
        self.void_pay_btn = QPushButton()
        self.void_pay_btn.setObjectName("DangerBtn")
        self.void_pay_btn.clicked.connect(self._void_payment)
        self.void_pay_btn.setVisible(self.api_client.is_admin)
        b_hdr.addWidget(self.void_pay_btn)
        bl.addLayout(b_hdr)

        self.payments_table = QTableWidget()
        setup_table(
            self.payments_table,
            [""] * 6,
            stretch_cols=[3, 5],
            compact_cols=[0, 1, 2, 4],
        )
        bl.addWidget(self.payments_table)
        splitter.addWidget(bottom)

        layout.addWidget(splitter, 1)

        i18n.language_changed.connect(self.apply_translations)
        self.apply_translations()

    def apply_translations(self) -> None:
        self.title_lbl.setText(tr("billing_title"))
        self.status_lbl.setText(tr("status") + ":")
        self.pay_btn.setText(tr("record_payment"))
        self.quick_bill_btn.setText(tr("quick_order_bill"))
        self.add_items_btn.setText(tr("add_items_bill"))
        self.void_bill_btn.setText(tr("void_bill"))
        self.refresh_btn.setText(tr("refresh"))
        self.payments_lbl.setText(tr("payments_for_bill"))
        self.void_pay_btn.setText(tr("void_payment"))

        self.bills_table.setHorizontalHeaderLabels(
            [
                tr("col_id"),
                tr("col_bill_no"),
                tr("col_order_id"),
                tr("col_subtotal"),
                tr("col_tax"),
                tr("col_discount"),
                tr("col_total"),
                tr("col_paid"),
                tr("col_due"),
                tr("status"),
            ]
        )
        self.payments_table.setHorizontalHeaderLabels(
            [
                tr("col_id"),
                tr("col_amount_paid"),
                tr("col_method"),
                tr("col_ref"),
                tr("status"),
                tr("col_paid_at"),
            ]
        )

    def refresh_data(self) -> None:
        flt = self.status_filter.currentText()
        status_param = None if flt == "ALL" else flt
        try:
            self._bills = self.api_client.list_bills(payment_status=status_param)
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)
            return

        set_table_rows(
            self.bills_table,
            [
                [
                    b["id"],
                    b["bill_number"],
                    b["order_id"],
                    b["subtotal"],
                    b["tax_amount"],
                    b["discount_amount"],
                    b["total_amount"],
                    b["paid_amount"],
                    b["balance_due"],
                    b["payment_status"],
                ]
                for b in self._bills
            ],
        )
        self._on_bill_selected()

    def _selected_bill(self) -> dict | None:
        row = self.bills_table.currentRow()
        if row < 0 or row >= len(self._bills):
            return None
        return self._bills[row]

    def _on_bill_selected(self) -> None:
        bill = self._selected_bill()
        if not bill:
            set_table_rows(self.payments_table, [])
            return
        set_table_rows(
            self.payments_table,
            [
                [
                    p["id"],
                    p["amount"],
                    p["payment_method"],
                    p.get("reference_number") or "",
                    p["status"],
                    p["paid_at"],
                ]
                for p in bill.get("payments", [])
            ],
        )

    def _record_payment(self) -> None:
        bill = self._selected_bill()
        if not bill:
            show_error(self, tr("selection_required"), tr("selection_required"))
            return
        due = float(bill["balance_due"])
        if due <= 0:
            show_info(self, tr("success"), bill["payment_status"])
            return
        dlg = _PaymentDialog(bill["bill_number"], due, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.api_client.record_bill_payment(
                bill["id"],
                f"{dlg.amount_spin.value():.2f}",
                dlg.method_combo.currentText(),
                dlg.ref_edit.text().strip() or None,
            )
            self.refresh_data()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)

    def _quick_order_and_bill(self) -> None:
        try:
            tables = self.api_client.list_tables(include_inactive=False)
            menu_items = self.api_client.list_menu_items(include_inactive=False, available_only=True)
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)
            return
        if not tables or not menu_items:
            show_error(self, tr("error"), tr("selection_required"))
            return

        dlg = _DirectBillDialog(tables, menu_items, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        if not dlg._cart:  # noqa: SLF001
            show_error(self, tr("error"), tr("selection_required"))
            return

        payload: dict = {
            "table_id": dlg.table_combo.currentData(),
            "items": [
                {"menu_item_id": c["menu_item_id"], "quantity": c["quantity"]}
                for c in dlg._cart  # noqa: SLF001
            ],
            "tax_amount": f"{dlg.tax_spin.value():.2f}",
            "discount_amount": f"{dlg.disc_spin.value():.2f}",
        }
        if dlg.pay_now_cb.isChecked():
            payload["payment_amount"] = f"{dlg.pay_amount_spin.value():.2f}"
            payload["payment_method"] = dlg.pay_method_combo.currentText()

        try:
            bill = self.api_client.create_direct_bill(payload)
            self.refresh_data()
            show_info(self, tr("success"), f"{bill['bill_number']} ({bill['payment_status']})")
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)

    def _add_items_to_bill(self) -> None:
        bill = self._selected_bill()
        if not bill:
            show_error(self, tr("selection_required"), tr("selection_required"))
            return
        if bill["payment_status"] in ("PAID", "VOID"):
            show_error(self, tr("error"), bill["payment_status"])
            return
        try:
            menu_items = self.api_client.list_menu_items(include_inactive=False, available_only=True)
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)
            return

        dlg = _AddItemsToBillDialog(bill["bill_number"], menu_items, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted or not dlg._cart:  # noqa: SLF001
            return
        try:
            self.api_client.add_items_to_bill(
                bill["id"],
                [
                    {"menu_item_id": c["menu_item_id"], "quantity": c["quantity"]}
                    for c in dlg._cart  # noqa: SLF001
                ],
            )
            self.refresh_data()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)

    def _void_bill(self) -> None:
        bill = self._selected_bill()
        if not bill:
            show_error(self, tr("selection_required"), tr("selection_required"))
            return
        reason, ok = QInputDialog.getText(self, tr("void_bill"), tr("reason") + ":")
        if not ok or not reason.strip():
            return
        try:
            self.api_client.void_bill(bill["id"], reason.strip())
            self.refresh_data()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)

    def _void_payment(self) -> None:
        bill = self._selected_bill()
        if not bill:
            return
        p_row = self.payments_table.currentRow()
        payments = bill.get("payments", [])
        if p_row < 0 or p_row >= len(payments):
            show_error(self, tr("selection_required"), tr("selection_required"))
            return
        reason, ok = QInputDialog.getText(self, tr("void_payment"), tr("reason") + ":")
        if not ok or not reason.strip():
            return
        try:
            self.api_client.void_bill_payment(bill["id"], payments[p_row]["id"], reason.strip())
            self.refresh_data()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)
