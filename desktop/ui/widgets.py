from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ui.i18n import i18n, tr


_POSITIVE_TOKENS = {
    "PAID",
    "ACTIVE",
    "SERVED",
    "AVAILABLE",
    "COMPLETED",
    "YES",
    "होय",
    "सक्रिय",
    "उपलब्ध",
}

_WARNING_TOKENS = {
    "PENDING",
    "PREPARING",
    "PARTIAL",
    "OCCUPIED",
    "RESERVED",
    "ON_LEAVE",
    "प्रलंबित",
}

_NEGATIVE_TOKENS = {
    "VOID",
    "CANCELLED",
    "UNPAID",
    "INACTIVE",
    "NO",
    "TERMINATED",
    "नाही",
    "रद्द",
    "निष्क्रिय",
}


def _is_numeric_text(text: str) -> bool:
    cleaned = text.strip().replace(",", "").lstrip("₹$+-")
    if not cleaned:
        return False
    try:
        float(cleaned)
        return True
    except ValueError:
        return False


def _style_table_item(item: QTableWidgetItem, text: str, col_idx: int) -> None:
    upper = text.strip().upper()
    if upper in _POSITIVE_TOKENS or text.strip() in _POSITIVE_TOKENS:
        item.setBackground(QBrush(QColor("#dcfce7")))
        item.setForeground(QBrush(QColor("#15803d")))
        font = QFont(item.font())
        font.setBold(True)
        item.setFont(font)
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        return
    if upper in _WARNING_TOKENS or text.strip() in _WARNING_TOKENS:
        item.setBackground(QBrush(QColor("#fef3c7")))
        item.setForeground(QBrush(QColor("#b45309")))
        font = QFont(item.font())
        font.setBold(True)
        item.setFont(font)
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        return
    if upper in _NEGATIVE_TOKENS or text.strip() in _NEGATIVE_TOKENS:
        item.setBackground(QBrush(QColor("#fee2e2")))
        item.setForeground(QBrush(QColor("#b91c1c")))
        font = QFont(item.font())
        font.setBold(True)
        item.setFont(font)
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        return

    stripped = text.strip()
    if col_idx == 0 and stripped.isdigit():
        item.setForeground(QBrush(QColor("#64748b")))
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    elif _is_numeric_text(stripped):
        item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    else:
        item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)


class LanguageToggleWidget(QWidget):
    """Compact English / मराठी segmented toggle synced with global i18n state."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self.label = QLabel()
        self.label.setStyleSheet("color: #475569; font-weight: 600;")
        self.btn_en = QPushButton("English")
        self.btn_mr = QPushButton("मराठी")
        for btn in (self.btn_en, self.btn_mr):
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(
                "QPushButton { background-color: #f1f5f9; color: #334155; border: 1px solid #cbd5e1; "
                "padding: 5px 11px; border-radius: 6px; font-weight: 600; }"
                "QPushButton:checked { background-color: #4f46e5; color: #ffffff; border-color: #4f46e5; }"
            )

        self.btn_en.clicked.connect(lambda: i18n.set_language("en"))
        self.btn_mr.clicked.connect(lambda: i18n.set_language("mr"))

        layout.addWidget(self.label)
        layout.addWidget(self.btn_en)
        layout.addWidget(self.btn_mr)

        i18n.language_changed.connect(self._sync)
        self._sync(i18n.language)

    def _sync(self, lang: str) -> None:
        self.label.setText(tr("lang_label"))
        self.btn_en.setChecked(lang == "en")
        self.btn_mr.setChecked(lang == "mr")


def show_error(parent: QWidget, title: str, message: str) -> None:
    QMessageBox.critical(parent, title, message)


def show_info(parent: QWidget, title: str, message: str) -> None:
    QMessageBox.information(parent, title, message)


def make_kpi_card(
    title: str, initial_value: str = "0.00", accent_color: str = "#4f46e5"
) -> tuple[QFrame, QLabel]:
    card = QFrame()
    card.setObjectName("Card")
    card.setStyleSheet(
        f"QFrame#Card {{ border-top: 3px solid {accent_color}; border-radius: 10px; }}"
    )
    layout = QVBoxLayout(card)
    layout.setContentsMargins(16, 14, 16, 14)

    lbl_title = QLabel(title)
    lbl_title.setObjectName("KpiLabel")
    lbl_val = QLabel(initial_value)
    lbl_val.setObjectName("KpiValue")
    layout.addWidget(lbl_title)
    layout.addWidget(lbl_val)
    return card, lbl_val


def setup_table(
    table: QTableWidget,
    headers: list[str],
    stretch_cols: list[int] | None = None,
    compact_cols: list[int] | None = None,
) -> None:
    table.setColumnCount(len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setAlternatingRowColors(True)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.setTextElideMode(Qt.TextElideMode.ElideRight)
    table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)

    v_header = table.verticalHeader()
    v_header.setVisible(False)
    v_header.setDefaultSectionSize(40)

    h_header = table.horizontalHeader()
    h_header.setHighlightSections(False)
    h_header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    h_header.setMinimumSectionSize(56)
    h_header.setFixedHeight(38)

    if stretch_cols is not None or compact_cols is not None:
        stretch_set = set(stretch_cols or [])
        compact_set = set(compact_cols or [])
        for col_idx in range(len(headers)):
            if col_idx in stretch_set:
                h_header.setSectionResizeMode(col_idx, QHeaderView.ResizeMode.Stretch)
            elif col_idx in compact_set:
                h_header.setSectionResizeMode(col_idx, QHeaderView.ResizeMode.ResizeToContents)
            else:
                h_header.setSectionResizeMode(col_idx, QHeaderView.ResizeMode.Interactive)
    else:
        h_header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)


def set_table_rows(table: QTableWidget, rows: list[list[Any]]) -> None:
    table.setRowCount(len(rows))
    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            text = "" if val is None else str(val)
            item = QTableWidgetItem(text)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            item.setToolTip(text)
            _style_table_item(item, text, c_idx)
            table.setItem(r_idx, c_idx, item)
    table.resizeColumnsToContents()
