"""互動吉祥物元件：載入 image/LiyuChillGuy.svg，支援懸停霓虹彩色發光抖動與自由拖曳。"""

import math
import os
import sys
from PyQt6.QtCore import Qt, QPoint, QRectF, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QWidget, QGraphicsDropShadowEffect, QMenu

import icons
import styles


def resolve_resource_path(rel_path: str) -> str:
    """同時支援 PyInstaller 打包環境（sys._MEIPASS）與原始碼目錄的資源路徑解析。"""
    candidates = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(os.path.join(meipass, rel_path))
        candidates.append(os.path.join(os.path.dirname(os.path.abspath(sys.executable)), rel_path))
    candidates.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), rel_path))

    for path in candidates:
        if os.path.exists(path):
            return path
    return candidates[-1]


class MascotWidget(QWidget):
    """可自由拖曳、懸停時霓虹彩色發光並趣味抖動的 SVG 吉祥物。"""

    position_changed = pyqtSignal(int, int)
    reset_requested = pyqtSignal()

    def __init__(self, svg_rel_path: str = "image/LiyuChillGuy.svg", parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip("LiyuChillGuy（按住左鍵可自由移動，右鍵可回到左下角）")

        # 預留外圍光暈與抖動空間，避免霓虹發光邊緣被裁切
        self._canvas_size = 124
        self._render_size = 86
        self.setFixedSize(self._canvas_size, self._canvas_size)

        self._pixmap = self._load_svg_pixmap(resolve_resource_path(svg_rel_path), self._render_size)

        # 狀態變數
        self._hovered = False
        self._dragging = False
        self._drag_offset = QPoint()
        self._has_custom_pos = False

        # 動畫參數（彩虹霓虹色相與抖動相位）
        self._phase = 0.0
        self._hue = 190
        self._angle = 0.0
        self._jitter_x = 0.0
        self._jitter_y = 0.0
        self._scale = 1.0

        # 陰影／霓虹發光特效
        self._glow = QGraphicsDropShadowEffect(self)
        self._glow.setOffset(0, 4)
        self._glow.setBlurRadius(14)
        self._glow.setColor(QColor(0, 0, 0, 140))
        self.setGraphicsEffect(self._glow)

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(30)  # ~33 FPS 流暢霓虹脈動與抖動
        self._anim_timer.timeout.connect(self._on_anim_tick)

    @staticmethod
    def _load_svg_pixmap(svg_path: str, size: int) -> QPixmap:
        """將 SVG 渲染為 2x 超取樣高清晰透明 QPixmap。"""
        scale = 2
        px = QPixmap(size * scale, size * scale)
        px.fill(Qt.GlobalColor.transparent)
        px.setDevicePixelRatio(scale)

        if os.path.exists(svg_path):
            renderer = QSvgRenderer(svg_path)
            if renderer.isValid():
                vb = renderer.viewBoxF()
                if vb.width() > 0 and vb.height() > 0:
                    ratio = min(size / vb.width(), size / vb.height())
                    w = vb.width() * ratio
                    h = vb.height() * ratio
                    target = QRectF((size - w) / 2.0, (size - h) / 2.0, w, h)
                else:
                    target = QRectF(0, 0, size, size)
                painter = QPainter(px)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                renderer.render(painter, target)
                painter.end()
        return px

    def set_has_custom_pos(self, custom: bool) -> None:
        self._has_custom_pos = bool(custom)

    def has_custom_pos(self) -> bool:
        return self._has_custom_pos

    def _on_anim_tick(self):
        self._phase += 0.42
        self._hue = (self._hue + 8) % 360

        # 霓虹彩虹循環發光
        neon = QColor.fromHsv(self._hue, 245, 255, 235)
        pulse = 22.0 + 10.0 * math.sin(self._phase * 0.7)
        self._glow.setOffset(0, 0)
        self._glow.setBlurRadius(pulse)
        self._glow.setColor(neon)

        # 趣味搖擺抖動（拖曳中稍微減輕幅度以保持跟手）
        amp = 0.45 if self._dragging else 1.0
        self._angle = 6.0 * math.sin(self._phase * 1.4) * amp
        self._jitter_x = 2.2 * math.cos(self._phase * 2.1) * amp
        self._jitter_y = 2.6 * math.sin(self._phase * 1.8) * amp
        self._scale = 1.06 if not self._dragging else 1.08

        self.update()

    def enterEvent(self, event):
        self._hovered = True
        if not self._anim_timer.isActive():
            self._anim_timer.start()
        self.raise_()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        if not self._dragging:
            self._stop_neon_animation()
        super().leaveEvent(event)

    def _stop_neon_animation(self):
        self._anim_timer.stop()
        self._angle = 0.0
        self._jitter_x = 0.0
        self._jitter_y = 0.0
        self._scale = 1.0
        self._glow.setOffset(0, 4)
        self._glow.setBlurRadius(14)
        self._glow.setColor(QColor(0, 0, 0, 140))
        self.update()

    def paintEvent(self, event):
        if self._pixmap.isNull():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        cx = self.width() / 2.0 + self._jitter_x
        cy = self.height() / 2.0 + self._jitter_y
        painter.translate(cx, cy)
        painter.rotate(self._angle)
        painter.scale(self._scale, self._scale)

        half = self._render_size / 2.0
        painter.drawPixmap(QRectF(-half, -half, self._render_size, self._render_size), self._pixmap, QRectF(self._pixmap.rect()))
        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._drag_offset = event.globalPosition().toPoint() - self.pos()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.raise_()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging and (event.buttons() & Qt.MouseButton.LeftButton):
            target = event.globalPosition().toPoint() - self._drag_offset
            parent = self.parentWidget()
            if parent is not None:
                max_x = max(0, parent.width() - self.width())
                max_y = max(0, parent.height() - self.height())
                nx = max(0, min(target.x(), max_x))
                ny = max(0, min(target.y(), max_y))
                self.move(nx, ny)
            else:
                self.move(target)
            self._has_custom_pos = True
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self.position_changed.emit(self.x(), self.y())
            if not self._hovered:
                self._stop_neon_animation()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.setStyleSheet(styles.MAIN_STYLE)
        reset_act = menu.addAction(icons.fa("rotate-left", color="#93c5fd"), "回到左下角預設位置")
        action = menu.exec(self.mapToGlobal(event.pos()))
        if action == reset_act:
            self._has_custom_pos = False
            self.reset_requested.emit()
