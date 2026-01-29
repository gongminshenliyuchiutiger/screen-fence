import sys
import uuid
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QPushButton, QListWidget, QListWidgetItem, 
                             QLineEdit, QLabel, QMessageBox, QCheckBox, QSystemTrayIcon,
                             QMenu, QDialog, QSlider, QColorDialog)
from PyQt6.QtGui import QIcon, QColor
from PyQt6.QtCore import Qt
import storage
import styles
from fence import FenceWindow

class FenceSettingsDialog(QDialog):
    def __init__(self, fence_name, current_settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"設定 - {fence_name}")
        self.setFixedWidth(300)
        self.settings = current_settings.copy()
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        
        # Color
        layout.addWidget(QLabel("背景顏色:"))
        self.color_btn = QPushButton()
        self.color_btn.setFixedHeight(30)
        self.update_color_button()
        self.color_btn.clicked.connect(self.choose_color)
        layout.addWidget(self.color_btn)
        
        # Opacity
        opacity_label = QLabel(f"透明度: {int(self.settings.get('opacity', 0.3) * 100)}%")
        layout.addWidget(opacity_label)
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(0, 100)
        self.opacity_slider.setValue(int(self.settings.get('opacity', 0.3) * 100))
        self.opacity_slider.valueChanged.connect(lambda value: self.update_opacity(value, opacity_label))
        layout.addWidget(self.opacity_slider)
        
        # Font Size
        font_label = QLabel(f"字體大小: {self.settings.get('font_size', 14)}px")
        layout.addWidget(font_label)
        self.font_slider = QSlider(Qt.Orientation.Horizontal)
        self.font_slider.setRange(8, 24)
        self.font_slider.setValue(self.settings.get('font_size', 14))
        self.font_slider.valueChanged.connect(lambda value: self.update_font(value, font_label))
        layout.addWidget(self.font_slider)
        
        # View Mode
        layout.addWidget(QLabel("顯示模式:"))
        self.view_mode_cb = QCheckBox("列表模式 (List View)")
        self.view_mode_cb.setChecked(self.settings.get('view_mode', 'icon') == 'list')
        self.view_mode_cb.stateChanged.connect(self.update_view_mode)
        layout.addWidget(self.view_mode_cb)
        
        # Ghost Mode
        self.ghost_cb = QCheckBox("隱藏模式 (Ghost Mode)")
        self.ghost_cb.setToolTip("滑鼠離開時隱藏邊框與標題")
        self.ghost_cb.setChecked(self.settings.get('ghost_mode', False))
        self.ghost_cb.stateChanged.connect(self.update_ghost)
        layout.addWidget(self.ghost_cb)
        
        # Buttons
        btns = QHBoxLayout()
        save_btn = QPushButton("套用")
        save_btn.clicked.connect(self.accept)
        btns.addWidget(save_btn)
        layout.addLayout(btns)

    def update_color_button(self):
        self.color_btn.setStyleSheet(f"background-color: {self.settings.get('color', '#89b4fa')}; border: 1px solid white;")

    def choose_color(self):
        color = QColorDialog.getColor(QColor(self.settings.get('color', '#89b4fa')), self)
        if color.isValid():
            self.settings['color'] = color.name()
            self.update_color_button()

    def update_opacity(self, value, label):
        self.settings['opacity'] = value / 100.0
        label.setText(f"透明度: {value}%")

    def update_font(self, value, label):
        self.settings['font_size'] = value
        label.setText(f"字體大小: {value}px")

    def update_ghost(self, state):
        self.settings['ghost_mode'] = (state == 2)

    def update_view_mode(self, state):
        self.settings['view_mode'] = 'list' if state == 2 else 'icon'

class ControlManager(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("分割柵欄 - 管理員")
        self.setMinimumSize(450, 550)
        self.setStyleSheet(styles.MAIN_STYLE)
        
        self.fences = {} # fence_id -> FenceWindow
        self.tray_icon = None
        self.init_tray()
        self.init_ui()
        self.load_data()

    def init_tray(self):
        self.tray_icon = QSystemTrayIcon(self)
        # We need an icon, for now use a simple character if file not found
        self.tray_icon.setIcon(QIcon.fromTheme("window-new"))
        
        tray_menu = QMenu()
        open_action = tray_menu.addAction("開啟管理員")
        open_action.triggered.connect(self.showNormal)
        
        tray_menu.addSeparator()
        
        show_all = tray_menu.addAction("顯示所有柵欄")
        show_all.triggered.connect(self.show_all_fences)
        
        hide_all = tray_menu.addAction("隱藏所有柵欄")
        hide_all.triggered.connect(self.hide_all_fences)
        
        tray_menu.addSeparator()
        
        quit_action = tray_menu.addAction("結束程式")
        quit_action.triggered.connect(QApplication.instance().quit)
        
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self.tray_activated)
        self.tray_icon.show()

    def tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            if self.isVisible():
                self.hide()
            else:
                self.showNormal()

    def closeEvent(self, event):
        if self.tray_icon.isVisible():
            self.hide()
            event.ignore()
        else:
            event.accept()

    def show_all_fences(self):
        for f in self.fences.values(): f.show()
    
    def hide_all_fences(self):
        for f in self.fences.values(): f.hide()

    def init_ui(self):
        central_widget = QWidget()
        central_widget.setObjectName("CentralWidget")
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)
        
        header = QLabel("桌面柵欄列表")
        header.setStyleSheet("font-size: 20px; font-weight: bold; margin-bottom: 10px;")
        layout.addWidget(header)
        
        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self.edit_selected_settings)
        layout.addWidget(self.list_widget)
        
        input_layout = QHBoxLayout()
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("輸入柵欄名稱...")
        input_layout.addWidget(self.name_input)
        
        add_btn = QPushButton("新增柵欄")
        add_btn.setObjectName("AddButton")
        add_btn.clicked.connect(self.add_fence)
        input_layout.addWidget(add_btn)
        layout.addLayout(input_layout)
        
        control_layout = QHBoxLayout()
        
        self.lock_btn = QPushButton("鎖定位置")
        self.lock_btn.setCheckable(True)
        self.lock_btn.clicked.connect(self.toggle_lock)
        control_layout.addWidget(self.lock_btn)
        
        edit_btn = QPushButton("外觀設定")
        edit_btn.clicked.connect(self.edit_selected_settings)
        control_layout.addWidget(edit_btn)

        del_btn = QPushButton("刪除項目")
        del_btn.setObjectName("DeleteButton")
        del_btn.clicked.connect(self.delete_selected)
        control_layout.addWidget(del_btn)
        
        layout.addLayout(control_layout)

        # Settings
        settings_layout = QHBoxLayout()
        self.autostart_cb = QCheckBox("開機自動啟動")
        self.autostart_cb.setChecked(storage.is_autostart_enabled())
        self.autostart_cb.stateChanged.connect(self.toggle_autostart)
        settings_layout.addWidget(self.autostart_cb)
        layout.addLayout(settings_layout)
        
        # Copyright Notice
        copyright_label = QLabel("Copyright © Liyuchiutiger Gongminshen")
        copyright_label.setObjectName("CopyrightLabel")
        copyright_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(copyright_label)

    def edit_selected_settings(self):
        item = self.list_widget.currentItem()
        if not item: return
        
        fence_id = item.data(Qt.ItemDataRole.UserRole)
        fence = self.fences.get(fence_id)
        if not fence: return
        
        dialog = FenceSettingsDialog(fence.windowTitle(), fence.settings, self)
        if dialog.exec():
            fence.update_settings(dialog.settings)
            self.save_data()

    def toggle_autostart(self, state):
        enabled = (state == 2) # 2 is Checked
        if not storage.set_autostart(enabled):
            QMessageBox.warning(self, "錯誤", "無法修改登錄檔，請嘗試以管理員權限執行。")
            self.autostart_cb.setChecked(not enabled)

    def load_data(self):
        data = storage.load_fences()
        for item in data:
            self.create_fence(item)

    def add_to_list(self, fence_id, title):
        item = QListWidgetItem(title)
        item.setData(Qt.ItemDataRole.UserRole, fence_id)
        self.list_widget.addItem(item)

    def create_fence(self, data):
        fid = data["id"]
        fence = FenceWindow(
            fid, data["title"], 
            data["x"], data["y"], 
            data["w"], data["h"], 
            data.get("file_paths", []), # Use 'file_paths' from old data, 'files' from new
            data.get("settings")
        )
        fence.moved.connect(self.save_data)
        fence.resized.connect(self.save_data)
        fence.files_changed.connect(self.update_files)
        fence.settings_changed.connect(self.save_data)
        fence.title_renamed.connect(self.update_title_in_list)
        fence.delete_requested.connect(self.handle_fence_delete)
        fence.lock_toggled.connect(self.handle_lock_toggled)
        fence.show()
        self.fences[fid] = fence
        
        list_item = QListWidgetItem(data["title"])
        list_item.setData(Qt.ItemDataRole.UserRole, fid)
        self.list_widget.addItem(list_item)

    def handle_fence_delete(self, fid):
        if fid in self.fences:
            fence = self.fences[fid]
            # Physically move files back to desktop before deleting the fence
            fence.restore_all_files()
            
            # Find and remove from list
            for i in range(self.list_widget.count()):
                item = self.list_widget.item(i)
                if item.data(Qt.ItemDataRole.UserRole) == fid:
                    self.list_widget.takeItem(i)
                    break
            fence.close()
            del self.fences[fid]
            self.save_data()

    def handle_lock_toggled(self, fid, locked):
        if fid in self.fences:
            self.fences[fid].set_locked(locked)
            # Update lock button if this is the currently selected fence or just update all
            # For simplicity, we just sync the UI state if needed, but here it's per fence
            pass 

    def add_fence(self):
        title = self.name_input.text().strip()
        if not title:
            title = "新柵欄"
        
        item = {
            "id": str(uuid.uuid4()),
            "title": title,
            "x": 100, "y": 100, "w": 300, "h": 200,
            "file_paths": [], # Use 'file_paths' for consistency with FenceWindow
            "settings": {
                "color": "#89b4fa",
                "opacity": 0.3,
                "font_size": 14,
                "ghost_mode": False
            }
        }
        self.create_fence(item)
        self.save_data()
        self.name_input.clear()

    def update_title_in_list(self, fid, new_title):
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            if item.data(Qt.ItemDataRole.UserRole) == fid:
                item.setText(new_title)
                break
        self.save_data()

    def update_files(self, fid, files):
        self.save_data()

    def delete_selected(self):
        item = self.list_widget.currentItem()
        if not item: return
        
        fence_id = item.data(Qt.ItemDataRole.UserRole)
        if fence_id in self.fences:
            self.fences[fence_id].close()
            del self.fences[fence_id]
            
        self.list_widget.takeItem(self.list_widget.row(item))
        self.save_data()

    def toggle_lock(self):
        locked = self.lock_btn.isChecked()
        self.lock_btn.setText("解除鎖定" if locked else "鎖定位置")
            
        for fence in self.fences.values():
            fence.set_locked(locked)

    def on_fence_changed(self): # This method is no longer directly connected, but kept for potential future use or if other signals still connect to it.
        self.save_data()

    def save_data(self):
        data = []
        for fence in self.fences.values():
            data.append({
                'id': fence.fence_id,
                'title': fence.windowTitle(),
                'x': fence.x(),
                'y': fence.y(),
                'w': fence.width(),
                'h': fence.height(),
                'file_paths': fence.file_paths,
                'settings': fence.settings
            })
        storage.save_fences(data)

def global_exception_handler(exctype, value, tb):
    error_msg = "".join(traceback.format_exception(exctype, value, tb))
    print(error_msg)
    # Using parent=None as we might not have a window yet
    QMessageBox.critical(None, "致命錯誤", f"程式發生未預期的錯誤:\n{value}\n\n詳細資訊已記錄在主控台。")

if __name__ == "__main__":
    import traceback
    sys.excepthook = global_exception_handler
    
    try:
        app = QApplication(sys.argv)
        app.setQuitOnLastWindowClosed(False) # Important for tray support
        manager = ControlManager()
        manager.show()
        sys.exit(app.exec())
    except Exception as e:
        traceback.print_exc()
