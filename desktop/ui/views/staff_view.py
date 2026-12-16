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
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from api.client import ApiClient, ApiError
from ui.i18n import i18n, tr
from ui.widgets import make_kpi_card, set_table_rows, setup_table, show_error, show_info


class _EmployeeDialog(QDialog):
    def __init__(self, roles: list[dict], existing: dict | None = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("edit_selected") if existing else tr("add_employee"))
        self.setFixedWidth(400)
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.code_edit = QLineEdit(existing["employee_code"] if existing else "")
        self.code_edit.setEnabled(existing is None)
        self.name_edit = QLineEdit(existing["full_name"] if existing else "")
        self.phone_edit = QLineEdit(existing.get("phone") or "" if existing else "")
        self.email_edit = QLineEdit(existing.get("email") or "" if existing else "")

        self.role_combo = QComboBox()
        for r in roles:
            self.role_combo.addItem(r["name"], r["id"])
        if existing:
            idx = self.role_combo.findData(existing["role_id"])
            if idx >= 0:
                self.role_combo.setCurrentIndex(idx)

        self.join_date = QDateEdit(
            QDate.fromString(existing["joining_date"], "yyyy-MM-dd")
            if existing
            else QDate.currentDate()
        )
        self.join_date.setCalendarPopup(True)
        self.join_date.setDisplayFormat("yyyy-MM-dd")

        self.salary_spin = QDoubleSpinBox()
        self.salary_spin.setRange(0, 9999999.99)
        self.salary_spin.setDecimals(2)
        self.salary_spin.setVisible(existing is None)

        form.addRow(tr("col_code") + ":", self.code_edit)
        form.addRow(tr("col_full_name") + ":", self.name_edit)
        form.addRow("Phone:", self.phone_edit)
        form.addRow("Email:", self.email_edit)
        form.addRow(tr("col_role") + ":", self.role_combo)
        form.addRow(tr("col_join_date") + ":", self.join_date)
        if existing is None:
            form.addRow(tr("kpi_monthly_sal") + ":", self.salary_spin)
        layout.addLayout(form)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)


class _AppAccessDialog(QDialog):
    def __init__(self, emp: dict, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{tr('manage_app_access')} — {emp['full_name']}")
        self.setFixedWidth(360)
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.grant_combo = QComboBox()
        self.grant_combo.addItem(tr("yes"), True)
        self.grant_combo.addItem(tr("no"), False)
        self.grant_combo.setCurrentIndex(0 if not emp["has_app_access"] else 1)

        self.username_edit = QLineEdit(emp.get("username") or "")
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)

        form.addRow(tr("col_app_access") + ":", self.grant_combo)
        form.addRow(tr("username"), self.username_edit)
        form.addRow(tr("password"), self.password_edit)
        layout.addLayout(form)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)


class _SalaryRevisionDialog(QDialog):
    def __init__(self, emp_name: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{tr('add_salary_rev')} — {emp_name}")
        self.setFixedWidth(360)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.amount_spin = QDoubleSpinBox()
        self.amount_spin.setRange(0, 9999999.99)
        self.amount_spin.setDecimals(2)
        self.eff_date = QDateEdit(QDate.currentDate())
        self.eff_date.setCalendarPopup(True)
        self.eff_date.setDisplayFormat("yyyy-MM-dd")
        self.notes_edit = QLineEdit()
        form.addRow(tr("col_monthly_sal") + ":", self.amount_spin)
        form.addRow(tr("col_eff_date") + ":", self.eff_date)
        form.addRow(tr("notes") + ":", self.notes_edit)
        layout.addLayout(form)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)


class _EmpPaymentDialog(QDialog):
    def __init__(self, emp_name: str, year: int, month: int, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{tr('record_emp_pay')} — {emp_name} ({year}-{month:02d})")
        self.setFixedWidth(360)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.amount_spin = QDoubleSpinBox()
        self.amount_spin.setRange(0.01, 9999999.99)
        self.amount_spin.setDecimals(2)
        self.pay_date = QDateEdit(QDate.currentDate())
        self.pay_date.setCalendarPopup(True)
        self.pay_date.setDisplayFormat("yyyy-MM-dd")
        self.method_combo = QComboBox()
        self.method_combo.addItems(["CASH", "BANK_TRANSFER", "UPI", "CARD", "OTHER"])
        self.notes_edit = QLineEdit()
        form.addRow(tr("col_amount_paid") + ":", self.amount_spin)
        form.addRow(tr("col_date") + ":", self.pay_date)
        form.addRow(tr("payment_method"), self.method_combo)
        form.addRow(tr("notes") + ":", self.notes_edit)
        layout.addLayout(form)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)


class StaffView(QWidget):
    """Admin Employee Management, Salary Revisions & Advance-Adjusted Payroll view with live i18n."""

    def __init__(self, api_client: ApiClient, parent=None) -> None:
        super().__init__(parent)
        self.api_client = api_client
        self._roles: list[dict] = []
        self._employees: list[dict] = []
        self._summary_payments: list[dict] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        self.title_lbl = QLabel()
        self.title_lbl.setObjectName("PageTitle")
        layout.addWidget(self.title_lbl)

        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)

        # ---- Tab 1: Employees ----
        emp_tab = QWidget()
        el = QVBoxLayout(emp_tab)
        e_bar = QHBoxLayout()
        self.add_emp_btn = QPushButton()
        self.add_emp_btn.clicked.connect(self._add_employee)
        self.edit_emp_btn = QPushButton()
        self.edit_emp_btn.setObjectName("SecondaryBtn")
        self.edit_emp_btn.clicked.connect(self._edit_employee)
        self.access_btn = QPushButton()
        self.access_btn.clicked.connect(self._manage_app_access)
        self.tog_emp_btn = QPushButton()
        self.tog_emp_btn.setObjectName("DangerBtn")
        self.tog_emp_btn.clicked.connect(self._toggle_employee)
        self.ref_btn = QPushButton()
        self.ref_btn.setObjectName("SecondaryBtn")
        self.ref_btn.clicked.connect(self.refresh_data)
        for b in (self.add_emp_btn, self.edit_emp_btn, self.access_btn, self.tog_emp_btn):
            e_bar.addWidget(b)
        e_bar.addStretch()
        e_bar.addWidget(self.ref_btn)
        el.addLayout(e_bar)

        self.emp_table = QTableWidget()
        setup_table(
            self.emp_table,
            [""] * 9,
            stretch_cols=[2, 3, 7],
            compact_cols=[0, 1, 4, 5, 6, 8],
        )
        el.addWidget(self.emp_table, 1)
        self.tabs.addTab(emp_tab, "")

        # ---- Tab 2: Salary Revisions ----
        sal_tab = QWidget()
        sl = QVBoxLayout(sal_tab)
        s_bar = QHBoxLayout()
        self.sal_emp_lbl = QLabel()
        s_bar.addWidget(self.sal_emp_lbl)
        self.sal_emp_combo = QComboBox()
        self.sal_emp_combo.currentIndexChanged.connect(self._load_salary_history)
        s_bar.addWidget(self.sal_emp_combo, 1)
        self.rev_btn = QPushButton()
        self.rev_btn.clicked.connect(self._add_salary_revision)
        s_bar.addWidget(self.rev_btn)
        sl.addLayout(s_bar)

        self.sal_table = QTableWidget()
        setup_table(
            self.sal_table,
            [""] * 5,
            stretch_cols=[3, 4],
            compact_cols=[0, 1, 2],
        )
        sl.addWidget(self.sal_table, 1)
        self.tabs.addTab(sal_tab, "")

        # ---- Tab 3: Monthly Payments & Advance Summary ----
        pay_tab = QWidget()
        pl = QVBoxLayout(pay_tab)
        p_bar = QHBoxLayout()
        self.pay_emp_lbl = QLabel()
        p_bar.addWidget(self.pay_emp_lbl)
        self.pay_emp_combo = QComboBox()
        p_bar.addWidget(self.pay_emp_combo, 1)

        today = QDate.currentDate()
        self.year_spin = QSpinBox()
        self.year_spin.setRange(2000, 2100)
        self.year_spin.setValue(today.year())
        self.month_spin = QSpinBox()
        self.month_spin.setRange(1, 12)
        self.month_spin.setValue(today.month())

        self.year_lbl = QLabel()
        self.month_lbl = QLabel()
        p_bar.addWidget(self.year_lbl)
        p_bar.addWidget(self.year_spin)
        p_bar.addWidget(self.month_lbl)
        p_bar.addWidget(self.month_spin)

        self.load_sum_btn = QPushButton()
        self.load_sum_btn.setObjectName("SecondaryBtn")
        self.load_sum_btn.clicked.connect(self._load_monthly_summary)
        self.pay_btn = QPushButton()
        self.pay_btn.clicked.connect(self._record_payment)
        self.void_pay_btn = QPushButton()
        self.void_pay_btn.setObjectName("DangerBtn")
        self.void_pay_btn.clicked.connect(self._void_payment)
        p_bar.addWidget(self.load_sum_btn)
        p_bar.addWidget(self.pay_btn)
        p_bar.addWidget(self.void_pay_btn)
        pl.addLayout(p_bar)

        kpi_row = QHBoxLayout()
        c1, self.kpi_sal = make_kpi_card("")
        c2, self.kpi_adj = make_kpi_card("")
        c3, self.kpi_paid = make_kpi_card("")
        c4, self.kpi_rem = make_kpi_card("")
        c5, self.kpi_adv = make_kpi_card("")
        c6, self.kpi_bal = make_kpi_card("")
        self._kpi_cards = [
            (c1, "kpi_monthly_sal"),
            (c2, "kpi_adj_prev"),
            (c3, "kpi_total_paid"),
            (c4, "kpi_remaining"),
            (c5, "kpi_extra_adv"),
            (c6, "kpi_final_bal"),
        ]
        for c, _ in self._kpi_cards:
            kpi_row.addWidget(c)
        pl.addLayout(kpi_row)

        self.pay_table = QTableWidget()
        setup_table(
            self.pay_table,
            [""] * 7,
            stretch_cols=[5],
            compact_cols=[0, 1, 2, 3, 4, 6],
        )
        pl.addWidget(self.pay_table, 1)
        self.tabs.addTab(pay_tab, "")

        i18n.language_changed.connect(self.apply_translations)
        self.apply_translations()

    def apply_translations(self) -> None:
        self.title_lbl.setText(tr("staff_title"))
        self.tabs.setTabText(0, tr("tab_employees"))
        self.tabs.setTabText(1, tr("tab_salary_history"))
        self.tabs.setTabText(2, tr("tab_monthly_pay"))
        self.add_emp_btn.setText(tr("add_employee"))
        self.edit_emp_btn.setText(tr("edit_selected"))
        self.access_btn.setText(tr("manage_app_access"))
        self.tog_emp_btn.setText(tr("activate_deactivate"))
        self.ref_btn.setText(tr("refresh"))
        self.sal_emp_lbl.setText(tr("employee_label"))
        self.rev_btn.setText(tr("add_salary_rev"))
        self.pay_emp_lbl.setText(tr("employee_label"))
        self.year_lbl.setText(tr("year_label"))
        self.month_lbl.setText(tr("month_label"))
        self.load_sum_btn.setText(tr("load_summary"))
        self.pay_btn.setText(tr("record_emp_pay"))
        self.void_pay_btn.setText(tr("void_emp_pay"))

        for card, key in self._kpi_cards:
            lbl = card.findChild(QLabel, "KpiLabel")
            if lbl:
                lbl.setText(tr(key))

        self.emp_table.setHorizontalHeaderLabels(
            [
                tr("col_id"),
                tr("col_code"),
                tr("col_full_name"),
                tr("col_role"),
                tr("col_join_date"),
                tr("status"),
                tr("col_app_access"),
                tr("col_username"),
                tr("active"),
            ]
        )
        self.sal_table.setHorizontalHeaderLabels(
            [
                tr("col_id"),
                tr("col_monthly_sal"),
                tr("col_eff_date"),
                tr("notes"),
                tr("col_created_at"),
            ]
        )
        self.pay_table.setHorizontalHeaderLabels(
            [
                tr("col_id"),
                tr("col_date"),
                tr("col_amount_paid"),
                tr("col_reg_portion"),
                tr("col_adv_portion"),
                tr("col_method"),
                tr("status"),
            ]
        )
        self._render_employees()

    def _render_employees(self) -> None:
        set_table_rows(
            self.emp_table,
            [
                [
                    e["id"],
                    e["employee_code"],
                    e["full_name"],
                    e["role_name"],
                    e["joining_date"],
                    e["employment_status"],
                    tr("yes") if e["has_app_access"] else tr("no"),
                    e.get("username") or "",
                    tr("yes") if e["is_active"] else tr("no"),
                ]
                for e in self._employees
            ],
        )

    def refresh_data(self) -> None:
        try:
            self._roles = self.api_client.list_roles(include_inactive=False)
            self._employees = self.api_client.list_employees(include_inactive=True)
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)
            return

        self._render_employees()

        self.sal_emp_combo.blockSignals(True)
        self.sal_emp_combo.clear()
        self.pay_emp_combo.clear()
        for e in self._employees:
            label = f"{e['employee_code']} — {e['full_name']} ({e['role_name']})"
            self.sal_emp_combo.addItem(label, e["id"])
            self.pay_emp_combo.addItem(label, e["id"])
        self.sal_emp_combo.blockSignals(False)

        self._load_salary_history()
        if self._employees:
            self._load_monthly_summary()

    def _selected_employee(self) -> dict | None:
        row = self.emp_table.currentRow()
        if row < 0 or row >= len(self._employees):
            return None
        return self._employees[row]

    def _add_employee(self) -> None:
        dlg = _EmployeeDialog(self._roles, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        payload = {
            "employee_code": dlg.code_edit.text().strip(),
            "full_name": dlg.name_edit.text().strip(),
            "phone": dlg.phone_edit.text().strip() or None,
            "email": dlg.email_edit.text().strip() or None,
            "role_id": dlg.role_combo.currentData(),
            "joining_date": dlg.join_date.date().toString("yyyy-MM-dd"),
        }
        if dlg.salary_spin.value() > 0:
            payload["initial_monthly_salary"] = f"{dlg.salary_spin.value():.2f}"
        try:
            self.api_client.create_employee(payload)
            self.refresh_data()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)

    def _edit_employee(self) -> None:
        emp = self._selected_employee()
        if not emp:
            show_error(self, tr("selection_required"), tr("selection_required"))
            return
        dlg = _EmployeeDialog(self._roles, existing=emp, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.api_client.update_employee(
                emp["id"],
                {
                    "full_name": dlg.name_edit.text().strip(),
                    "phone": dlg.phone_edit.text().strip() or None,
                    "email": dlg.email_edit.text().strip() or None,
                    "role_id": dlg.role_combo.currentData(),
                    "joining_date": dlg.join_date.date().toString("yyyy-MM-dd"),
                },
            )
            self.refresh_data()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)

    def _toggle_employee(self) -> None:
        emp = self._selected_employee()
        if not emp:
            show_error(self, tr("selection_required"), tr("selection_required"))
            return
        try:
            self.api_client.set_employee_status(emp["id"], not emp["is_active"])
            self.refresh_data()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)

    def _manage_app_access(self) -> None:
        emp = self._selected_employee()
        if not emp:
            show_error(self, tr("selection_required"), tr("selection_required"))
            return
        dlg = _AppAccessDialog(emp, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.api_client.set_employee_app_access(
                emp["id"],
                dlg.grant_combo.currentData(),
                dlg.username_edit.text().strip() or None,
                dlg.password_edit.text() or None,
            )
            self.refresh_data()
            show_info(self, tr("success"), tr("manage_app_access"))
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)

    def _load_salary_history(self) -> None:
        emp_id = self.sal_emp_combo.currentData()
        if emp_id is None:
            set_table_rows(self.sal_table, [])
            return
        try:
            rows = self.api_client.get_salary_history(emp_id)
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)
            return
        set_table_rows(
            self.sal_table,
            [
                [r["id"], r["monthly_salary"], r["effective_date"], r.get("notes") or "", r["created_at"]]
                for r in rows
            ],
        )

    def _add_salary_revision(self) -> None:
        emp_id = self.sal_emp_combo.currentData()
        if emp_id is None:
            return
        dlg = _SalaryRevisionDialog(self.sal_emp_combo.currentText(), parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.api_client.add_salary_revision(
                emp_id,
                {
                    "monthly_salary": f"{dlg.amount_spin.value():.2f}",
                    "effective_date": dlg.eff_date.date().toString("yyyy-MM-dd"),
                    "notes": dlg.notes_edit.text().strip() or None,
                },
            )
            self._load_salary_history()
            self._load_monthly_summary()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)

    def _load_monthly_summary(self) -> None:
        emp_id = self.pay_emp_combo.currentData()
        if emp_id is None:
            return
        try:
            s = self.api_client.get_monthly_salary_summary(
                emp_id, self.year_spin.value(), self.month_spin.value()
            )
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)
            return

        self.kpi_sal.setText(str(s["monthly_salary"]))
        self.kpi_adj.setText(str(s["adjusted_from_previous_months"]))
        self.kpi_paid.setText(str(s["total_paid"]))
        self.kpi_rem.setText(str(s["remaining_amount"]))
        self.kpi_adv.setText(str(s["extra_payment_or_advance"]))
        self.kpi_bal.setText(str(s["final_outstanding_balance"]))

        self._summary_payments = s.get("payments", [])
        set_table_rows(
            self.pay_table,
            [
                [
                    p["id"],
                    p["payment_date"],
                    p["amount_paid"],
                    p["regular_portion"],
                    p["advance_portion"],
                    p["payment_method"],
                    p["status"],
                ]
                for p in self._summary_payments
            ],
        )

    def _record_payment(self) -> None:
        emp_id = self.pay_emp_combo.currentData()
        if emp_id is None:
            return
        y = self.year_spin.value()
        m = self.month_spin.value()
        dlg = _EmpPaymentDialog(self.pay_emp_combo.currentText(), y, m, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.api_client.create_employee_payment(
                {
                    "employee_id": emp_id,
                    "payment_year": y,
                    "payment_month": m,
                    "payment_date": dlg.pay_date.date().toString("yyyy-MM-dd"),
                    "amount_paid": f"{dlg.amount_spin.value():.2f}",
                    "payment_method": dlg.method_combo.currentText(),
                    "notes": dlg.notes_edit.text().strip() or None,
                }
            )
            self._load_monthly_summary()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)

    def _void_payment(self) -> None:
        row = self.pay_table.currentRow()
        if row < 0 or row >= len(self._summary_payments):
            show_error(self, tr("selection_required"), tr("selection_required"))
            return
        p = self._summary_payments[row]
        reason, ok = QInputDialog.getText(self, tr("void_emp_pay"), tr("reason") + ":")
        if not ok or not reason.strip():
            return
        try:
            self.api_client.void_employee_payment(p["id"], reason.strip())
            self._load_monthly_summary()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)
