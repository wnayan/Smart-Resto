from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

_BASE_STYLESHEET = """
QMainWindow, QDialog, QWidget {{
    font-family: {font_family};
    font-size: {font_size}px;
}}

QMainWindow, QDialog {{
    background-color: #f3f6fb;
    color: #0f172a;
}}

#Sidebar {{
    background-color: #0f172a;
    border-right: 1px solid #1e293b;
}}

#SidebarTitle {{
    color: #f8fafc;
    font-size: 19px;
    font-weight: 700;
    padding: 18px 16px 4px 16px;
}}

#SidebarSubtitle {{
    color: #94a3b8;
    font-size: 12px;
    padding: 0 16px 16px 16px;
}}

QPushButton#NavButton {{
    text-align: left;
    padding: 11px 16px;
    border: none;
    border-radius: 8px;
    margin: 2px 10px;
    color: #cbd5e1;
    background-color: transparent;
    font-size: {nav_font_size}px;
    font-weight: 500;
}}

QPushButton#NavButton:hover {{
    background-color: #1e293b;
    color: #ffffff;
}}

QPushButton#NavButton:checked {{
    background-color: #4f46e5;
    color: #ffffff;
    font-weight: 600;
}}

QFrame#Card {{
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
}}

QLabel#PageTitle {{
    font-size: 20px;
    font-weight: 700;
    color: #0f172a;
}}

QLabel#KpiLabel {{
    font-size: 12px;
    color: #64748b;
    font-weight: 600;
}}

QLabel#KpiValue {{
    font-size: 20px;
    font-weight: 700;
    color: #0f172a;
}}

QPushButton {{
    background-color: #4f46e5;
    color: #ffffff;
    border: none;
    border-radius: 7px;
    padding: 8px 15px;
    font-weight: 600;
}}

QPushButton:hover {{
    background-color: #4338ca;
}}

QPushButton:pressed {{
    background-color: #3730a3;
}}

QPushButton:disabled {{
    background-color: #94a3b8;
    color: #f8fafc;
}}

QPushButton#SecondaryBtn {{
    background-color: #f1f5f9;
    color: #1e293b;
    border: 1px solid #cbd5e1;
}}

QPushButton#SecondaryBtn:hover {{
    background-color: #e2e8f0;
    border-color: #94a3b8;
}}

QPushButton#DangerBtn {{
    background-color: #ef4444;
    color: #ffffff;
}}

QPushButton#DangerBtn:hover {{
    background-color: #dc2626;
}}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QTextEdit {{
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 6px 10px;
    color: #0f172a;
}}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus, QTextEdit:focus {{
    border: 1.5px solid #4f46e5;
}}

QTableWidget, QTableView {{
    background-color: #ffffff;
    alternate-background-color: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
    gridline-color: #f1f5f9;
    selection-background-color: #e0e7ff;
    selection-color: #1e1b4b;
    outline: 0;
}}

QTableWidget::item, QTableView::item {{
    padding: 6px 10px;
    border-bottom: 1px solid #f1f5f9;
}}

QTableWidget::item:hover, QTableView::item:hover {{
    background-color: #f5f7ff;
}}

QTableWidget::item:selected, QTableView::item:selected {{
    background-color: #e0e7ff;
    color: #1e1b4b;
}}

QHeaderView::section {{
    background-color: #eef2ff;
    color: #1e293b;
    padding: 9px 10px;
    border: none;
    border-bottom: 2px solid #c7d2fe;
    border-right: 1px solid #e0e7ff;
    font-weight: 700;
}}

QHeaderView::section:last {{
    border-right: none;
}}

QTableCornerButton::section {{
    background-color: #eef2ff;
    border: none;
    border-bottom: 2px solid #c7d2fe;
}}

QTabWidget::pane {{
    border: 1px solid #e2e8f0;
    border-radius: 10px;
    background-color: #ffffff;
    padding: 10px;
}}

QTabBar::tab {{
    background-color: #e2e8f0;
    color: #334155;
    padding: 9px 18px;
    margin-right: 4px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    font-weight: 600;
}}

QTabBar::tab:hover {{
    background-color: #eef2ff;
    color: #312e81;
}}

QTabBar::tab:selected {{
    background-color: #4f46e5;
    color: #ffffff;
}}

QScrollArea {{
    border: none;
    background-color: transparent;
}}

QScrollBar:vertical {{
    background: #f8fafc;
    width: 9px;
    border-radius: 4px;
    margin: 2px;
}}

QScrollBar::handle:vertical {{
    background: #cbd5e1;
    min-height: 28px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical:hover {{
    background: #94a3b8;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QScrollBar:horizontal {{
    background: #f8fafc;
    height: 9px;
    border-radius: 4px;
    margin: 2px;
}}

QScrollBar::handle:horizontal {{
    background: #cbd5e1;
    min-width: 28px;
    border-radius: 4px;
}}

QScrollBar::handle:horizontal:hover {{
    background: #94a3b8;
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}
"""


def build_stylesheet(lang: str) -> str:
    if lang == "mr":
        return _BASE_STYLESHEET.format(
            font_family='"Nirmala UI", "Mangal", "Noto Sans Devanagari", sans-serif',
            font_size=14,
            nav_font_size=14,
        )
    return _BASE_STYLESHEET.format(
        font_family='"Segoe UI", Arial, sans-serif',
        font_size=13,
        nav_font_size=13,
    )


def apply_theme_for_language(app: QApplication, lang: str) -> None:
    """Apply language-appropriate font and stylesheet (Nirmala UI for crisp Marathi rendering)."""
    if lang == "mr":
        app.setFont(QFont("Nirmala UI", 10))
    else:
        app.setFont(QFont("Segoe UI", 9))
    app.setStyleSheet(build_stylesheet(lang))


APP_STYLESHEET = build_stylesheet("en")
