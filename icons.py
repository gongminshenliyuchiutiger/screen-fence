"""集中管理 Font Awesome 6 圖示與應用程式徽章圖示。"""

import qtawesome as qta
from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtGui import QIcon, QPixmap, QPainter, QColor, QBrush, QPen


def fa(name: str, color: str = "#d1d5db", scale_factor: float = 1.0) -> QIcon:
    """取得 Font Awesome 6 Solid 圖示（自動加上 fa6s. 前綴）。"""
    full_name = name if "." in name else f"fa6s.{name}"
    return qta.icon(full_name, color=color, scale_factor=scale_factor)


def create_app_icon() -> QIcon:
    """以 Font Awesome 繪製沉穩現代的應用程式與系統匣圖示。"""
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Fluent 深藍灰圓角底色與微光細框
    painter.setBrush(QBrush(QColor("#1a1f2b")))
    painter.setPen(QPen(QColor("#3b82f6"), 3))
    painter.drawRoundedRect(QRectF(3, 3, 58, 58), 14, 14)

    # 中央繪製 Font Awesome 柵欄格線圖示
    glyph = fa("table-cells-large", color="#60a5fa").pixmap(34, 34)
    painter.drawPixmap(15, 15, glyph)

    painter.end()
    return QIcon(pixmap)
