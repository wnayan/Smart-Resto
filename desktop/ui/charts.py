from typing import Any

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import QToolTip, QWidget

from ui.i18n import tr


class ProfitLossChartWidget(QWidget):
    """Interactive Profit (Green) vs Loss (Red) comparison bar chart."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._points: list[dict[str, Any]] = []
        self._hit_boxes: list[tuple[QRectF, dict[str, Any]]] = []
        self._hover_idx: int = -1
        self.setMouseTracking(True)
        self.setMinimumHeight(250)

    def set_data(self, points: list[dict[str, Any]]) -> None:
        self._points = points
        self._hover_idx = -1
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position()
        new_idx = -1
        for idx, (rect, pt) in enumerate(self._hit_boxes):
            if rect.contains(pos):
                new_idx = idx
                tip = (
                    f"<b>{pt['label']}</b><br>"
                    f"{tr('chart_sales')}: {pt['sales']}<br>"
                    f"{tr('chart_expenses')}: {pt['expenses']}<br>"
                    f"<span style='color:#16a34a'>{tr('chart_profit')}: {pt['profit']}</span><br>"
                    f"<span style='color:#dc2626'>{tr('chart_loss')}: {pt['loss']}</span>"
                )
                QToolTip.showText(event.globalPosition().toPoint(), tip, self)
                break
        if new_idx != self._hover_idx:
            self._hover_idx = new_idx
            if new_idx == -1:
                QToolTip.hideText()
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_idx = -1
        QToolTip.hideText()
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._hit_boxes.clear()

        w = self.width()
        h = self.height()
        left, top, right, bottom = 58, 30, 18, 38
        plot_w = max(40, w - left - right)
        plot_h = max(40, h - top - bottom)

        # Legend (top-right)
        legend_font = QFont(self.font())
        legend_font.setPointSize(9)
        painter.setFont(legend_font)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#16a34a"))
        painter.drawRoundedRect(QRectF(w - 170, 8, 12, 12), 3, 3)
        painter.setPen(QColor("#334155"))
        painter.drawText(w - 153, 18, tr("chart_profit"))

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#dc2626"))
        painter.drawRoundedRect(QRectF(w - 90, 8, 12, 12), 3, 3)
        painter.setPen(QColor("#334155"))
        painter.drawText(w - 73, 18, tr("chart_loss"))

        if not self._points:
            painter.setPen(QColor("#64748b"))
            painter.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, tr("chart_no_data"))
            return

        max_val = max(
            [max(float(p["profit"]), float(p["loss"])) for p in self._points] + [10.0]
        )

        # Gridlines
        grid_pen = QPen(QColor("#e2e8f0"), 1, Qt.PenStyle.DashLine)
        axis_font = QFont(self.font())
        axis_font.setPointSize(8)
        painter.setFont(axis_font)
        for step in range(5):
            frac = step / 4.0
            y = top + plot_h * (1.0 - frac)
            painter.setPen(grid_pen)
            painter.drawLine(left, int(y), left + plot_w, int(y))
            painter.setPen(QColor("#64748b"))
            val = max_val * frac
            painter.drawText(
                QRectF(4, y - 9, left - 10, 18),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"{val:.0f}",
            )

        n = len(self._points)
        group_w = plot_w / max(1, n)
        bar_w = max(6.0, min(26.0, group_w * 0.30))
        gap = max(2.0, bar_w * 0.22)

        for idx, pt in enumerate(self._points):
            cx = left + group_w * (idx + 0.5)
            group_rect = QRectF(left + group_w * idx, top, group_w, plot_h)
            self._hit_boxes.append((group_rect, pt))

            if idx == self._hover_idx:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(37, 99, 235, 18))
                painter.drawRoundedRect(group_rect, 4, 4)

            p_val = float(pt["profit"])
            l_val = float(pt["loss"])
            p_h = (p_val / max_val) * plot_h if max_val > 0 else 0.0
            l_h = (l_val / max_val) * plot_h if max_val > 0 else 0.0

            # Profit bar (Green)
            p_rect = QRectF(cx - bar_w - gap / 2, top + plot_h - p_h, bar_w, max(2.0 if p_val > 0 else 0.0, p_h))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#16a34a" if idx != self._hover_idx else "#15803d"))
            if p_val > 0:
                painter.drawRoundedRect(p_rect, 3, 3)

            # Loss bar (Red)
            l_rect = QRectF(cx + gap / 2, top + plot_h - l_h, bar_w, max(2.0 if l_val > 0 else 0.0, l_h))
            painter.setBrush(QColor("#dc2626" if idx != self._hover_idx else "#b91c1c"))
            if l_val > 0:
                painter.drawRoundedRect(l_rect, 3, 3)

            # X-axis label
            painter.setPen(QColor("#475569"))
            painter.drawText(
                QRectF(left + group_w * idx, top + plot_h + 4, group_w, 24),
                Qt.AlignmentFlag.AlignCenter,
                str(pt["label"])[:12],
            )


class TopMenuChartWidget(QWidget):
    """Horizontal bar chart for the Top 10 best-selling menu items."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._items: list[dict[str, Any]] = []
        self._hit_boxes: list[tuple[QRectF, dict[str, Any]]] = []
        self._hover_idx: int = -1
        self.setMouseTracking(True)
        self.setMinimumHeight(250)

    def set_data(self, items: list[dict[str, Any]]) -> None:
        sorted_items = sorted(items, key=lambda x: int(x.get("quantity_sold", 0)), reverse=True)
        self._items = sorted_items[:10]
        self._hover_idx = -1
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position()
        new_idx = -1
        for idx, (rect, item) in enumerate(self._hit_boxes):
            if rect.contains(pos):
                new_idx = idx
                tip = (
                    f"<b>{item['item_name']}</b><br>"
                    f"{tr('col_qty_sold')}: {item['quantity_sold']}<br>"
                    f"{tr('col_total_sales')}: {item['total_sales']}"
                )
                QToolTip.showText(event.globalPosition().toPoint(), tip, self)
                break
        if new_idx != self._hover_idx:
            self._hover_idx = new_idx
            if new_idx == -1:
                QToolTip.hideText()
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_idx = -1
        QToolTip.hideText()
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._hit_boxes.clear()

        w = self.width()
        h = self.height()

        if not self._items:
            painter.setPen(QColor("#64748b"))
            painter.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, tr("chart_no_data"))
            return

        label_w = min(160, max(100, int(w * 0.34)))
        right_pad = 54
        top_pad = 10
        bottom_pad = 10
        plot_w = max(40, w - label_w - right_pad)
        plot_h = max(40, h - top_pad - bottom_pad)

        n = len(self._items)
        row_h = plot_h / max(1, n)
        bar_h = max(10.0, min(22.0, row_h * 0.62))
        max_qty = max([int(i["quantity_sold"]) for i in self._items] + [1])

        label_font = QFont(self.font())
        label_font.setPointSize(9)
        painter.setFont(label_font)

        for idx, item in enumerate(self._items):
            y_center = top_pad + row_h * (idx + 0.5)
            row_rect = QRectF(4, top_pad + row_h * idx, w - 8, row_h)
            self._hit_boxes.append((row_rect, item))

            if idx == self._hover_idx:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(37, 99, 235, 16))
                painter.drawRoundedRect(row_rect, 4, 4)

            # Menu item name
            painter.setPen(QColor("#1e293b"))
            name_rect = QRectF(8, y_center - 10, label_w - 14, 20)
            elided = painter.fontMetrics().elidedText(
                str(item["item_name"]), Qt.TextElideMode.ElideRight, int(name_rect.width())
            )
            painter.drawText(name_rect, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, elided)

            qty = int(item["quantity_sold"])
            bw = (qty / max_qty) * plot_w if max_qty > 0 else 0.0
            bar_rect = QRectF(label_w, y_center - bar_h / 2, max(4.0, bw), bar_h)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#2563eb" if idx != self._hover_idx else "#1d4ed8"))
            painter.drawRoundedRect(bar_rect, 4, 4)

            # Quantity label
            painter.setPen(QColor("#334155"))
            painter.drawText(
                QRectF(label_w + max(4.0, bw) + 6, y_center - 10, right_pad - 8, 20),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                str(qty),
            )
