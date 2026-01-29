import os
import traceback
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QLabel, QFrame, QGraphicsDropShadowEffect, 
                             QScrollArea, QGridLayout, QHBoxLayout, QMessageBox, QApplication, 
                             QFileIconProvider, QPushButton)
from PyQt6.QtCore import Qt, QPoint, pyqtSignal, QSize, QUrl, QTimer, QFileInfo, QMimeData
from PyQt6.QtGui import QColor, QCursor, QDragEnterEvent, QDropEvent, QDesktopServices, QDrag
import styles
import storage

# Shared icon provider and cache to avoid repeated initialization/loading
_ICON_PROVIDER = None
_ICON_CACHE = {}

def get_icon_provider():
    global _ICON_PROVIDER
    if _ICON_PROVIDER is None:
        _ICON_PROVIDER = QFileIconProvider()
    return _ICON_PROVIDER

def get_file_icon(file_path):
    abs_path = os.path.abspath(file_path)
    if abs_path in _ICON_CACHE:
        return _ICON_CACHE[abs_path]
    
    try:
        # Use QFileInfo for better accuracy, especially on shortcuts
        info = QFileInfo(abs_path)
        icon = get_icon_provider().icon(info)
        _ICON_CACHE[abs_path] = icon
        return icon
    except Exception as e:
        print(f"Error getting icon for {abs_path}: {e}")
        return None

class FileItem(QWidget):
    double_clicked = pyqtSignal(str)
    remove_requested = pyqtSignal(str)

    def __init__(self, file_path, view_mode="icon"):
        super().__init__()
        self.file_path = file_path
        self.view_mode = view_mode
        self.drag_start_pos = None
        self.setObjectName("FileItem")
        self.setStyleSheet(styles.ICON_STYLE)
        
        if view_mode == "icon":
            self.setFixedSize(80, 100) # Slightly taller for better text view
            layout = QVBoxLayout(self)
        else:
            self.setFixedHeight(40)
            layout = QHBoxLayout(self)
            
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(5)
        
        try:
            icon = get_file_icon(file_path)
            
            self.icon_label = QLabel()
            icon_size = 48 if view_mode == "icon" else 24
            if icon and not icon.isNull():
                self.icon_label.setPixmap(icon.pixmap(icon_size, icon_size))
            else:
                self.icon_label.setText("📄") # Fallback emoji
            
            self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(self.icon_label)
            
            name = os.path.basename(file_path)
            if not name: # For root drives like C:\
                name = file_path
            
            display_name = name
            if view_mode == "icon":
                if len(display_name) > 15:
                    display_name = display_name[:12] + "..."
                
            self.name_label = QLabel(display_name)
            self.name_label.setObjectName("FileName")
            if view_mode == "icon":
                self.name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                self.name_label.setWordWrap(True)
            else:
                self.name_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                
            layout.addWidget(self.name_label)
            
            self.setToolTip(file_path)
        except Exception as e:
            print(f"Error creating FileItem for {file_path}: {e}")

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.double_clicked.emit(self.file_path)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_start_pos = event.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if not (event.buttons() & Qt.MouseButton.LeftButton) or not self.drag_start_pos:
            return
        if (event.pos() - self.drag_start_pos).manhattanLength() < QApplication.startDragDistance():
            return

        drag = QDrag(self)
        mime_data = QMimeData()
        mime_data.setUrls([QUrl.fromLocalFile(os.path.abspath(self.file_path))])
        drag.setMimeData(mime_data)
        
        icon = get_file_icon(self.file_path)
        if icon:
            drag.setPixmap(icon.pixmap(48, 48))
            drag.setHotSpot(QPoint(24, 24))

        # Use MoveAction to tell Windows it's being moved out
        action = drag.exec(Qt.DropAction.MoveAction | Qt.DropAction.CopyAction)
        
        # If successfully moved or dropped, we remove it from internal list
        if action != Qt.DropAction.IgnoreAction:
            # Check if file still exists in the original spot
            if not os.path.exists(self.file_path):
                self.remove_requested.emit(self.file_path)

    def contextMenuEvent(self, event):
        try:
            from PyQt6.QtWidgets import QMenu
            menu = QMenu(self)
            remove_action = menu.addAction("恢復至桌面")
            action = menu.exec(self.mapToGlobal(event.pos()))
            if action == remove_action:
                self.remove_requested.emit(self.file_path)
        except Exception as e:
            print(f"Context menu error: {e}")

class FenceWindow(QWidget):
    moved = pyqtSignal(str, int, int)
    resized = pyqtSignal(str, int, int)
    files_changed = pyqtSignal(str, list)
    settings_changed = pyqtSignal(str, dict)
    title_renamed = pyqtSignal(str, str)
    delete_requested = pyqtSignal(str)
    lock_toggled = pyqtSignal(str, bool)

    def __init__(self, fence_id, title, x, y, w, h, file_paths=None, settings=None):
        super().__init__()
        self.fence_id = fence_id
        self.file_paths = file_paths or []
        self._refreshing = False
        
        # Default settings
        self.settings = {
            "color": "#89b4fa",
            "opacity": 0.3,
            "font_size": 14,
            "ghost_mode": False,
            "view_mode": "icon",
            "collapsed": False,
            "expanded_h": h
        }
        if settings:
            self.settings.update(settings)
            
        self.setWindowTitle(title)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnBottomHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        
        if self.settings["collapsed"]:
            self.setGeometry(x, y, w, 75)
            self.setMinimumHeight(75)
            self.setMaximumHeight(75)
        else:
            self.setGeometry(x, y, w, h)
            self.setMinimumHeight(100) # Minimum height for expanded state
            self.setMaximumHeight(2000) # Arbitrary large value or just reset
        
        # Debounce timers
        self.refresh_timer = QTimer()
        self.refresh_timer.setSingleShot(True)
        self.refresh_timer.timeout.connect(self._do_refresh_icons)
        
        self.resize_timer = QTimer()
        self.resize_timer.setSingleShot(True)
        self.resize_timer.timeout.connect(self.refresh_icons)
        
        self.init_ui(title)
        self.old_pos = None
        self.resizing = None # None, "right", "bottom", "corner"
        self.locked = False
        self.is_hovered = False
        
        # Apply initial settings
        self.update_appearance()
        
        # Delay initial refresh
        QTimer.singleShot(100, self.refresh_icons)

    def init_ui(self, title):
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(10, 10, 10, 10)
        
        self.container = QFrame()
        self.container.setObjectName("FenceContainer")
        
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(20)
        shadow.setXOffset(0)
        shadow.setYOffset(5)
        shadow.setColor(QColor(0, 0, 0, 150))
        self.container.setGraphicsEffect(shadow)
        
        self.container_layout = QVBoxLayout(self.container)
        self.container_layout.setSpacing(5)
        
        # Title Bar
        title_bar = QHBoxLayout()
        
        self.fold_btn = QPushButton("▼")
        self.fold_btn.setFixedSize(20, 20)
        self.fold_btn.setStyleSheet("background: transparent; color: white; border: none; font-weight: bold;")
        self.fold_btn.clicked.connect(self.toggle_fold)
        title_bar.addWidget(self.fold_btn)
        
        self.title_label = QLabel(title)
        self.title_label.setObjectName("FenceTitle")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        self.title_label.installEventFilter(self) # For double click renaming
        title_bar.addWidget(self.title_label, 1)
        
        self.container_layout.addLayout(title_bar)
        
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        
        self.icon_container = QWidget()
        self.icon_container.setObjectName("IconContainer")
        self.grid_layout = QGridLayout(self.icon_container)
        self.grid_layout.setSpacing(10)
        self.grid_layout.setContentsMargins(5, 5, 5, 5)
        self.grid_layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        
        self.scroll.setWidget(self.icon_container)
        self.container_layout.addWidget(self.scroll)
        
        self.layout.addWidget(self.container)
        
        if self.settings["collapsed"]:
            self.scroll.hide()
            self.fold_btn.setText("▶")

    def eventFilter(self, obj, event):
        if obj == self.title_label and event.type() == event.Type.MouseButtonDblClick:
            self.edit_title()
            return True
        return super().eventFilter(obj, event)

    def edit_title(self):
        from PyQt6.QtWidgets import QInputDialog
        new_title, ok = QInputDialog.getText(self, "重新命名柵欄", "請輸入新名稱:", text=self.windowTitle())
        if ok and new_title:
            self.setWindowTitle(new_title)
            self.title_label.setText(new_title)
            self.title_renamed.emit(self.fence_id, new_title)

    def toggle_fold(self):
        self.settings["collapsed"] = not self.settings["collapsed"]
        if self.settings["collapsed"]:
            self.settings["expanded_h"] = self.height()
            self.scroll.hide()
            self.fold_btn.setText("▶")
            self.setMinimumHeight(75)
            self.setMaximumHeight(75)
            self.resize(self.width(), 75)
        else:
            self.scroll.show()
            self.fold_btn.setText("▼")
            self.setMinimumHeight(100)
            self.setMaximumHeight(16777215) # QWidget maximum height
            self.resize(self.width(), self.settings["expanded_h"])
            self.refresh_icons()
        self.settings_changed.emit(self.fence_id, self.settings)

    def update_appearance(self):
        style = styles.get_dynamic_fence_style(
            color=self.settings.get("color"),
            opacity=self.settings.get("opacity"),
            font_size=self.settings.get("font_size"),
            ghost_mode=self.settings.get("ghost_mode"),
            is_hovered=self.is_hovered or self.locked # Don't ghost if locked as a hint
        )
        self.container.setStyleSheet(style)

    def enterEvent(self, event):
        self.is_hovered = True
        if self.settings.get("ghost_mode"):
            self.update_appearance()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.is_hovered = False
        if self.settings.get("ghost_mode"):
            self.update_appearance()
        super().leaveEvent(event)

    def update_settings(self, new_settings):
        self.settings.update(new_settings)
        self.update_appearance()
        self.refresh_icons()
        self.settings_changed.emit(self.fence_id, self.settings)

    def refresh_icons(self):
        """Request an icon refresh (debounced)"""
        self.refresh_timer.start(50)

    def _do_refresh_icons(self):
        if self._refreshing or self.settings["collapsed"]:
            return
            
        self._refreshing = True
        try:
            # Clear layout safely
            while self.grid_layout.count():
                item = self.grid_layout.takeAt(0)
                if item:
                    widget = item.widget()
                    if widget:
                        widget.deleteLater()
            
            view_mode = self.settings.get("view_mode", "icon")
            
            valid_paths = []
            for path in self.file_paths:
                if os.path.exists(path):
                    valid_paths.append(path)
                    
                    file_item = FileItem(path, view_mode=view_mode)
                    file_item.double_clicked.connect(self.open_file)
                    file_item.remove_requested.connect(self.remove_file)
                    
                    if view_mode == "icon":
                        # Grid layout
                        fence_content_width = self.width() - 40
                        cols = max(1, fence_content_width // 90)
                        row = (len(valid_paths) - 1) // cols
                        col = (len(valid_paths) - 1) % cols
                        self.grid_layout.addWidget(file_item, row, col)
                    else:
                        # List layout (vertical)
                        self.grid_layout.addWidget(file_item, len(valid_paths) - 1, 0)
            
            if len(valid_paths) != len(self.file_paths):
                self.file_paths = valid_paths
                self.files_changed.emit(self.fence_id, self.file_paths)
                
        except Exception as e:
            print(f"Refresh icons error: {e}")
            traceback.print_exc()
        finally:
            self._refreshing = False

    def open_file(self, path):
        try:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.abspath(path)))
        except Exception as e:
            QMessageBox.critical(self, "錯誤", f"無法開啟檔案: {e}")

    def remove_file(self, path):
        if path in self.file_paths:
            self.file_paths.remove(path)
            # If the file is in our managed folder, move it back to desktop
            if storage.ASSETS_DIR in path and os.path.exists(path):
                storage.restore_from_fence(path)
            self.refresh_icons()
            self.files_changed.emit(self.fence_id, self.file_paths)

    def restore_all_files(self):
        """Moves all files from the fence back to the desktop."""
        for path in list(self.file_paths):
            if storage.ASSETS_DIR in path and os.path.exists(path):
                storage.restore_from_fence(path)
        self.file_paths = []
        self.refresh_icons()
        self.files_changed.emit(self.fence_id, self.file_paths)

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        try:
            urls = event.mimeData().urls()
            new_paths = []
            for url in urls:
                path = url.toLocalFile()
                if os.name == 'nt' and path.startswith('/') and (len(path) > 2 and path[2] == ':'):
                    path = path[1:]
                
                if path and os.path.exists(path):
                    # Physically move the file into the fence's managed directory
                    managed_path = storage.move_to_fence(path, self.fence_id)
                    if managed_path not in self.file_paths:
                        new_paths.append(managed_path)
            
            if new_paths:
                self.file_paths.extend(new_paths)
                self.refresh_icons()
                self.files_changed.emit(self.fence_id, self.file_paths)
            event.acceptProposedAction()
        except Exception as e:
            print(f"Drop event error: {e}")
            traceback.print_exc()

    def resizeEvent(self, event):
        self.resize_timer.start(50)
        super().resizeEvent(event)

    def set_title(self, title):
        self.title_label.setText(title)

    def contextMenuEvent(self, event):
        from PyQt6.QtWidgets import QMenu
        menu = QMenu(self)
        
        # View Mode Toggle
        curr_mode = self.settings.get("view_mode", "icon")
        view_text = "切換至列表模式" if curr_mode == "icon" else "切換至圖示模式"
        view_action = menu.addAction(view_text)
        
        # Lock Toggle
        lock_text = "解除鎖定" if self.locked else "鎖定位置"
        lock_action = menu.addAction(lock_text)
        
        menu.addSeparator()
        
        # Rename Action
        rename_action = menu.addAction("重新命名")
        
        # Delete Action
        delete_action = menu.addAction("刪除柵欄")
        
        action = menu.exec(self.mapToGlobal(event.pos()))
        
        if action == view_action:
            self.settings["view_mode"] = "list" if curr_mode == "icon" else "icon"
            self.update_settings(self.settings)
        elif action == lock_action:
            self.lock_toggled.emit(self.fence_id, not self.locked)
        elif action == rename_action:
            self.edit_title()
        elif action == delete_action:
            if QMessageBox.question(self, "刪除確認", f"確定要刪除「{self.windowTitle()}」嗎？\n柵欄內的檔案將會恢復至桌面。") == QMessageBox.StandardButton.Yes:
                self.delete_requested.emit(self.fence_id)

    def mousePressEvent(self, event):
        if self.locked: return
        if event.button() == Qt.MouseButton.LeftButton:
            x, y = event.pos().x(), event.pos().y()
            w, h = self.width(), self.height()
            
            # Support corner and edge resizing
            if w - x < 20 and h - y < 20:
                self.resizing = "corner"
            elif w - x < 20:
                self.resizing = "right"
            elif h - y < 20:
                self.resizing = "bottom"
            else:
                self.old_pos = event.globalPosition().toPoint()
                self.resizing = None

    def mouseMoveEvent(self, event):
        if self.locked: return
        
        # Cursor shape update
        if not event.buttons():
            x, y = event.pos().x(), event.pos().y()
            w, h = self.width(), self.height()
            if w - x < 20 and h - y < 20:
                self.setCursor(Qt.CursorShape.SizeFDiagCursor)
            elif w - x < 20:
                self.setCursor(Qt.CursorShape.SizeHorCursor)
            elif h - y < 20:
                self.setCursor(Qt.CursorShape.SizeVerCursor)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)
            return

        if self.resizing:
            new_w = self.width() if self.resizing == "bottom" else event.pos().x()
            new_h = self.height() if self.resizing == "right" else event.pos().y()
            
            if new_w < 150: new_w = 150
            if new_h < 100: new_h = 100
            
            self.resize(new_w, new_h)
            self.resized.emit(self.fence_id, self.width(), self.height())
        elif self.old_pos:
            delta = event.globalPosition().toPoint() - self.old_pos
            self.move(self.x() + delta.x(), self.y() + delta.y())
            self.old_pos = event.globalPosition().toPoint()
            self.moved.emit(self.fence_id, self.x(), self.y())

    def mouseReleaseEvent(self, event):
        self.old_pos = None
        self.resizing = None
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def set_locked(self, locked):
        self.locked = locked
        self.update_appearance()
