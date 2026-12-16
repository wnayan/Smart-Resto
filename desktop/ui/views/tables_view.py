from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from api.client import ApiClient, ApiError
from ui.i18n import i18n, tr
from ui.widgets import set_table_rows, setup_table, show_error


class _TableDialog(QDialog):
    def __init__(self, title_key: str, existing: dict | None = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr(title_key))
        self.setFixedWidth(360)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.number_edit = QLineEdit(existing["table_number"] if existing else "")
        self.capacity_spin = QSpinBox()
        self.capacity_spin.setRange(1, 100)
        self.capacity_spin.setValue(existing["capacity"] if existing else 4)
        self.desc_edit = QLineEdit(existing.get("description") or "" if existing else "")

        form.addRow(tr("table_number"), self.number_edit)
        form.addRow(tr("capacity"), self.capacity_spin)
        form.addRow(tr("description") + ":", self.desc_edit)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class TablesView(QWidget):
    """Restaurant Tables view (live status for Cashier & Admin; CRUD for Admin)."""

    def __init__(self, api_client: ApiClient, parent=None) -> None:
        super().__init__(parent)
        self.api_client = api_client
        self._tables: list[dict] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        header = QHBoxLayout()
        self.title_lbl = QLabel()
        self.title_lbl.setObjectName("PageTitle")
        header.addWidget(self.title_lbl)
        header.addStretch()

        self.include_inactive_cb = QCheckBox()
        self.include_inactive_cb.setChecked(True)
        self.include_inactive_cb.stateChanged.connect(self.refresh_data)
        header.addWidget(self.include_inactive_cb)

        self.refresh_btn = QPushButton()
        self.refresh_btn.setObjectName("SecondaryBtn")
        self.refresh_btn.clicked.connect(self.refresh_data)
        header.addWidget(self.refresh_btn)

        self.add_btn = QPushButton()
        self.add_btn.clicked.connect(self._add_table)
        self.edit_btn = QPushButton()
        self.edit_btn.setObjectName("SecondaryBtn")
        self.edit_btn.clicked.connect(self._edit_table)
        self.toggle_btn = QPushButton()
        self.toggle_btn.setObjectName("DangerBtn")
        self.toggle_btn.clicked.connect(self._toggle_table)

        is_admin = self.api_client.is_admin
        for btn in (self.add_btn, self.edit_btn, self.toggle_btn):
            btn.setVisible(is_admin)
            header.addWidget(btn)

        layout.addLayout(header)

        self.table_widget = QTableWidget()
        setup_table(
            self.table_widget,
            ["", "", "", "", "", ""],
            stretch_cols=[5],
            compact_cols=[0, 1, 2, 3, 4],
        )
        layout.addWidget(self.table_widget, 1)

        i18n.language_changed.connect(self.apply_translations)
        self.apply_translations()

    def apply_translations(self) -> None:
        self.title_lbl.setText(tr("tables_title"))
        self.include_inactive_cb.setText(tr("show_inactive"))
        self.refresh_btn.setText(tr("refresh"))
        self.add_btn.setText(tr("add_table"))
        self.edit_btn.setText(tr("edit_selected"))
        self.toggle_btn.setText(tr("activate_deactivate"))
        self.table_widget.setHorizontalHeaderLabels(
            [
                tr("col_id"),
                tr("col_table_number"),
                tr("col_capacity"),
                tr("col_live_status"),
                tr("active"),
                tr("description"),
            ]
        )
        self._render_rows()

    def _render_rows(self) -> None:
        set_table_rows(
            self.table_widget,
            [
                [
                    t["id"],
                    t["table_number"],
                    t["capacity"],
                    t["status"],
                    tr("yes") if t["is_active"] else tr("no"),
                    t.get("description") or "",
                ]
                for t in self._tables
            ],
        )

    def refresh_data(self) -> None:
        try:
            self._tables = self.api_client.list_tables(
                include_inactive=self.include_inactive_cb.isChecked()
            )
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)
            return
        self._render_rows()

    def _selected_table(self) -> dict | None:
        row = self.table_widget.currentRow()
        if row < 0 or row >= len(self._tables):
            return None
        return self._tables[row]

    def _add_table(self) -> None:
        dlg = _TableDialog("add_table_title", parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.api_client.create_table(
                dlg.number_edit.text().strip(),
                dlg.capacity_spin.value(),
                dlg.desc_edit.text().strip() or None,
            )
            self.refresh_data()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)

    def _edit_table(self) -> None:
        t = self._selected_table()
        if not t:
            show_error(self, tr("selection_required"), tr("select_table_first"))
            return
        dlg = _TableDialog("edit_table", existing=t, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.api_client.update_table(
                t["id"],
                {
                    "table_number": dlg.number_edit.text().strip(),
                    "capacity": dlg.capacity_spin.value(),
                    "description": dlg.desc_edit.text().strip() or None,
                },
            )
            self.refresh_data()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)

    def _toggle_table(self) -> None:
        t = self._selected_table()
        if not t:
            show_error(self, tr("selection_required"), tr("select_table_first"))
            return
        try:
            self.api_client.set_table_status(t["id"], not t["is_active"])
            self.refresh_data()
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)
