"""現代化 Fluent Dark / Acrylic 樣式系統（參考 Stardock Fences 5 與 Coodesker 設計語言）。"""

import ctypes
import os
from PyQt6.QtCore import Qt, QRectF, QPointF
from PyQt6.QtGui import QColor, QPainter, QPen, QBrush, QPainterPath
from PyQt6.QtWidgets import QCheckBox, QMessageBox, QWidget

# 精選柵欄玻璃配色預設（低飽和、沉穩耐看）
FENCE_COLOR_PRESETS = [
    ("煙燻黑", "#141820"),
    ("深海藍", "#17253a"),
    ("板岩灰", "#232732"),
    ("午夜紫", "#211c33"),
    ("松林綠", "#152924"),
    ("暖炭棕", "#29221e"),
]

DEFAULT_FENCE_COLOR = "#141820"
DEFAULT_FENCE_OPACITY = 0.62


def apply_dark_titlebar(widget: QWidget) -> None:
    """透過 Windows 10/11 DWM API 將視窗原生標題欄切換為深色模式。"""
    if os.name != "nt" or widget is None:
        return
    try:
        hwnd = int(widget.winId())
        value = ctypes.c_int(1)
        # DWMWA_USE_IMMERSIVE_DARK_MODE = 20 (Windows 10 2004+ / Windows 11)
        res = ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd, 20, ctypes.byref(value), ctypes.sizeof(value)
        )
        if res != 0:
            # 較舊版 Windows 10 使用屬性碼 19
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, 19, ctypes.byref(value), ctypes.sizeof(value)
            )
    except Exception:
        pass


def ask_confirm(parent: QWidget | None, title: str, text: str) -> bool:
    """顯示統一深色風格與繁體中文按鈕的確認對話框。"""
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Icon.Question)
    box.setStyleSheet(MAIN_STYLE)
    yes_btn = box.addButton("確定", QMessageBox.ButtonRole.YesRole)
    no_btn = box.addButton("取消", QMessageBox.ButtonRole.NoRole)
    yes_btn.setObjectName("PrimaryButton")
    box.setDefaultButton(no_btn)
    apply_dark_titlebar(box)
    box.exec()
    return box.clickedButton() == yes_btn


class FluentCheckBox(QCheckBox):
    """高對比自繪核取方塊：邊框清晰可辨識、勾選狀態俐落明確。"""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(26)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        box_size = 18
        y_offset = (self.height() - box_size) / 2.0
        box_rect = QRectF(1.0, y_offset, box_size, box_size)

        checked = self.isChecked()
        hovered = self.underMouse()
        enabled = self.isEnabled()

        if checked:
            fill = QColor("#60a5fa") if hovered else QColor("#3b82f6")
            border = fill
            if not enabled:
                fill = QColor("#374151")
                border = fill
            painter.setBrush(QBrush(fill))
            painter.setPen(QPen(border, 1.5))
            painter.drawRoundedRect(box_rect, 4.5, 4.5)

            # 繪製銳利白色打勾符號
            check_path = QPainterPath()
            check_path.moveTo(QPointF(box_rect.left() + 4.3, box_rect.top() + 9.4))
            check_path.lineTo(QPointF(box_rect.left() + 7.6, box_rect.top() + 12.8))
            check_path.lineTo(QPointF(box_rect.left() + 13.8, box_rect.top() + 5.6))
            pen = QPen(QColor("#ffffff"), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(check_path)
        else:
            fill = QColor("#1c2333") if hovered else QColor("#11141c")
            border = QColor("#60a5fa") if hovered else QColor("#9ca3af")
            if not enabled:
                border = QColor("#4b5563")
            painter.setBrush(QBrush(fill))
            painter.setPen(QPen(border, 1.8))
            painter.drawRoundedRect(box_rect, 4.5, 4.5)

        # 繪製標籤文字
        text_rect = QRectF(box_size + 10.0, 0.0, self.width() - box_size - 12.0, self.height())
        text_color = QColor("#e5e7eb") if enabled else QColor("#6b7280")
        painter.setPen(text_color)
        painter.setFont(self.font())
        painter.drawText(
            text_rect,
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            self.text(),
        )
        painter.end()


MAIN_STYLE = """
QMainWindow, QDialog, QMessageBox, QInputDialog {
    background-color: #111318;
    color: #e5e7eb;
    font-family: "Microsoft JhengHei UI", "Microsoft JhengHei", "Segoe UI", sans-serif;
    font-size: 13px;
}
QLabel {
    color: #e5e7eb;
    background-color: transparent;
    font-family: "Microsoft JhengHei UI", "Microsoft JhengHei", "Segoe UI", sans-serif;
    font-size: 13px;
}
QWidget#RootWidget {
    background-color: #111318;
}
QFrame#Sidebar {
    background-color: #161922;
    border-right: 1px solid #242938;
}
QLabel#BrandTitle {
    color: #f9fafb;
    font-size: 16px;
    font-weight: bold;
}
QLabel#BrandSub {
    color: #6b7280;
    font-size: 11px;
}
QPushButton#NavButton {
    background-color: transparent;
    color: #9ca3af;
    border: none;
    border-radius: 8px;
    padding: 10px 14px;
    text-align: left;
    font-size: 13px;
    font-weight: 500;
}
QPushButton#NavButton:hover {
    background-color: #1f2433;
    color: #f3f4f6;
}
QPushButton#NavButton:checked {
    background-color: #232a3b;
    color: #ffffff;
    font-weight: bold;
    border-left: 3px solid #3b82f6;
}
QLabel#PageTitle {
    color: #f9fafb;
    font-size: 19px;
    font-weight: bold;
}
QLabel#SubtitleLabel {
    color: #9ca3af;
    font-size: 12px;
}
QLabel#SectionTitle {
    color: #d1d5db;
    font-size: 13px;
    font-weight: bold;
}
QLabel#CopyrightLabel {
    color: #4b5563;
    font-size: 11px;
}
QFrame#Card {
    background-color: #181c26;
    border: 1px solid #252b3b;
    border-radius: 12px;
}
QPushButton {
    background-color: #222736;
    color: #e5e7eb;
    border: 1px solid #30384d;
    border-radius: 8px;
    padding: 8px 14px;
    font-size: 13px;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #2b3245;
    border-color: #414b66;
    color: #ffffff;
}
QPushButton:pressed {
    background-color: #1d2230;
}
QPushButton:checked {
    background-color: #1d4ed8;
    border-color: #60a5fa;
    color: #ffffff;
}
QPushButton#PrimaryButton {
    background-color: #3b82f6;
    border: 1px solid #3b82f6;
    color: #ffffff;
    font-weight: bold;
}
QPushButton#PrimaryButton:hover {
    background-color: #2563eb;
    border-color: #60a5fa;
}
QPushButton#DangerButton {
    background-color: #222736;
    border: 1px solid #3d2a30;
    color: #fca5a5;
}
QPushButton#DangerButton:hover {
    background-color: #dc2626;
    border-color: #ef4444;
    color: #ffffff;
}
QListWidget {
    background-color: #13161e;
    border: 1px solid #252b3b;
    border-radius: 10px;
    color: #e5e7eb;
    padding: 6px;
    outline: none;
}
QListWidget::item {
    padding: 10px 12px;
    border-radius: 7px;
    margin-bottom: 2px;
}
QListWidget::item:hover {
    background-color: #1e2330;
}
QListWidget::item:selected {
    background-color: #252e42;
    color: #ffffff;
    border: 1px solid #3b82f6;
}
QLineEdit {
    background-color: #13161e;
    border: 1px solid #2d3548;
    border-radius: 8px;
    color: #f3f4f6;
    padding: 6px 10px;
    min-height: 22px;
    font-size: 13px;
}
QComboBox {
    background-color: #13161e;
    border: 1px solid #2d3548;
    border-radius: 8px;
    color: #f3f4f6;
    padding: 4px 10px;
    min-height: 26px;
    font-size: 13px;
}
QLineEdit:focus, QComboBox:focus {
    border-color: #3b82f6;
}
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 26px;
    border: none;
}
QComboBox::down-arrow {
    width: 0;
    height: 0;
    border-left: 5px solid transparent;
    border-right: 5px solid transparent;
    border-top: 6px solid #9ca3af;
}
QComboBox QAbstractItemView {
    background-color: #181c26;
    color: #e5e7eb;
    selection-background-color: #252e42;
    selection-color: #ffffff;
    border: 1px solid #30384d;
    border-radius: 6px;
    padding: 4px;
}
QTabWidget::pane {
    border: 1px solid #252b3b;
    border-radius: 10px;
    background-color: #161a23;
    padding: 10px;
}
QTabBar::tab {
    background-color: #181c26;
    color: #9ca3af;
    padding: 8px 18px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    margin-right: 4px;
    border: 1px solid #252b3b;
    border-bottom: none;
}
QTabBar::tab:selected {
    background-color: #222736;
    color: #ffffff;
    font-weight: bold;
    border-color: #3b82f6;
}
QSlider::groove:horizontal {
    height: 5px;
    background: #252b3b;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: #3b82f6;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: #f9fafb;
    border: 2px solid #3b82f6;
    width: 14px;
    height: 14px;
    margin: -6px 0;
    border-radius: 8px;
}
QSlider::handle:horizontal:hover {
    background: #60a5fa;
}
QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: rgba(156, 163, 175, 0.35);
    border-radius: 3px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: rgba(156, 163, 175, 0.65);
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
    height: 0px;
}
QMenu {
    background-color: #181c26;
    color: #e5e7eb;
    border: 1px solid #2e364a;
    border-radius: 8px;
    padding: 5px;
}
QMenu::item {
    padding: 7px 22px 7px 12px;
    border-radius: 5px;
}
QMenu::item:selected {
    background-color: #263147;
    color: #ffffff;
}
QMenu::separator {
    height: 1px;
    background: #283044;
    margin: 4px 8px;
}
"""


def _parse_rgb(color: str | None) -> tuple[int, int, int]:
    """安全解析顏色字串為 (r, g, b)，無效時回傳預設煙燻黑。"""
    if isinstance(color, str) and color:
        qcolor = QColor(color)
        if qcolor.isValid():
            return qcolor.red(), qcolor.green(), qcolor.blue()
    return 20, 24, 32


def get_dynamic_fence_style(
    color: str | None = DEFAULT_FENCE_COLOR,
    opacity: float = DEFAULT_FENCE_OPACITY,
    font_size: int = 13,
    ghost_mode: bool = False,
    is_hovered: bool = False,
    is_drag_over: bool = False,
) -> str:
    """產生仿 Fences 5 / Coodesker 風格的極簡深色毛玻璃柵欄樣式。"""
    r, g, b = _parse_rgb(color)

    try:
        bg_opacity = max(0.0, min(0.95, float(opacity)))
    except (TypeError, ValueError):
        bg_opacity = DEFAULT_FENCE_OPACITY

    try:
        safe_font_size = max(9, min(28, int(font_size)))
    except (TypeError, ValueError):
        safe_font_size = 13

    # 標題列比內容區稍微深一點，呈現 Coodesker / Fences 的層次感
    title_bg_opacity = min(0.92, bg_opacity + 0.14)
    border_rgba = "rgba(255, 255, 255, 0.16)"
    border_width = 1
    title_sep_rgba = "rgba(255, 255, 255, 0.08)"
    title_opacity = 0.96
    badge_bg_opacity = 0.14

    if is_drag_over:
        border_rgba = "rgba(96, 165, 250, 0.95)"
        border_width = 2
        bg_opacity = min(0.9, bg_opacity + 0.12)
        title_opacity = 1.0
    elif ghost_mode and not is_hovered:
        border_rgba = "rgba(255, 255, 255, 0.0)"
        title_sep_rgba = "rgba(255, 255, 255, 0.0)"
        title_bg_opacity = 0.0
        title_opacity = 0.0
        badge_bg_opacity = 0.0
        bg_opacity = bg_opacity * 0.25

    return f"""
        #FenceContainer {{
            background-color: rgba({r}, {g}, {b}, {bg_opacity:.3f});
            border: {border_width}px solid {border_rgba};
            border-radius: 12px;
        }}

        #TitleBarFrame {{
            background-color: rgba(10, 12, 18, {title_bg_opacity:.3f});
            border-top-left-radius: 11px;
            border-top-right-radius: 11px;
            border-bottom: 1px solid {title_sep_rgba};
        }}

        #FenceTitle {{
            color: rgba(243, 244, 246, {title_opacity:.3f});
            font-size: {safe_font_size}px;
            font-weight: 600;
            background: transparent;
            font-family: "Microsoft JhengHei UI", "Microsoft JhengHei", "Segoe UI", sans-serif;
        }}

        #CountBadge {{
            color: rgba(209, 213, 219, {title_opacity:.3f});
            background-color: rgba(255, 255, 255, {badge_bg_opacity:.3f});
            border-radius: 7px;
            padding: 1px 7px;
            font-size: 11px;
            font-weight: 600;
        }}

        #HeaderIconBtn {{
            background: transparent;
            border: none;
            border-radius: 6px;
            padding: 3px;
        }}

        #HeaderIconBtn:hover {{
            background-color: rgba(255, 255, 255, 0.12);
        }}

        #EmptyHint {{
            color: rgba(209, 213, 219, {0.58 * title_opacity:.3f});
            font-size: 12px;
            background: transparent;
            padding: 14px;
        }}

        QScrollArea {{
            border: none;
            background: transparent;
        }}

        #IconContainer {{
            background: transparent;
        }}

        QScrollBar:vertical {{
            background: transparent;
            width: 5px;
            margin: 3px 2px;
        }}

        QScrollBar::handle:vertical {{
            background: rgba(255, 255, 255, 0.24);
            border-radius: 2px;
            min-height: 22px;
        }}

        QScrollBar::handle:vertical:hover {{
            background: rgba(255, 255, 255, 0.48);
        }}

        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
            background: none;
            height: 0px;
        }}
    """


ICON_STYLE = """
QWidget#FileItem {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
}
QWidget#FileItem:hover {
    background-color: rgba(255, 255, 255, 24);
    border: 1px solid rgba(255, 255, 255, 42);
}
QWidget#FileItem[selected="true"] {
    background-color: rgba(59, 130, 246, 78);
    border: 1px solid rgba(96, 165, 250, 210);
}
QWidget#FileItem[selected="true"]:hover {
    background-color: rgba(59, 130, 246, 105);
    border: 1px solid rgba(147, 197, 253, 235);
}
QLabel#FileName {
    color: #f3f4f6;
    font-size: 11px;
    background: transparent;
    font-family: "Microsoft JhengHei UI", "Microsoft JhengHei", "Segoe UI", sans-serif;
}
QLineEdit#InlineRenameEdit {
    background-color: #0f131c;
    color: #ffffff;
    border: 1.5px solid #60a5fa;
    border-radius: 4px;
    padding: 1px 3px;
    font-size: 11px;
    selection-background-color: #3b82f6;
    selection-color: #ffffff;
}
"""
