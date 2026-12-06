"""虛擬桌面柵欄視窗：支援拖曳框選、多選、框內拖曳換位置、F2 原地重新命名與跨柵欄拖放。"""

import json
import os
import re
import subprocess
import traceback
from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QLabel,
    QFrame,
    QGraphicsDropShadowEffect,
    QScrollArea,
    QGridLayout,
    QHBoxLayout,
    QMessageBox,
    QApplication,
    QFileIconProvider,
    QPushButton,
    QMenu,
    QInputDialog,
    QLineEdit,
    QRubberBand,
)
from PyQt6.QtCore import (
    Qt,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    QByteArray,
    pyqtSignal,
    QUrl,
    QTimer,
    QFileInfo,
    QMimeData,
    QEvent,
)
from PyQt6.QtGui import (
    QColor,
    QCursor,
    QDragEnterEvent,
    QDragMoveEvent,
    QDragLeaveEvent,
    QDropEvent,
    QDesktopServices,
    QDrag,
    QIcon,
    QKeyEvent,
    QPainter,
    QPen,
    QBrush,
    QPainterPath,
)
import desktop_bridge
import icons
import rules
import styles

# 內部拖放專用 MIME 型別（支援單筆與多筆批次拖曳）
INTERNAL_MIME_TYPE = "application/x-screen-fence-item"
INVALID_FILENAME_RE = re.compile(r'[<>:"/\\|?*]')

# 共用圖示提供者與快取
_ICON_PROVIDER: QFileIconProvider | None = None
_ICON_CACHE: dict[str, QIcon] = {}

COLLAPSED_HEIGHT = 56
MIN_EXPANDED_WIDTH = 180
MIN_EXPANDED_HEIGHT = 120
RESIZE_MARGIN = 16
SNAP_GRID = 10

SORT_LABELS = {
    "name": "依名稱排序",
    "mtime": "依修改時間排序",
    "size": "依檔案大小排序",
    "type": "依檔案類型排序",
    "manual": "手動順序",
}


def get_icon_provider() -> QFileIconProvider:
    global _ICON_PROVIDER
    if _ICON_PROVIDER is None:
        _ICON_PROVIDER = QFileIconProvider()
    return _ICON_PROVIDER


def get_file_icon(file_path: str) -> QIcon | None:
    abs_path = os.path.abspath(file_path)
    if abs_path in _ICON_CACHE:
        return _ICON_CACHE[abs_path]

    if not os.path.exists(abs_path):
        return None

    try:
        info = QFileInfo(abs_path)
        icon = get_icon_provider().icon(info)
        if icon and not icon.isNull():
            _ICON_CACHE[abs_path] = icon
            return icon
        return None
    except Exception as e:
        print(f"取得圖示失敗 ({abs_path}): {e}")
        return None


def clear_icon_cache(file_path: str | None = None) -> None:
    """清除指定路徑或全部圖示快取。"""
    if file_path is None:
        _ICON_CACHE.clear()
    else:
        _ICON_CACHE.pop(os.path.abspath(file_path), None)


def reveal_in_explorer(file_path: str) -> None:
    """在檔案總管中開啟並選取指定檔案。"""
    abs_path = os.path.abspath(file_path)
    if not os.path.exists(abs_path):
        return
    try:
        if os.name == "nt":
            subprocess.Popen(["explorer", "/select,", abs_path])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(abs_path)))
    except Exception as e:
        print(f"開啟檔案總管失敗: {e}")


class _SelectionBox(QWidget):
    """自繪半透明藍色框選方框（避免 Windows 原生 QRubberBand 樣式過淡看不清）。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(0.75, 0.75, max(0.0, self.width() - 1.5), max(0.0, self.height() - 1.5))
        painter.setBrush(QBrush(QColor(59, 130, 246, 68)))
        painter.setPen(QPen(QColor(96, 165, 250, 235), 1.5))
        painter.drawRoundedRect(rect, 4.0, 4.0)
        painter.end()


class _InlineRenameEdit(QLineEdit):
    """原地重新命名輸入框：支援 Enter 確認、Esc 取消與失焦確認。"""

    commit_requested = pyqtSignal(str)
    cancel_requested = pyqtSignal()

    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setObjectName("InlineRenameEdit")
        self._finished = False

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._finish(commit=True)
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape:
            self._finish(commit=False)
            event.accept()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self._finish(commit=True)

    def _finish(self, commit: bool):
        if self._finished:
            return
        self._finished = True
        if commit:
            self.commit_requested.emit(self.text())
        else:
            self.cancel_requested.emit()


class FileItem(QWidget):
    clicked = pyqtSignal(str, object)  # (path, Qt.KeyboardModifier)
    double_clicked = pyqtSignal(str)
    virtual_remove_requested = pyqtSignal(list)
    trash_requested = pyqtSignal(list)
    renamed = pyqtSignal(str, str)  # (old_path, new_path)

    def __init__(
        self,
        file_path: str,
        fence_id: str,
        view_mode: str = "icon",
        get_selected_paths_cb=None,
        open_paths_cb=None,
    ):
        super().__init__()
        self.file_path = os.path.abspath(file_path)
        self.fence_id = fence_id
        self.view_mode = view_mode
        self._get_selected_paths_cb = get_selected_paths_cb
        self._open_paths_cb = open_paths_cb
        self.drag_start_pos: QPoint | None = None
        self._selected = False
        self._rename_edit: _InlineRenameEdit | None = None
        self._is_lnk = self.file_path.lower().endswith(".lnk")

        self.setObjectName("FileItem")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setProperty("selected", False)
        self._hovered = False
        self.setStyleSheet(styles.ICON_STYLE)

        if view_mode == "icon":
            self.setFixedSize(82, 98)
            self.item_layout = QVBoxLayout(self)
        else:
            self.setFixedHeight(38)
            self.item_layout = QHBoxLayout(self)

        self.item_layout.setContentsMargins(6, 5, 6, 5)
        self.item_layout.setSpacing(6)

        try:
            icon = get_file_icon(self.file_path)

            self.icon_label = QLabel()
            icon_size = 44 if view_mode == "icon" else 22
            if icon and not icon.isNull():
                self.icon_label.setPixmap(icon.pixmap(icon_size, icon_size))
            else:
                fa_name = "folder" if os.path.isdir(self.file_path) else "file"
                fallback = icons.fa(fa_name, color="#93c5fd")
                self.icon_label.setPixmap(fallback.pixmap(icon_size, icon_size))

            self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            if view_mode != "icon":
                self.icon_label.setFixedSize(26, 26)
            self.item_layout.addWidget(self.icon_label)

            name = os.path.basename(self.file_path) or self.file_path
            display_name = name[:-4] if self._is_lnk else name
            if view_mode == "icon" and len(display_name) > 16:
                display_name = display_name[:13] + "..."

            self.name_label = QLabel(display_name)
            self.name_label.setObjectName("FileName")
            if view_mode == "icon":
                self.name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                self.name_label.setWordWrap(True)
            else:
                self.name_label.setAlignment(
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
                )

            text_shadow = QGraphicsDropShadowEffect(self.name_label)
            text_shadow.setBlurRadius(6)
            text_shadow.setOffset(0, 1)
            text_shadow.setColor(QColor(0, 0, 0, 210))
            self.name_label.setGraphicsEffect(text_shadow)

            self.item_layout.addWidget(self.name_label, 1)
            self.setToolTip(f"{name}\n位置：{self.file_path}")
        except Exception as e:
            print(f"建立檔案項目失敗 ({file_path}): {e}")

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(1.0, 1.0, max(0.0, self.width() - 2.0), max(0.0, self.height() - 2.0))

        if self._selected:
            fill = QColor(59, 130, 246, 135) if self._hovered else QColor(59, 130, 246, 110)
            border = QColor(147, 197, 253, 250) if self._hovered else QColor(96, 165, 250, 235)
            painter.setBrush(QBrush(fill))
            painter.setPen(QPen(border, 1.8))
            painter.drawRoundedRect(rect, 8.0, 8.0)

            # 右上角繪製清晰的藍色白色打勾選取徽章
            badge_d = 15.0
            bx = self.width() - badge_d - 4.0
            by = 4.0 if self.view_mode == "icon" else (self.height() - badge_d) / 2.0
            painter.setBrush(QBrush(QColor("#2563eb")))
            painter.setPen(QPen(QColor("#ffffff"), 1.2))
            painter.drawEllipse(QRectF(bx, by, badge_d, badge_d))

            check = QPainterPath()
            check.moveTo(QPointF(bx + 3.8, by + 7.6))
            check.lineTo(QPointF(bx + 6.4, by + 10.3))
            check.lineTo(QPointF(bx + 11.2, by + 4.8))
            painter.setPen(
                QPen(
                    QColor("#ffffff"),
                    1.8,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
            )
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(check)
        elif self._hovered:
            painter.setBrush(QBrush(QColor(255, 255, 255, 28)))
            painter.setPen(QPen(QColor(255, 255, 255, 60), 1.0))
            painter.drawRoundedRect(rect, 8.0, 8.0)

        painter.end()

    def is_selected(self) -> bool:
        return self._selected

    def set_selected(self, selected: bool) -> None:
        selected = bool(selected)
        if self._selected == selected:
            return
        self._selected = selected
        self.setProperty("selected", selected)
        self.update()

    def start_inline_rename(self) -> None:
        """原地切換為輸入框以重新命名實體檔案（同 Windows 桌面 F2 手感）。"""
        if self._rename_edit is not None or not os.path.exists(self.file_path):
            return

        full_name = os.path.basename(self.file_path)
        is_dir = os.path.isdir(self.file_path)
        edit_text = full_name[:-4] if self._is_lnk else full_name

        edit = _InlineRenameEdit(edit_text, self)
        if self.view_mode == "icon":
            edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
            edit.setFixedHeight(22)
        else:
            edit.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            edit.setFixedHeight(24)

        edit.commit_requested.connect(self._commit_rename)
        edit.cancel_requested.connect(self._cancel_rename)

        self._rename_edit = edit
        self.name_label.hide()
        self.item_layout.addWidget(edit, 1)
        edit.setFocus()

        # 比照 Windows 桌面：一般檔案僅反白主檔名（不含副檔名），資料夾與捷徑全選
        if not is_dir and not self._is_lnk and "." in edit_text:
            dot_idx = edit_text.rfind(".")
            if dot_idx > 0:
                edit.setSelection(0, dot_idx)
            else:
                edit.selectAll()
        else:
            edit.selectAll()

    def _cleanup_rename_edit(self) -> None:
        if self._rename_edit is not None:
            edit = self._rename_edit
            self._rename_edit = None
            self.item_layout.removeWidget(edit)
            edit.deleteLater()
        self.name_label.show()

    def _cancel_rename(self) -> None:
        self._cleanup_rename_edit()

    def _commit_rename(self, raw_text: str) -> None:
        self._cleanup_rename_edit()
        new_name = raw_text.strip()
        if not new_name:
            return

        if INVALID_FILENAME_RE.search(new_name):
            QMessageBox.warning(
                self.window(),
                "無效的檔案名稱",
                '檔案名稱不可包含以下字元：\n\\ / : * ? " < > |',
            )
            return

        if self._is_lnk and not new_name.lower().endswith(".lnk"):
            new_name += ".lnk"

        old_name = os.path.basename(self.file_path)
        if new_name == old_name:
            return

        parent_dir = os.path.dirname(self.file_path)
        new_path = os.path.abspath(os.path.join(parent_dir, new_name))

        # Windows 允許僅變更大小寫的重新命名
        if os.path.exists(new_path) and os.path.normcase(new_path) != os.path.normcase(self.file_path):
            QMessageBox.warning(
                self.window(), "名稱重複", f"桌面上已存在同名項目「{new_name}」。"
            )
            return

        try:
            os.rename(self.file_path, new_path)
            old_path = self.file_path
            clear_icon_cache(old_path)
            clear_icon_cache(new_path)
            self.file_path = new_path
            self.renamed.emit(old_path, new_path)
        except PermissionError:
            QMessageBox.warning(
                self.window(),
                "權限不足",
                f"無法重新命名「{old_name}」，該項目可能受系統管理員權限保護。",
            )
        except OSError as e:
            QMessageBox.warning(self.window(), "重新命名失敗", f"無法重新命名檔案：\n{e}")

    def _get_action_targets(self) -> list[str]:
        """若目前項目在選取清單內，回傳所有選取項目；否則僅回傳自身。"""
        if self._get_selected_paths_cb:
            selected = self._get_selected_paths_cb()
            if selected and any(
                os.path.normcase(p) == os.path.normcase(self.file_path) for p in selected
            ):
                return list(selected)
        return [self.file_path]

    def mouseDoubleClickEvent(self, event):
        if self._rename_edit is not None:
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self.double_clicked.emit(self.file_path)
            event.accept()

    def mousePressEvent(self, event):
        if self._rename_edit is not None:
            super().mousePressEvent(event)
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_start_pos = event.pos()
            # 若已選取且沒有按修飾鍵，先保留多選狀態以便直接批次拖曳；放開沒拖再改為單選
            mods = event.modifiers()
            if not self._selected or (mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)):
                self.clicked.emit(self.file_path, mods)
            event.accept()
            return
        if event.button() == Qt.MouseButton.RightButton:
            if not self._selected:
                self.clicked.emit(self.file_path, Qt.KeyboardModifier.NoModifier)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self.drag_start_pos is not None:
                mods = event.modifiers()
                if not (mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)):
                    self.clicked.emit(self.file_path, Qt.KeyboardModifier.NoModifier)
            self.drag_start_pos = None
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event):
        if self._rename_edit is not None:
            return
        if not (event.buttons() & Qt.MouseButton.LeftButton) or not self.drag_start_pos:
            return
        if (event.pos() - self.drag_start_pos).manhattanLength() < QApplication.startDragDistance():
            return

        self.drag_start_pos = None
        targets = [os.path.abspath(p) for p in self._get_action_targets() if os.path.exists(p)]
        if not targets:
            return

        drag = QDrag(self)
        mime_data = QMimeData()

        payload = json.dumps(
            {
                "source_fence_id": self.fence_id,
                "path": targets[0],
                "paths": targets,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        mime_data.setData(INTERNAL_MIME_TYPE, QByteArray(payload))
        drag.setMimeData(mime_data)

        icon = get_file_icon(self.file_path)
        if icon:
            drag.setPixmap(icon.pixmap(48, 48))
            drag.setHotSpot(QPoint(24, 24))

        action = drag.exec(Qt.DropAction.MoveAction | Qt.DropAction.CopyAction)

        # 若未落在任何柵欄內且游標不在本程式任何視窗上，自動移出柵欄
        if action == Qt.DropAction.IgnoreAction:
            release_pos = QCursor.pos()
            if QApplication.widgetAt(release_pos) is None:
                self.virtual_remove_requested.emit(targets)

    def contextMenuEvent(self, event):
        try:
            targets = self._get_action_targets()
            count = len(targets)
            menu = QMenu(self)
            menu.setStyleSheet(styles.MAIN_STYLE)

            if count > 1:
                open_action = menu.addAction(
                    icons.fa("arrow-up-right-from-square", color="#93c5fd"),
                    f"開啟選取項目 ({count})",
                )
                copy_path_action = menu.addAction(
                    icons.fa("copy", color="#d1d5db"), f"複製完整路徑 ({count})"
                )
                menu.addSeparator()
                remove_action = menu.addAction(
                    icons.fa("arrow-right-from-bracket", color="#fbbf24"),
                    f"移出此柵欄 ({count})",
                )
                trash_action = menu.addAction(
                    icons.fa("trash-can", color="#f87171"),
                    f"移至資源回收筒 ({count})...",
                )
                reveal_action = None
                rename_action = None
            else:
                open_action = menu.addAction(
                    icons.fa("arrow-up-right-from-square", color="#93c5fd"), "開啟檔案"
                )
                reveal_action = menu.addAction(
                    icons.fa("folder-open", color="#d1d5db"), "在檔案總管中顯示"
                )
                copy_path_action = menu.addAction(
                    icons.fa("copy", color="#d1d5db"), "複製完整路徑"
                )
                rename_action = menu.addAction(
                    icons.fa("pen", color="#93c5fd"), "重新命名 (F2)"
                )
                menu.addSeparator()
                remove_action = menu.addAction(
                    icons.fa("arrow-right-from-bracket", color="#fbbf24"),
                    "移出此柵欄（不刪檔案）",
                )
                trash_action = menu.addAction(
                    icons.fa("trash-can", color="#f87171"), "移至資源回收筒..."
                )

            action = menu.exec(self.mapToGlobal(event.pos()))
            if action == open_action:
                if count > 1 and self._open_paths_cb:
                    self._open_paths_cb(targets)
                else:
                    self.double_clicked.emit(self.file_path)
            elif reveal_action is not None and action == reveal_action:
                reveal_in_explorer(self.file_path)
            elif action == copy_path_action:
                clipboard = QApplication.clipboard()
                if clipboard:
                    clipboard.setText("\n".join(os.path.abspath(p) for p in targets))
            elif rename_action is not None and action == rename_action:
                self.start_inline_rename()
            elif action == remove_action:
                self.virtual_remove_requested.emit(targets)
            elif action == trash_action:
                self.trash_requested.emit(targets)
        except Exception as e:
            print(f"檔案右鍵選單錯誤: {e}")


class FenceWindow(QWidget):
    moved = pyqtSignal(str, int, int)
    resized = pyqtSignal(str, int, int)
    settings_changed = pyqtSignal(str, dict)
    settings_requested = pyqtSignal(str)
    title_renamed = pyqtSignal(str, str)
    delete_requested = pyqtSignal(str)
    create_fence_requested = pyqtSignal()
    lock_toggled = pyqtSignal(str, bool)
    items_transferred = pyqtSignal(str, str, list)  # (source_fid, target_fid, paths)
    external_files_dropped = pyqtSignal(str, list)  # (target_fid, paths)
    items_virtual_removed = pyqtSignal(str, list)  # (fid, paths)
    items_trashed = pyqtSignal(str, list)  # (fid, paths)
    items_reordered = pyqtSignal(str, list)  # (fid, ordered_paths)
    item_renamed = pyqtSignal(str, str, str)  # (fid, old_path, new_path)

    def __init__(
        self,
        fence_id: str,
        title: str,
        x: int,
        y: int,
        w: int,
        h: int,
        pinned_paths: list[str] | None = None,
        excluded_paths: list[str] | None = None,
        auto_rules: dict | None = None,
        settings: dict | None = None,
        is_desktop_box: bool = False,
    ):
        super().__init__()
        self.fence_id = fence_id
        self.is_desktop_box = bool(is_desktop_box)
        self.pinned_paths: list[str] = list(dict.fromkeys(pinned_paths or []))
        self.excluded_paths: list[str] = list(dict.fromkeys(excluded_paths or []))
        self.auto_rules: dict = rules.normalize_rule(auto_rules)
        self.display_paths: list[str] = []
        self._item_widgets: list[FileItem] = []
        self.selected_paths: set[str] = set()  # 存放 normcase 路徑
        self._last_clicked_path: str | None = None
        self._refreshing = False

        # 自繪高對比藍色框選框
        self._rubber_band: _SelectionBox | None = None
        self._rubber_origin: QPoint | None = None
        self._rubber_base_selection: set[str] = set()

        self.settings = {
            "color": styles.DEFAULT_FENCE_COLOR,
            "opacity": styles.DEFAULT_FENCE_OPACITY,
            "font_size": 13,
            "ghost_mode": False,
            "view_mode": "icon",
            "sort_by": "name",
            "collapsed": False,
            "expanded_h": max(MIN_EXPANDED_HEIGHT, int(h)),
            "locked": False,
        }
        if settings:
            self.settings.update(settings)

        self.locked = bool(self.settings.get("locked", False))
        self.is_hovered = False
        self.is_drag_over = False
        self.old_pos: QPoint | None = None
        self.resizing: str | None = None
        self._drag_changed = False
        self._resize_changed = False

        self.setWindowTitle(title)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnBottomHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        safe_w = max(MIN_EXPANDED_WIDTH, int(w))
        safe_h = max(MIN_EXPANDED_HEIGHT, int(h))
        safe_x, safe_y = self._clamp_to_screens(int(x), int(y), safe_w, safe_h)

        if self.settings["collapsed"]:
            self.setMinimumHeight(COLLAPSED_HEIGHT)
            self.setMaximumHeight(COLLAPSED_HEIGHT)
            self.setGeometry(safe_x, safe_y, safe_w, COLLAPSED_HEIGHT)
        else:
            self.setMinimumHeight(MIN_EXPANDED_HEIGHT)
            self.setMaximumHeight(16777215)
            self.setGeometry(safe_x, safe_y, safe_w, safe_h)

        self.refresh_timer = QTimer(self)
        self.refresh_timer.setSingleShot(True)
        self.refresh_timer.timeout.connect(self._do_refresh_icons)

        self.resize_timer = QTimer(self)
        self.resize_timer.setSingleShot(True)
        self.resize_timer.timeout.connect(self.refresh_icons)

        self.init_ui(title)
        self.update_appearance()

    @staticmethod
    def _clamp_to_screens(x: int, y: int, w: int, h: int) -> tuple[int, int]:
        screens = QApplication.screens()
        if not screens:
            return x, y

        window_rect = QRect(x, y, w, h)
        for screen in screens:
            if screen.availableGeometry().intersects(window_rect):
                return x, y

        primary = QApplication.primaryScreen()
        if primary:
            avail = primary.availableGeometry()
            clamped_x = max(avail.left(), min(x, avail.right() - min(w, avail.width())))
            clamped_y = max(avail.top(), min(y, avail.bottom() - min(h, avail.height())))
            return clamped_x, clamped_y
        return 100, 100

    def init_ui(self, title: str):
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(10, 10, 10, 10)

        self.container = QFrame()
        self.container.setObjectName("FenceContainer")
        self.container.setMouseTracking(True)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(24)
        shadow.setXOffset(0)
        shadow.setYOffset(6)
        shadow.setColor(QColor(0, 0, 0, 155))
        self.container.setGraphicsEffect(shadow)

        self.container_layout = QVBoxLayout(self.container)
        self.container_layout.setContentsMargins(0, 0, 0, 6)
        self.container_layout.setSpacing(0)

        # 獨立標題欄（拖曳此處移動視窗、雙擊捲簾收合）
        self.title_bar_frame = QFrame()
        self.title_bar_frame.setObjectName("TitleBarFrame")
        self.title_bar_frame.setFixedHeight(34)
        self.title_bar_frame.setMouseTracking(True)

        title_bar = QHBoxLayout(self.title_bar_frame)
        title_bar.setContentsMargins(12, 0, 8, 0)
        title_bar.setSpacing(6)

        self.lock_indicator = QLabel()
        self.lock_indicator.setPixmap(icons.fa("lock", color="#93c5fd").pixmap(11, 11))
        self.lock_indicator.setFixedSize(14, 14)
        self.lock_indicator.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_bar.addWidget(self.lock_indicator)

        self.title_label = QLabel()
        self.title_label.setObjectName("FenceTitle")
        self.title_label.setAlignment(
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        )
        title_bar.addWidget(self.title_label)

        title_bar.addStretch(1)

        self.view_mode_btn = QPushButton()
        self.view_mode_btn.setObjectName("HeaderIconBtn")
        self.view_mode_btn.setIconSize(QSize(12, 12))
        self.view_mode_btn.setFixedSize(24, 24)
        self.view_mode_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.view_mode_btn.clicked.connect(self.toggle_view_mode)
        title_bar.addWidget(self.view_mode_btn)

        self.sort_btn = QPushButton()
        self.sort_btn.setObjectName("HeaderIconBtn")
        self.sort_btn.setIcon(icons.fa("arrow-down-wide-short", color="#d1d5db"))
        self.sort_btn.setIconSize(QSize(12, 12))
        self.sort_btn.setFixedSize(24, 24)
        self.sort_btn.setToolTip("排序方式")
        self.sort_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sort_btn.clicked.connect(self.show_sort_menu)
        title_bar.addWidget(self.sort_btn)

        self.settings_btn = QPushButton()
        self.settings_btn.setObjectName("HeaderIconBtn")
        self.settings_btn.setIcon(icons.fa("sliders", color="#d1d5db"))
        self.settings_btn.setIconSize(QSize(12, 12))
        self.settings_btn.setFixedSize(24, 24)
        self.settings_btn.setToolTip("外觀與分類規則")
        self.settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_btn.clicked.connect(lambda: self.settings_requested.emit(self.fence_id))
        title_bar.addWidget(self.settings_btn)

        self.fold_btn = QPushButton()
        self.fold_btn.setObjectName("HeaderIconBtn")
        self.fold_btn.setFixedSize(24, 24)
        self.fold_btn.setIconSize(QSize(11, 11))
        self.fold_btn.setToolTip("捲起／展開柵欄（雙擊標題欄亦可切換）")
        self.fold_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.fold_btn.clicked.connect(self.toggle_fold)
        title_bar.addWidget(self.fold_btn)

        self.container_layout.addWidget(self.title_bar_frame)

        # 內容區（支援滑鼠拖曳框選）
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.icon_container = QWidget()
        self.icon_container.setObjectName("IconContainer")
        self.icon_container.setMouseTracking(True)
        self.grid_layout = QGridLayout(self.icon_container)
        self.grid_layout.setSpacing(6)
        self.grid_layout.setContentsMargins(10, 8, 10, 6)
        self.grid_layout.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
        )

        self._rubber_band = _SelectionBox(self.icon_container)

        self.scroll.setWidget(self.icon_container)
        self.container_layout.addWidget(self.scroll)

        self.layout.addWidget(self.container)

        # 所有子元件建立完成後才安裝事件過濾器
        self.title_bar_frame.installEventFilter(self)
        self.title_label.installEventFilter(self)
        self.icon_container.installEventFilter(self)

        self._update_title_display()
        self._update_header_icons_visibility()

        if self.settings["collapsed"]:
            self.scroll.hide()

    # ---------------- 選取與框選邏輯 ----------------

    def get_selected_paths(self) -> list[str]:
        """依目前顯示順序回傳所有已選取的實體路徑。"""
        return [
            p for p in self.display_paths if os.path.normcase(os.path.abspath(p)) in self.selected_paths
        ]

    def clear_selection(self) -> None:
        self.selected_paths.clear()
        self._sync_selection_visuals()

    def select_all_items(self) -> None:
        self.selected_paths = {os.path.normcase(os.path.abspath(p)) for p in self.display_paths}
        self._sync_selection_visuals()

    def _sync_selection_visuals(self) -> None:
        for widget in self._item_widgets:
            norm = os.path.normcase(os.path.abspath(widget.file_path))
            widget.set_selected(norm in self.selected_paths)

    def _handle_item_clicked(self, path: str, modifiers) -> None:
        self.setFocus()
        norm = os.path.normcase(os.path.abspath(path))
        ctrl = bool(modifiers & Qt.KeyboardModifier.ControlModifier)
        shift = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)

        if shift and self._last_clicked_path and self.display_paths:
            norms = [os.path.normcase(os.path.abspath(p)) for p in self.display_paths]
            last_norm = os.path.normcase(os.path.abspath(self._last_clicked_path))
            if last_norm in norms and norm in norms:
                i1, i2 = norms.index(last_norm), norms.index(norm)
                lo, hi = min(i1, i2), max(i1, i2)
                if not ctrl:
                    self.selected_paths.clear()
                self.selected_paths.update(norms[lo : hi + 1])
            else:
                self.selected_paths = {norm}
        elif ctrl:
            if norm in self.selected_paths:
                self.selected_paths.remove(norm)
            else:
                self.selected_paths.add(norm)
            self._last_clicked_path = path
        else:
            self.selected_paths = {norm}
            self._last_clicked_path = path

        self._sync_selection_visuals()

    def _update_rubber_band_selection(self, rect: QRect) -> None:
        new_selection = set(self._rubber_base_selection)
        for widget in self._item_widgets:
            if widget.geometry().intersects(rect):
                new_selection.add(os.path.normcase(os.path.abspath(widget.file_path)))
        self.selected_paths = new_selection
        self._sync_selection_visuals()

    def keyPressEvent(self, event: QKeyEvent):
        key = event.key()
        mods = event.modifiers()

        if key == Qt.Key.Key_F2:
            selected = self.get_selected_paths()
            if len(selected) == 1:
                target_norm = os.path.normcase(os.path.abspath(selected[0]))
                for w in self._item_widgets:
                    if os.path.normcase(os.path.abspath(w.file_path)) == target_norm:
                        w.start_inline_rename()
                        event.accept()
                        return
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            selected = self.get_selected_paths()
            if selected:
                self.open_files(selected)
                event.accept()
                return
        elif key == Qt.Key.Key_Delete:
            selected = self.get_selected_paths()
            if selected:
                self._handle_trash_request(selected)
                event.accept()
                return
        elif key == Qt.Key.Key_A and (mods & Qt.KeyboardModifier.ControlModifier):
            self.select_all_items()
            event.accept()
            return
        elif key == Qt.Key.Key_Escape:
            self.clear_selection()
            event.accept()
            return

        super().keyPressEvent(event)

    # ---------------- 標題與外觀 ----------------

    def _update_title_display(self):
        self.title_label.setText(self.windowTitle())
        self.title_bar_frame.setToolTip(
            f"{self.windowTitle()}（共 {len(self.display_paths)} 個項目，雙擊捲起／展開）"
        )
        fold_icon = "chevron-down" if self.settings.get("collapsed") else "chevron-up"
        self.fold_btn.setIcon(icons.fa(fold_icon, color="#d1d5db"))
        is_list = self.settings.get("view_mode", "icon") == "list"
        self.view_mode_btn.setIcon(icons.fa("grip" if is_list else "list", color="#d1d5db"))
        self.view_mode_btn.setToolTip("切換為原圖示模式" if is_list else "切換為列表模式")
        self._update_header_icons_visibility()

    def toggle_view_mode(self):
        curr = self.settings.get("view_mode", "icon")
        self.settings["view_mode"] = "list" if curr == "icon" else "icon"
        self._update_title_display()
        self.refresh_icons()
        self.settings_changed.emit(self.fence_id, self.settings)

    def _update_header_icons_visibility(self):
        ghost_hidden = (
            bool(self.settings.get("ghost_mode")) and not self.is_hovered and not self.is_drag_over
        )
        self.lock_indicator.setVisible(self.locked and not ghost_hidden)
        show_actions = self.is_hovered or self.is_drag_over
        self.view_mode_btn.setVisible(show_actions)
        self.sort_btn.setVisible(show_actions)
        self.settings_btn.setVisible(show_actions)
        self.fold_btn.setVisible(show_actions or bool(self.settings.get("collapsed")))

    def to_spec(self) -> dict:
        return {
            "id": self.fence_id,
            "title": self.windowTitle(),
            "x": self.x(),
            "y": self.y(),
            "w": self.width(),
            "h": self.height(),
            "pinned_paths": list(self.pinned_paths),
            "excluded_paths": list(self.excluded_paths),
            "auto_rules": dict(self.auto_rules),
            "settings": dict(self.settings),
            "is_desktop_box": self.is_desktop_box,
        }

    def set_display_paths(self, paths: list[str]):
        sort_by = self.settings.get("sort_by", "name")
        self.display_paths = rules.sort_file_paths(paths, sort_by)
        valid_norms = {os.path.normcase(os.path.abspath(p)) for p in self.display_paths}
        self.selected_paths &= valid_norms
        self._update_title_display()
        self.refresh_icons()

    def eventFilter(self, obj, event):
        title_lbl = getattr(self, "title_label", None)
        title_bar = getattr(self, "title_bar_frame", None)
        icon_cont = getattr(self, "icon_container", None)

        # 雙擊標題欄 → 捲簾收合／展開
        if obj in (title_lbl, title_bar) and event.type() == QEvent.Type.MouseButtonDblClick:
            self.toggle_fold()
            return True

        # 內容區空白處 → Rubber Band 拖曳框選（同 Windows 桌面手感）
        if obj is icon_cont:
            etype = event.type()
            if etype == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self.setFocus()
                # 若點擊在右／下縮放邊緣，交由 FenceWindow 處理視窗縮放
                win_pos = self.mapFromGlobal(event.globalPosition().toPoint())
                if not self.locked and self._detect_resize_edge(win_pos):
                    return False

                ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
                if not ctrl:
                    self.clear_selection()
                self._rubber_base_selection = set(self.selected_paths) if ctrl else set()
                self._rubber_origin = event.pos()
                if self._rubber_band:
                    self._rubber_band.setGeometry(QRect(self._rubber_origin, QSize()))
                    self._rubber_band.raise_()
                    self._rubber_band.show()
                return True

            if etype == QEvent.Type.MouseMove and self._rubber_origin is not None:
                rect = QRect(self._rubber_origin, event.pos()).normalized()
                if self._rubber_band:
                    self._rubber_band.setGeometry(rect)
                self._update_rubber_band_selection(rect)
                return True

            if etype == QEvent.Type.MouseButtonRelease and self._rubber_origin is not None:
                self._rubber_origin = None
                self._rubber_base_selection = set()
                if self._rubber_band:
                    self._rubber_band.hide()
                return True

        return super().eventFilter(obj, event)

    def edit_title(self):
        new_title, ok = QInputDialog.getText(
            self, "重新命名柵欄", "請輸入新名稱:", text=self.windowTitle()
        )
        cleaned = new_title.strip()
        if ok and cleaned and cleaned != self.windowTitle():
            self.set_title(cleaned)
            self.title_renamed.emit(self.fence_id, cleaned)

    def show_sort_menu(self):
        menu = QMenu(self)
        menu.setStyleSheet(styles.MAIN_STYLE)
        current_sort = self.settings.get("sort_by", "name")
        for key, label in SORT_LABELS.items():
            icon_name = "check" if key == current_sort else "sort"
            icon_color = "#60a5fa" if key == current_sort else "#6b7280"
            act = menu.addAction(icons.fa(icon_name, color=icon_color), label)
            act.triggered.connect(lambda _checked=False, k=key: self.set_sort_by(k))
        menu.exec(self.sort_btn.mapToGlobal(QPoint(0, self.sort_btn.height())))

    def set_sort_by(self, sort_by: str):
        if sort_by in SORT_LABELS and self.settings.get("sort_by") != sort_by:
            self.settings["sort_by"] = sort_by
            self.display_paths = rules.sort_file_paths(self.display_paths, sort_by)
            self.refresh_icons()
            self.settings_changed.emit(self.fence_id, self.settings)

    def toggle_fold(self):
        self.settings["collapsed"] = not self.settings["collapsed"]
        if self.settings["collapsed"]:
            self.settings["expanded_h"] = max(MIN_EXPANDED_HEIGHT, self.height())
            self.scroll.hide()
            self.setMinimumHeight(COLLAPSED_HEIGHT)
            self.setMaximumHeight(COLLAPSED_HEIGHT)
            self.resize(self.width(), COLLAPSED_HEIGHT)
        else:
            self.scroll.show()
            self.setMinimumHeight(MIN_EXPANDED_HEIGHT)
            self.setMaximumHeight(16777215)
            expanded_h = max(MIN_EXPANDED_HEIGHT, int(self.settings.get("expanded_h", 220)))
            self.resize(self.width(), expanded_h)
            self.refresh_icons()
        self._update_title_display()
        self.settings_changed.emit(self.fence_id, self.settings)

    def update_appearance(self):
        style = styles.get_dynamic_fence_style(
            color=self.settings.get("color", styles.DEFAULT_FENCE_COLOR),
            opacity=self.settings.get("opacity", styles.DEFAULT_FENCE_OPACITY),
            font_size=self.settings.get("font_size", 13),
            ghost_mode=self.settings.get("ghost_mode", False),
            is_hovered=self.is_hovered,
            is_drag_over=self.is_drag_over,
        )
        self.container.setStyleSheet(style)
        self._update_header_icons_visibility()

    def enterEvent(self, event):
        self.is_hovered = True
        self.update_appearance()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.is_hovered = False
        if not self.resizing and not self.old_pos:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        self.update_appearance()
        super().leaveEvent(event)

    def update_settings(self, new_settings: dict, new_rules: dict | None = None, emit_signal: bool = True):
        self.settings.update(new_settings)
        if new_rules is not None:
            self.auto_rules = rules.normalize_rule(new_rules)
        if "locked" in new_settings:
            self.locked = bool(self.settings["locked"])
        self._update_title_display()
        self.update_appearance()
        self.display_paths = rules.sort_file_paths(
            self.display_paths, self.settings.get("sort_by", "name")
        )
        self.refresh_icons()
        if emit_signal:
            self.settings_changed.emit(self.fence_id, self.settings)

    def refresh_icons(self):
        self.refresh_timer.start(40)

    def _do_refresh_icons(self):
        if self._refreshing or self.settings["collapsed"]:
            return

        self._refreshing = True
        try:
            self._item_widgets.clear()
            while self.grid_layout.count():
                item = self.grid_layout.takeAt(0)
                if item:
                    widget = item.widget()
                    if widget:
                        widget.deleteLater()

            if not self.display_paths:
                empty_label = QLabel("拖曳桌面圖示至此收納")
                empty_label.setObjectName("EmptyHint")
                empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                empty_label.setWordWrap(True)
                self.grid_layout.addWidget(empty_label, 0, 0)
                return

            view_mode = self.settings.get("view_mode", "icon")
            viewport_w = self.scroll.viewport().width()
            content_width = viewport_w if viewport_w > 0 else max(90, self.width() - 40)
            cols = max(1, content_width // 88)

            for idx, abs_path in enumerate(self.display_paths):
                if not os.path.exists(abs_path):
                    continue
                file_item = FileItem(
                    abs_path,
                    self.fence_id,
                    view_mode=view_mode,
                    get_selected_paths_cb=self.get_selected_paths,
                    open_paths_cb=self.open_files,
                )
                norm = os.path.normcase(os.path.abspath(abs_path))
                if norm in self.selected_paths:
                    file_item.set_selected(True)

                file_item.clicked.connect(self._handle_item_clicked)
                file_item.double_clicked.connect(self.open_file)
                file_item.virtual_remove_requested.connect(
                    lambda paths: self.items_virtual_removed.emit(self.fence_id, paths)
                )
                file_item.trash_requested.connect(self._handle_trash_request)
                file_item.renamed.connect(self._handle_item_renamed)

                self._item_widgets.append(file_item)

                if view_mode == "icon":
                    row, col = divmod(idx, cols)
                    self.grid_layout.addWidget(file_item, row, col)
                else:
                    self.grid_layout.addWidget(file_item, idx, 0)
        except Exception as e:
            print(f"刷新圖示錯誤: {e}")
            traceback.print_exc()
        finally:
            self._refreshing = False

    def _handle_item_renamed(self, old_path: str, new_path: str):
        old_norm = os.path.normcase(os.path.abspath(old_path))
        new_abs = os.path.abspath(new_path)
        if old_norm in self.selected_paths:
            self.selected_paths.discard(old_norm)
            self.selected_paths.add(os.path.normcase(new_abs))
        self.item_renamed.emit(self.fence_id, old_path, new_abs)

    def open_file(self, path: str):
        try:
            abs_path = os.path.abspath(path)
            if not os.path.exists(abs_path):
                QMessageBox.warning(self, "找不到檔案", f"檔案已不存在：\n{abs_path}")
                return
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(abs_path)):
                QMessageBox.warning(self, "開啟失敗", f"系統無法開啟檔案：\n{abs_path}")
        except Exception as e:
            QMessageBox.critical(self, "錯誤", f"無法開啟檔案: {e}")

    def open_files(self, paths: list[str]):
        for p in paths:
            self.open_file(p)

    def _handle_trash_request(self, paths: list[str]):
        if not paths:
            return
        if len(paths) == 1:
            name = os.path.basename(paths[0]) or paths[0]
            msg = f"確定要將桌面上的「{name}」移至資源回收筒嗎？"
        else:
            msg = f"確定要將選取的 {len(paths)} 個桌面項目移至資源回收筒嗎？"

        if styles.ask_confirm(self, "移至資源回收筒", msg):
            trashed = []
            for p in paths:
                if desktop_bridge.move_to_recycle_bin(p):
                    clear_icon_cache(p)
                    trashed.append(p)
            if trashed:
                self.items_trashed.emit(self.fence_id, trashed)
            if len(trashed) < len(paths):
                QMessageBox.warning(self, "部分項目失敗", "部分項目無法移至資源回收筒。")

    # ---------------- 拖放與框內換位置 ----------------

    def _compute_drop_index(self, drop_pos_in_window: QPoint) -> int:
        """根據放開座標計算目標插入索引，支援圖示網格與列表模式。"""
        if not self._item_widgets:
            return 0
        pos = self.icon_container.mapFrom(self, drop_pos_in_window)
        view_mode = self.settings.get("view_mode", "icon")

        for idx, widget in enumerate(self._item_widgets):
            g = widget.geometry()
            if view_mode == "list":
                if pos.y() < g.center().y():
                    return idx
            else:
                # 若落在該列上方，或在同一列且位於該圖示中心點左側，即插入於此位置
                if pos.y() < g.top():
                    return idx
                if g.top() <= pos.y() <= g.bottom() + 8 and pos.x() < g.center().x():
                    return idx
        return len(self._item_widgets)

    def _reorder_internal_items(self, dragged_paths: list[str], drop_pos: QPoint) -> None:
        """將框內拖曳的單個或多個項目移動至新位置，並自動切換為手動順序。"""
        drag_norms = {os.path.normcase(os.path.abspath(p)) for p in dragged_paths}
        moving = [p for p in self.display_paths if os.path.normcase(os.path.abspath(p)) in drag_norms]
        if not moving:
            return

        raw_target_idx = self._compute_drop_index(drop_pos)
        # 扣除掉位於目標索引之前被抽走的項目數量，確保插入位置精準對應視覺位置
        removed_before = sum(
            1
            for i, p in enumerate(self.display_paths)
            if i < raw_target_idx and os.path.normcase(os.path.abspath(p)) in drag_norms
        )
        remaining = [
            p for p in self.display_paths if os.path.normcase(os.path.abspath(p)) not in drag_norms
        ]
        insert_idx = max(0, min(len(remaining), raw_target_idx - removed_before))
        new_order = remaining[:insert_idx] + moving + remaining[insert_idx:]

        if new_order == self.display_paths and self.settings.get("sort_by") == "manual":
            return

        self.settings["sort_by"] = "manual"
        self.display_paths = new_order
        self.pinned_paths = list(new_order)
        self.refresh_icons()
        self.items_reordered.emit(self.fence_id, list(new_order))

    def dragEnterEvent(self, event: QDragEnterEvent):
        mime = event.mimeData()
        if mime.hasFormat(INTERNAL_MIME_TYPE) or mime.hasUrls():
            self.is_drag_over = True
            self.update_appearance()
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()

    def dragMoveEvent(self, event: QDragMoveEvent):
        mime = event.mimeData()
        if mime.hasFormat(INTERNAL_MIME_TYPE) or mime.hasUrls():
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()

    def dragLeaveEvent(self, event: QDragLeaveEvent):
        self.is_drag_over = False
        self.update_appearance()
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent):
        self.is_drag_over = False
        self.update_appearance()
        try:
            mime = event.mimeData()
            if mime.hasFormat(INTERNAL_MIME_TYPE):
                raw = bytes(mime.data(INTERNAL_MIME_TYPE)).decode("utf-8")
                payload = json.loads(raw)
                source_fid = payload.get("source_fence_id")
                paths = payload.get("paths") or ([payload["path"]] if payload.get("path") else [])
                if source_fid and paths:
                    if source_fid == self.fence_id:
                        # 同柵欄內拖曳 → 直接換位置！
                        self._reorder_internal_items(paths, event.position().toPoint())
                    else:
                        # 跨柵欄拖曳 → 批次轉移！
                        self.items_transferred.emit(source_fid, self.fence_id, paths)
                event.setDropAction(Qt.DropAction.CopyAction)
                event.accept()
                return

            if mime.hasUrls():
                local_paths: list[str] = []
                for url in mime.urls():
                    path = url.toLocalFile()
                    if os.name == "nt" and path.startswith("/") and len(path) > 2 and path[2] == ":":
                        path = path[1:]
                    if path and os.path.exists(path):
                        local_paths.append(os.path.abspath(path))
                if local_paths:
                    self.external_files_dropped.emit(self.fence_id, local_paths)
                event.setDropAction(Qt.DropAction.CopyAction)
                event.accept()
        except Exception as e:
            print(f"拖放事件錯誤: {e}")
            traceback.print_exc()

    def resizeEvent(self, event):
        self.resize_timer.start(40)
        super().resizeEvent(event)

    def set_title(self, title: str):
        self.setWindowTitle(title)
        self._update_title_display()

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.setStyleSheet(styles.MAIN_STYLE)

        new_box_action = menu.addAction(icons.fa("plus", color="#60a5fa"), "新建柵欄")
        menu.addSeparator()

        curr_mode = self.settings.get("view_mode", "icon")
        view_text = "切換至列表模式" if curr_mode == "icon" else "切換至圖示模式"
        view_icon = "list" if curr_mode == "icon" else "grip"
        view_action = menu.addAction(icons.fa(view_icon, color="#d1d5db"), view_text)

        sort_menu = menu.addMenu(icons.fa("arrow-down-wide-short", color="#d1d5db"), "排序方式")
        sort_menu.setStyleSheet(styles.MAIN_STYLE)
        current_sort = self.settings.get("sort_by", "name")
        for key, label in SORT_LABELS.items():
            icon_name = "check" if key == current_sort else "sort"
            icon_color = "#60a5fa" if key == current_sort else "#6b7280"
            act = sort_menu.addAction(icons.fa(icon_name, color=icon_color), label)
            act.triggered.connect(lambda _checked=False, k=key: self.set_sort_by(k))

        settings_action = menu.addAction(icons.fa("sliders", color="#93c5fd"), "外觀與規則設定")

        lock_text = "解除位置鎖定" if self.locked else "鎖定位置與大小"
        lock_icon = "lock-open" if self.locked else "lock"
        lock_action = menu.addAction(icons.fa(lock_icon, color="#d1d5db"), lock_text)

        menu.addSeparator()

        rename_action = menu.addAction(icons.fa("pen", color="#d1d5db"), "重新命名柵欄")
        delete_action = menu.addAction(icons.fa("trash-can", color="#f87171"), "刪除柵欄")

        action = menu.exec(self.mapToGlobal(event.pos()))

        if action == new_box_action:
            self.create_fence_requested.emit()
        elif action == view_action:
            self.settings["view_mode"] = "list" if curr_mode == "icon" else "icon"
            self.update_settings(self.settings)
        elif action == settings_action:
            self.settings_requested.emit(self.fence_id)
        elif action == lock_action:
            self.lock_toggled.emit(self.fence_id, not self.locked)
        elif action == rename_action:
            self.edit_title()
        elif action == delete_action:
            if styles.ask_confirm(
                self,
                "刪除確認",
                f"確定要刪除柵欄「{self.windowTitle()}」嗎？\n桌面上的檔案不會被移動或刪除。",
            ):
                self.delete_requested.emit(self.fence_id)

    # ---------------- 視窗移動（標題欄）與縮放（邊緣） ----------------

    def _detect_resize_edge(self, pos: QPoint) -> str | None:
        x, y = pos.x(), pos.y()
        w, h = self.width(), self.height()
        near_right = (w - x) < RESIZE_MARGIN
        near_bottom = (h - y) < RESIZE_MARGIN

        if self.settings.get("collapsed"):
            return "right" if near_right else None
        if near_right and near_bottom:
            return "corner"
        if near_right:
            return "right"
        if near_bottom:
            return "bottom"
        return None

    def mousePressEvent(self, event):
        if self.locked:
            return
        if event.button() == Qt.MouseButton.LeftButton:
            edge = self._detect_resize_edge(event.pos())
            if edge:
                self.resizing = edge
                self.old_pos = None
                self._resize_changed = False
            else:
                self.old_pos = event.globalPosition().toPoint()
                self.resizing = None
                self._drag_changed = False

    def mouseMoveEvent(self, event):
        if self.locked:
            self.setCursor(Qt.CursorShape.ArrowCursor)
            return

        if not event.buttons():
            edge = self._detect_resize_edge(event.pos())
            if edge == "corner":
                self.setCursor(Qt.CursorShape.SizeFDiagCursor)
            elif edge == "right":
                self.setCursor(Qt.CursorShape.SizeHorCursor)
            elif edge == "bottom":
                self.setCursor(Qt.CursorShape.SizeVerCursor)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)
            return

        if self.resizing:
            new_w = self.width() if self.resizing == "bottom" else max(MIN_EXPANDED_WIDTH, event.pos().x())
            if self.settings.get("collapsed"):
                new_h = COLLAPSED_HEIGHT
            else:
                new_h = (
                    self.height()
                    if self.resizing == "right"
                    else max(MIN_EXPANDED_HEIGHT, event.pos().y())
                )

            if new_w != self.width() or new_h != self.height():
                self.resize(new_w, new_h)
                if not self.settings.get("collapsed"):
                    self.settings["expanded_h"] = self.height()
                self._resize_changed = True
        elif self.old_pos is not None:
            current_global = event.globalPosition().toPoint()
            delta = current_global - self.old_pos
            if delta.x() != 0 or delta.y() != 0:
                self.move(self.x() + delta.x(), self.y() + delta.y())
                self.old_pos = current_global
                self._drag_changed = True

    def mouseReleaseEvent(self, event):
        if self._resize_changed:
            snapped_w = max(MIN_EXPANDED_WIDTH, round(self.width() / SNAP_GRID) * SNAP_GRID)
            snapped_h = (
                COLLAPSED_HEIGHT
                if self.settings.get("collapsed")
                else max(MIN_EXPANDED_HEIGHT, round(self.height() / SNAP_GRID) * SNAP_GRID)
            )
            self.resize(snapped_w, snapped_h)
            if not self.settings.get("collapsed"):
                self.settings["expanded_h"] = snapped_h
            self.resized.emit(self.fence_id, self.width(), self.height())
            self._resize_changed = False
        if self._drag_changed:
            snapped_x = round(self.x() / SNAP_GRID) * SNAP_GRID
            snapped_y = round(self.y() / SNAP_GRID) * SNAP_GRID
            self.move(snapped_x, snapped_y)
            self.moved.emit(self.fence_id, self.x(), self.y())
            self._drag_changed = False
        self.old_pos = None
        self.resizing = None
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def set_locked(self, locked: bool):
        self.locked = bool(locked)
        self.settings["locked"] = self.locked
        self._update_title_display()
        self.update_appearance()
