from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from api.client import ApiClient, ApiError
from ui.charts import ProfitLossChartWidget, TopMenuChartWidget
from ui.i18n import i18n, tr
from ui.widgets import make_kpi_card, set_table_rows, setup_table, show_error


class DashboardView(QWidget):
    """Modern Admin Dashboard with Profit/Loss & Top 10 Menu charts and date filters."""

    def __init__(self, api_client: ApiClient, parent=None) -> None:
        super().__init__(parent)
        self.api_client = api_client
        self._last_range: tuple[str, str] | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)
        scroll.setWidget(container)

        header = QHBoxLayout()
        self.title_lbl = QLabel()
        self.title_lbl.setObjectName("PageTitle")
        header.addWidget(self.title_lbl)
        header.addStretch()

        self.period_lbl = QLabel()
        header.addWidget(self.period_lbl)
        self.period_combo = QComboBox()
        self.period_combo.addItems(["monthly", "weekly", "quarterly", "yearly", "custom"])
        self.period_combo.currentTextChanged.connect(self._on_period_changed)
        header.addWidget(self.period_combo)

        self.start_date_edit = QDateEdit(QDate.currentDate().addDays(-30))
        self.start_date_edit.setCalendarPopup(True)
        self.start_date_edit.setDisplayFormat("yyyy-MM-dd")
        self.end_date_edit = QDateEdit(QDate.currentDate())
        self.end_date_edit.setCalendarPopup(True)
        self.end_date_edit.setDisplayFormat("yyyy-MM-dd")
        self.start_date_edit.setVisible(False)
        self.end_date_edit.setVisible(False)

        header.addWidget(self.start_date_edit)
        header.addWidget(self.end_date_edit)

        self.refresh_btn = QPushButton()
        self.refresh_btn.clicked.connect(self.refresh_data)
        header.addWidget(self.refresh_btn)
        layout.addLayout(header)

        self.range_label = QLabel("")
        self.range_label.setStyleSheet("color: #64748b; font-weight: 500;")
        layout.addWidget(self.range_label)

        # KPI Cards with semantic accent colors
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(12)
        c1, self.kpi_billed = make_kpi_card("", accent_color="#2563eb")
        c2, self.kpi_collected = make_kpi_card("", accent_color="#0891b2")
        c3, self.kpi_inventory = make_kpi_card("", accent_color="#f59e0b")
        c4, self.kpi_salary = make_kpi_card("", accent_color="#8b5cf6")
        c5, self.kpi_profit = make_kpi_card("", accent_color="#16a34a")
        self._kpi_cards = [
            (c1, "kpi_billed_sales"),
            (c2, "kpi_collected_rev"),
            (c3, "kpi_inv_exp"),
            (c4, "kpi_emp_pay"),
            (c5, "kpi_net_pl"),
        ]
        for c, _ in self._kpi_cards:
            kpi_row.addWidget(c)
        layout.addLayout(kpi_row)

        # Charts Row: Profit & Loss Graph + Top 10 Best-Selling Menu Items
        charts_splitter = QSplitter(Qt.Orientation.Horizontal)

        pl_card = QFrame()
        pl_card.setObjectName("Card")
        pl_layout = QVBoxLayout(pl_card)
        pl_layout.setContentsMargins(14, 12, 14, 12)
        self.pl_chart_lbl = QLabel()
        self.pl_chart_lbl.setStyleSheet("font-size: 14px; font-weight: 700; color: #0f172a;")
        pl_layout.addWidget(self.pl_chart_lbl)
        self.pl_chart = ProfitLossChartWidget()
        pl_layout.addWidget(self.pl_chart, 1)

        top_card = QFrame()
        top_card.setObjectName("Card")
        top_layout = QVBoxLayout(top_card)
        top_layout.setContentsMargins(14, 12, 14, 12)
        self.top_chart_lbl = QLabel()
        self.top_chart_lbl.setStyleSheet("font-size: 14px; font-weight: 700; color: #0f172a;")
        top_layout.addWidget(self.top_chart_lbl)
        self.top_chart = TopMenuChartWidget()
        top_layout.addWidget(self.top_chart, 1)

        charts_splitter.addWidget(pl_card)
        charts_splitter.addWidget(top_card)
        charts_splitter.setSizes([520, 480])
        layout.addWidget(charts_splitter)

        # Tables Row: Menu-wise Sales & Category-wise Expenditure
        tables_splitter = QSplitter(Qt.Orientation.Horizontal)

        left_card = QFrame()
        left_card.setObjectName("Card")
        left_layout = QVBoxLayout(left_card)
        left_layout.setContentsMargins(14, 12, 14, 12)
        self.menu_sales_lbl = QLabel()
        self.menu_sales_lbl.setStyleSheet("font-weight: 700; color: #0f172a;")
        left_layout.addWidget(self.menu_sales_lbl)
        self.menu_sales_table = QTableWidget()
        self.menu_sales_table.setMinimumHeight(200)
        setup_table(self.menu_sales_table, ["", "", "", ""], stretch_cols=[1], compact_cols=[0, 2, 3])
        left_layout.addWidget(self.menu_sales_table)

        right_card = QFrame()
        right_card.setObjectName("Card")
        right_layout = QVBoxLayout(right_card)
        right_layout.setContentsMargins(14, 12, 14, 12)
        self.cat_exp_lbl = QLabel()
        self.cat_exp_lbl.setStyleSheet("font-weight: 700; color: #0f172a;")
        right_layout.addWidget(self.cat_exp_lbl)
        self.cat_exp_table = QTableWidget()
        self.cat_exp_table.setMinimumHeight(200)
        setup_table(self.cat_exp_table, ["", "", "", ""], stretch_cols=[1], compact_cols=[0, 2, 3])
        right_layout.addWidget(self.cat_exp_table)

        tables_splitter.addWidget(left_card)
        tables_splitter.addWidget(right_card)
        layout.addWidget(tables_splitter, 1)

        i18n.language_changed.connect(self.apply_translations)
        self.apply_translations()

    def apply_translations(self) -> None:
        self.title_lbl.setText(tr("dashboard_title"))
        self.period_lbl.setText(tr("period"))
        self.refresh_btn.setText(tr("apply_filter"))
        self.pl_chart_lbl.setText(tr("chart_pl_title"))
        self.top_chart_lbl.setText(tr("chart_top10_title"))
        self.menu_sales_lbl.setText(tr("menu_wise_sales"))
        self.cat_exp_lbl.setText(tr("cat_wise_exp"))
        for card, key in self._kpi_cards:
            lbl = card.findChild(QLabel, "KpiLabel")
            if lbl:
                lbl.setText(tr(key))
        self.menu_sales_table.setHorizontalHeaderLabels(
            [tr("col_item_id"), tr("col_menu_item"), tr("col_qty_sold"), tr("col_total_sales")]
        )
        self.cat_exp_table.setHorizontalHeaderLabels(
            [tr("col_cat_id"), tr("col_category"), tr("col_purchases"), tr("col_total_exp")]
        )
        if self._last_range:
            self.range_label.setText(
                tr("date_range", start=self._last_range[0], end=self._last_range[1])
            )
        self.pl_chart.update()
        self.top_chart.update()

    def _on_period_changed(self, period: str) -> None:
        is_custom = period == "custom"
        self.start_date_edit.setVisible(is_custom)
        self.end_date_edit.setVisible(is_custom)
        if not is_custom:
            self.refresh_data()

    def refresh_data(self) -> None:
        period = self.period_combo.currentText()
        s_date = self.start_date_edit.date().toString("yyyy-MM-dd") if period == "custom" else None
        e_date = self.end_date_edit.date().toString("yyyy-MM-dd") if period == "custom" else None

        try:
            ov = self.api_client.get_dashboard_overview(period, s_date, e_date)
            pl_series = self.api_client.get_profit_loss_series(period, s_date, e_date)
            menu_rep = self.api_client.get_menu_sales(period, s_date, e_date)
            cat_rep = self.api_client.get_category_expenditure(period, s_date, e_date)
        except ApiError as exc:
            show_error(self, tr("error"), exc.message)
            return

        self._last_range = (str(ov["start_date"]), str(ov["end_date"]))
        self.range_label.setText(tr("date_range", start=ov["start_date"], end=ov["end_date"]))
        self.kpi_billed.setText(str(ov["total_billed_sales"]))
        self.kpi_collected.setText(str(ov["total_collected_revenue"]))
        self.kpi_inventory.setText(str(ov["total_inventory_expenditure"]))
        self.kpi_salary.setText(str(ov["total_employee_payments"]))
        self.kpi_profit.setText(str(ov["net_profit_loss"]))

        self.pl_chart.set_data(pl_series.get("points", []))
        menu_items = menu_rep.get("items", [])
        self.top_chart.set_data(menu_items)

        set_table_rows(
            self.menu_sales_table,
            [
                [i["menu_item_id"], i["item_name"], i["quantity_sold"], i["total_sales"]]
                for i in menu_items
            ],
        )
        set_table_rows(
            self.cat_exp_table,
            [
                [c["category_id"], c["category_name"], c["purchase_count"], c["total_expenditure"]]
                for c in cat_rep.get("categories", [])
            ],
        )
