"""分割柵欄（Screen Fence）管理員主程式：現代 Fluent 深色側邊欄控制中心與桌面唯一性管理。"""

import atexit
import os
import sys
import traceback
import uuid
from PyQt6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QListWidget,
    QListWidgetItem,
    QLineEdit,
    QLabel,
    QMessageBox,
    QSystemTrayIcon,
    QMenu,
    QDialog,
    QSlider,
    QColorDialog,
    QComboBox,
    QTabWidget,
    QFrame,
    QStackedWidget,
    QButtonGroup,
    QInputDialog,
)
from PyQt6.QtGui import QIcon, QColor, QPainter, QPen, QBrush, QLinearGradient, QFont
from PyQt6.QtCore import Qt, QSize, QRectF, QFileSystemWatcher, QTimer, pyqtSignal
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

import desktop_bridge
import icons
import mascot
import rules
import storage
import styles
from styles import FluentCheckBox
from fence import FenceWindow, SORT_LABELS

SINGLE_INSTANCE_KEY = "ScreenFence_SingleInstance_Server"


class _FencePreviewWidget(QWidget):
    """設定對話框內嵌的即時外觀預覽卡片（模擬桌布＋迷你毛玻璃柵欄）。"""

    def __init__(self, fence_name: str, settings: dict, parent=None):
        super().__init__(parent)
        self.fence_name = fence_name
        self.settings = settings.copy()
        self.setFixedHeight(128)

    def update_preview(self, new_settings: dict) -> None:
        self.settings = new_settings.copy()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 繪製模擬深色漸層桌布背景（讓透明度效果一目了然）
        bg_rect = QRectF(1, 1, self.width() - 2, self.height() - 2)
        grad = QLinearGradient(0, 0, self.width(), self.height())
        grad.setColorAt(0.0, QColor("#1e3a5f"))
        grad.setColorAt(0.5, QColor("#312e81"))
        grad.setColorAt(1.0, QColor("#0f766e"))
        painter.setBrush(QBrush(grad))
        painter.setPen(QPen(QColor("#2b3347"), 1))
        painter.drawRoundedRect(bg_rect, 10, 10)

        # 裝飾性光點，方便看出半透明毛玻璃透光感
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(255, 255, 255, 36)))
        painter.drawEllipse(QRectF(26, 18, 56, 56))
        painter.setBrush(QBrush(QColor(96, 165, 250, 48)))
        painter.drawEllipse(QRectF(self.width() - 96, 54, 68, 68))

        # 取得目前設定值
        r, g, b = styles._parse_rgb(self.settings.get("color", styles.DEFAULT_FENCE_COLOR))
        opacity = max(0.0, min(0.95, float(self.settings.get("opacity", styles.DEFAULT_FENCE_OPACITY))))
        font_size = max(10, min(20, int(self.settings.get("font_size", 13))))
        is_list = self.settings.get("view_mode", "icon") == "list"
        ghost = bool(self.settings.get("ghost_mode", False))

        # 繪製迷你柵欄本體
        box_rect = QRectF(18, 12, self.width() - 36, self.height() - 24)
        body_alpha = int((opacity * 0.35 if ghost else opacity) * 255)
        border_alpha = 40 if ghost else 90
        painter.setBrush(QBrush(QColor(r, g, b, body_alpha)))
        painter.setPen(QPen(QColor(255, 255, 255, border_alpha), 1.2))
        painter.drawRoundedRect(box_rect, 10, 10)

        # 繪製標題列
        title_h = 26.0
        title_alpha = 20 if ghost else int(min(0.92, opacity + 0.14) * 255)
        painter.setBrush(QBrush(QColor(10, 12, 18, title_alpha)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(QRectF(box_rect.left() + 1, box_rect.top() + 1, box_rect.width() - 2, title_h), 9, 9)

        # 標題文字
        title_text_alpha = 110 if ghost else 245
        painter.setPen(QColor(243, 244, 246, title_text_alpha))
        title_font = QFont("Microsoft JhengHei UI")
        title_font.setPixelSize(min(16, font_size))
        title_font.setBold(True)
        painter.setFont(title_font)
        label_text = f"{self.fence_name}（淡出預覽）" if ghost else self.fence_name
        painter.drawText(
            QRectF(box_rect.left() + 10, box_rect.top() + 1, box_rect.width() - 20, title_h),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            label_text,
        )

        # 繪製內容示意項目（圖示模式 vs 列表模式）
        content_top = box_rect.top() + title_h + 10
        if is_list:
            for row in range(2):
                y = content_top + row * 24
                painter.setBrush(QBrush(QColor(147, 197, 253, 200)))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRoundedRect(QRectF(box_rect.left() + 14, y, 16, 16), 4, 4)
                painter.setBrush(QBrush(QColor(243, 244, 246, 170)))
                painter.drawRoundedRect(QRectF(box_rect.left() + 38, y + 4, 110 - row * 22, 8), 3, 3)
        else:
            for col in range(4):
                x = box_rect.left() + 16 + col * 62
                if x + 40 > box_rect.right() - 10:
                    break
                painter.setBrush(QBrush(QColor(147, 197, 253, 200)))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRoundedRect(QRectF(x + 6, content_top, 28, 28), 6, 6)
                painter.setBrush(QBrush(QColor(243, 244, 246, 175)))
                painter.drawRoundedRect(QRectF(x + 2, content_top + 34, 36, 7), 3, 3)

        painter.end()


class FenceSettingsDialog(QDialog):
    """分頁式設定對話框：支援精選毛玻璃配色、即時預覽（卡片＋真實柵欄）與選用自動規則。"""

    preview_changed = pyqtSignal(dict)

    def __init__(
        self,
        fence_name: str,
        current_settings: dict,
        current_rules: dict,
        excluded_count: int = 0,
        parent=None,
    ):
        super().__init__(parent)
        self.fence_name = fence_name
        self.new_fence_name = fence_name
        self.setWindowTitle(f"柵欄設定 - {fence_name}")
        self.setWindowIcon(icons.fa("sliders", color="#60a5fa"))
        self.setFixedWidth(440)
        self.setStyleSheet(styles.MAIN_STYLE)
        self.settings = current_settings.copy()
        self.auto_rules = rules.normalize_rule(current_rules)
        self.reset_excluded = False
        self._excluded_count = excluded_count
        self.init_ui()
        styles.apply_dark_titlebar(self)

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(12)

        tabs = QTabWidget()

        # --- 分頁 1：外觀與顯示 ---
        appearance_tab = QWidget()
        app_layout = QVBoxLayout(appearance_tab)
        app_layout.setSpacing(10)

        # 即時外觀預覽卡片
        app_layout.addWidget(QLabel("即時預覽（同步套用至桌面柵欄）:"))
        self.preview_widget = _FencePreviewWidget(self.fence_name, self.settings, self)
        app_layout.addWidget(self.preview_widget)

        # 柵欄名稱
        name_row = QHBoxLayout()
        name_row.addWidget(QLabel("柵欄名稱:"))
        self.title_input = QLineEdit(self.fence_name)
        self.title_input.setPlaceholderText("輸入柵欄名稱...")
        self.title_input.textChanged.connect(self._on_title_text_changed)
        name_row.addWidget(self.title_input, 1)
        app_layout.addLayout(name_row)

        # 精選玻璃配色色塊
        app_layout.addWidget(QLabel("毛玻璃主題色:"))
        presets_row = QHBoxLayout()
        presets_row.setSpacing(8)
        self.preset_buttons: list[tuple[str, QPushButton]] = []
        for label, hex_color in styles.FENCE_COLOR_PRESETS:
            btn = QPushButton()
            btn.setFixedSize(36, 30)
            btn.setToolTip(f"{label} ({hex_color})")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, hc=hex_color: self._select_color(hc))
            presets_row.addWidget(btn)
            self.preset_buttons.append((hex_color, btn))

        self.color_btn = QPushButton("自訂")
        self.color_btn.setIcon(icons.fa("palette", color="#e5e7eb"))
        self.color_btn.setFixedHeight(30)
        self.color_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.color_btn.clicked.connect(self.choose_color)
        presets_row.addWidget(self.color_btn, 1)
        app_layout.addLayout(presets_row)
        self._refresh_color_buttons()

        # 透明度
        opacity_pct = int(round(float(self.settings.get("opacity", styles.DEFAULT_FENCE_OPACITY)) * 100))
        self.opacity_label = QLabel(f"背景透明度: {opacity_pct}%")
        app_layout.addWidget(self.opacity_label)
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(0, 95)
        self.opacity_slider.setValue(opacity_pct)
        self.opacity_slider.valueChanged.connect(self.update_opacity)
        app_layout.addWidget(self.opacity_slider)

        # 標題字體大小
        font_size = int(self.settings.get("font_size", 13))
        self.font_label = QLabel(f"標題字體大小: {font_size}px")
        app_layout.addWidget(self.font_label)
        self.font_slider = QSlider(Qt.Orientation.Horizontal)
        self.font_slider.setRange(10, 22)
        self.font_slider.setValue(font_size)
        self.font_slider.valueChanged.connect(self.update_font)
        app_layout.addWidget(self.font_slider)

        # 排序方式
        app_layout.addWidget(QLabel("項目排序:"))
        self.sort_combo = QComboBox()
        current_sort = self.settings.get("sort_by", "name")
        for idx, (key, label) in enumerate(SORT_LABELS.items()):
            self.sort_combo.addItem(label, key)
            if key == current_sort:
                self.sort_combo.setCurrentIndex(idx)
        self.sort_combo.currentIndexChanged.connect(self.update_sort)
        app_layout.addWidget(self.sort_combo)

        # 高對比核取方塊
        self.view_mode_cb = FluentCheckBox("列表模式 (List View)")
        self.view_mode_cb.setChecked(self.settings.get("view_mode", "icon") == "list")
        self.view_mode_cb.toggled.connect(self.update_view_mode)
        app_layout.addWidget(self.view_mode_cb)

        self.ghost_cb = FluentCheckBox("隱藏模式 (Ghost Mode，滑鼠離開時自動淡出)")
        self.ghost_cb.setChecked(bool(self.settings.get("ghost_mode", False)))
        self.ghost_cb.toggled.connect(self.update_ghost)
        app_layout.addWidget(self.ghost_cb)

        app_layout.addStretch(1)
        tabs.addTab(appearance_tab, icons.fa("palette", color="#93c5fd"), "外觀與顯示")

        # --- 分頁 2：選用自動規則 ---
        rules_tab = QWidget()
        rules_layout = QVBoxLayout(rules_tab)
        rules_layout.setSpacing(10)

        hint = QLabel("選用功能：留空即為純手動拖放柵欄；若填入條件，符合的桌面檔案會自動收納至此。")
        hint.setObjectName("SubtitleLabel")
        hint.setWordWrap(True)
        rules_layout.addWidget(hint)

        rules_layout.addWidget(QLabel("副檔名匹配（逗號分隔，如 .pdf, .png）:"))
        self.ext_input = QLineEdit(", ".join(self.auto_rules["extensions"]))
        self.ext_input.setPlaceholderText("留空則不自動依副檔名收納")
        rules_layout.addWidget(self.ext_input)

        rules_layout.addWidget(QLabel("檔名關鍵字（逗號分隔，不區分大小寫）:"))
        self.kw_input = QLineEdit(", ".join(self.auto_rules["keywords"]))
        self.kw_input.setPlaceholderText("例如: 截圖, 報告")
        rules_layout.addWidget(self.kw_input)

        self.folders_cb = FluentCheckBox("自動收納桌面資料夾")
        self.folders_cb.setChecked(self.auto_rules["include_folders"])
        rules_layout.addWidget(self.folders_cb)

        self.catch_all_cb = FluentCheckBox("自動收納其餘未分類的桌面檔案")
        self.catch_all_cb.setChecked(self.auto_rules["catch_all"])
        rules_layout.addWidget(self.catch_all_cb)

        if self._excluded_count > 0:
            self.reset_excluded_btn = QPushButton(
                f"重設排除清單（目前忽略 {self._excluded_count} 個項目）"
            )
            self.reset_excluded_btn.setIcon(icons.fa("rotate-left", color="#d1d5db"))
            self.reset_excluded_btn.clicked.connect(self._on_reset_excluded)
            rules_layout.addWidget(self.reset_excluded_btn)

        rules_layout.addStretch(1)
        tabs.addTab(rules_tab, icons.fa("filter", color="#93c5fd"), "自動規則（選用）")

        main_layout.addWidget(tabs)

        # 底部操作列
        btns = QHBoxLayout()
        btns.addStretch(1)

        cancel_btn = QPushButton("取消")
        cancel_btn.setIcon(icons.fa("xmark", color="#9ca3af"))
        cancel_btn.clicked.connect(self.reject)
        btns.addWidget(cancel_btn)

        save_btn = QPushButton("套用設定")
        save_btn.setObjectName("PrimaryButton")
        save_btn.setIcon(icons.fa("check", color="#ffffff"))
        save_btn.clicked.connect(self._on_accept)
        btns.addWidget(save_btn)
        main_layout.addLayout(btns)

    def _on_title_text_changed(self, text: str):
        cleaned = text.strip() or self.fence_name
        self.new_fence_name = cleaned
        if hasattr(self, "preview_widget"):
            self.preview_widget.fence_name = cleaned
            self.preview_widget.update()

    def _emit_preview(self):
        if hasattr(self, "preview_widget"):
            self.preview_widget.update_preview(self.settings)
        self.preview_changed.emit(self.settings.copy())

    def _select_color(self, hex_color: str):
        self.settings["color"] = hex_color
        self._refresh_color_buttons()
        self._emit_preview()

    def _refresh_color_buttons(self):
        curr = str(self.settings.get("color", styles.DEFAULT_FENCE_COLOR)).lower()
        for hc, btn in self.preset_buttons:
            border = "2px solid #60a5fa" if hc.lower() == curr else "1px solid #3b4459"
            btn.setStyleSheet(
                f"background-color: {hc}; border: {border}; border-radius: 6px; padding: 0;"
            )

    def choose_color(self):
        color = QColorDialog.getColor(
            QColor(self.settings.get("color", styles.DEFAULT_FENCE_COLOR)), self
        )
        if color.isValid():
            self._select_color(color.name())

    def _on_reset_excluded(self):
        self.reset_excluded = True
        self.reset_excluded_btn.setText("已標記重設（套用後生效）")
        self.reset_excluded_btn.setEnabled(False)

    def _on_accept(self):
        self.auto_rules = rules.normalize_rule(
            {
                "extensions": self.ext_input.text(),
                "keywords": self.kw_input.text(),
                "include_folders": self.folders_cb.isChecked(),
                "catch_all": self.catch_all_cb.isChecked(),
            }
        )
        self.accept()

    def update_opacity(self, value: int):
        self.settings["opacity"] = value / 100.0
        self.opacity_label.setText(f"背景透明度: {value}%")
        self._emit_preview()

    def update_font(self, value: int):
        self.settings["font_size"] = value
        self.font_label.setText(f"標題字體大小: {value}px")
        self._emit_preview()

    def update_sort(self, index: int):
        key = self.sort_combo.itemData(index)
        if key:
            self.settings["sort_by"] = key
            self._emit_preview()

    def update_ghost(self, checked: bool):
        self.settings["ghost_mode"] = checked
        self._emit_preview()

    def update_view_mode(self, checked: bool):
        self.settings["view_mode"] = "list" if checked else "icon"
        self._emit_preview()


class ControlManager(QMainWindow):
    def __init__(self, app_icon: QIcon | None = None):
        super().__init__()
        self.app_icon = app_icon or icons.create_app_icon()
        self.setWindowTitle("Screen Fence — 桌面柵欄管理中心")
        self.setWindowIcon(self.app_icon)
        self.setMinimumSize(700, 520)
        self.resize(740, 560)
        self.setStyleSheet(styles.MAIN_STYLE)

        self.fences: dict[str, FenceWindow] = {}
        self.app_settings: dict = storage.DEFAULT_APP_SETTINGS.copy()
        self._native_icons_hidden_by_us = False
        self._hidden_desktop_items: set[str] = set()
        self.tray_icon: QSystemTrayIcon | None = None

        # 即時監控桌面變動
        self.desktop_watcher = QFileSystemWatcher(self)
        self.desktop_watcher.directoryChanged.connect(self._schedule_desktop_sync)
        self.sync_timer = QTimer(self)
        self.sync_timer.setSingleShot(True)
        self.sync_timer.timeout.connect(self.sync_desktop_files)

        self.init_tray()
        self.init_ui()
        styles.apply_dark_titlebar(self)
        self.load_data()
        self._setup_desktop_watcher()
        self.sync_desktop_files()

        atexit.register(self._restore_all_desktop_visibility_on_exit)

    def _restore_all_desktop_visibility_on_exit(self):
        """程式結束時，自動恢復所有隱藏的桌面單一圖示與原生桌面。"""
        for path in list(self._hidden_desktop_items):
            desktop_bridge.unhide_desktop_item(path)
        self._hidden_desktop_items.clear()

        if self._native_icons_hidden_by_us:
            desktop_bridge.set_native_desktop_icons_visible(True)
            self._native_icons_hidden_by_us = False

    def _setup_desktop_watcher(self):
        existing = self.desktop_watcher.directories()
        if existing:
            self.desktop_watcher.removePaths(existing)
        include_public = bool(self.app_settings.get("include_public_desktop", True))
        dirs = desktop_bridge.get_desktop_directories(include_public=include_public)
        if dirs:
            self.desktop_watcher.addPaths(dirs)

    def _schedule_desktop_sync(self, _path: str = ""):
        self.sync_timer.start(300)

    def init_tray(self):
        self.tray_icon = QSystemTrayIcon(self.app_icon, self)
        self.tray_icon.setToolTip("Screen Fence")

        tray_menu = QMenu()
        tray_menu.setStyleSheet(styles.MAIN_STYLE)

        open_action = tray_menu.addAction(icons.fa("sliders", color="#93c5fd"), "開啟管理中心")
        open_action.triggered.connect(self.show_manager)

        sync_action = tray_menu.addAction(icons.fa("arrows-rotate", color="#d1d5db"), "重新掃描桌面")
        sync_action.triggered.connect(self.sync_desktop_files)

        tray_menu.addSeparator()

        show_all = tray_menu.addAction(icons.fa("eye", color="#d1d5db"), "顯示所有柵欄")
        show_all.triggered.connect(self.show_all_fences)

        hide_all = tray_menu.addAction(icons.fa("eye-slash", color="#d1d5db"), "隱藏所有柵欄")
        hide_all.triggered.connect(self.hide_all_fences)

        self.tray_hide_native_action = tray_menu.addAction(
            icons.fa("desktop", color="#d1d5db"), "隱藏全部原生桌面圖示"
        )
        self.tray_hide_native_action.setCheckable(True)
        self.tray_hide_native_action.triggered.connect(self.set_hide_native_desktop)

        tray_menu.addSeparator()

        quit_action = tray_menu.addAction(icons.fa("power-off", color="#f87171"), "結束程式")
        quit_action.triggered.connect(self.quit_application)

        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self.tray_activated)
        self.tray_icon.show()

    def show_manager(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def tray_activated(self, reason):
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            if self.isVisible() and not self.isMinimized():
                self.hide()
            else:
                self.show_manager()

    def closeEvent(self, event):
        if self.tray_icon and self.tray_icon.isVisible():
            self.hide()
            event.ignore()
        else:
            self._restore_all_desktop_visibility_on_exit()
            self.save_data()
            event.accept()

    def quit_application(self):
        self.save_data()
        self._restore_all_desktop_visibility_on_exit()
        if self.tray_icon:
            self.tray_icon.hide()
        for fence in list(self.fences.values()):
            fence.close()
        app = QApplication.instance()
        if app:
            app.quit()

    def show_all_fences(self):
        for fence in self.fences.values():
            fence.show()

    def hide_all_fences(self):
        for fence in self.fences.values():
            fence.hide()

    def init_ui(self):
        root = QWidget()
        root.setObjectName("RootWidget")
        self.setCentralWidget(root)

        outer_layout = QVBoxLayout(root)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        body_layout = QHBoxLayout()
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        # --- 左側導覽列 ---
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(196)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(14, 20, 14, 16)
        side_layout.setSpacing(6)

        # 品牌標頭
        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        brand_icon = QLabel()
        brand_icon.setPixmap(self.app_icon.pixmap(34, 34))
        brand_icon.setFixedSize(34, 34)
        brand_row.addWidget(brand_icon)

        brand_text_col = QVBoxLayout()
        brand_text_col.setSpacing(1)
        brand_title = QLabel("Screen Fence")
        brand_title.setObjectName("BrandTitle")
        brand_sub = QLabel("桌面柵欄整理")
        brand_sub.setObjectName("BrandSub")
        brand_text_col.addWidget(brand_title)
        brand_text_col.addWidget(brand_sub)
        brand_row.addLayout(brand_text_col)
        side_layout.addLayout(brand_row)

        side_layout.addSpacing(20)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)

        self.nav_fences_btn = QPushButton("  柵欄管理")
        self.nav_fences_btn.setObjectName("NavButton")
        self.nav_fences_btn.setIcon(icons.fa("table-cells-large", color="#93c5fd"))
        self.nav_fences_btn.setIconSize(QSize(15, 15))
        self.nav_fences_btn.setCheckable(True)
        self.nav_fences_btn.setChecked(True)
        self.nav_fences_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.nav_fences_btn.clicked.connect(lambda: self.pages.setCurrentIndex(0))
        self.nav_group.addButton(self.nav_fences_btn)
        side_layout.addWidget(self.nav_fences_btn)

        self.nav_settings_btn = QPushButton("  偏好設定")
        self.nav_settings_btn.setObjectName("NavButton")
        self.nav_settings_btn.setIcon(icons.fa("gear", color="#9ca3af"))
        self.nav_settings_btn.setIconSize(QSize(15, 15))
        self.nav_settings_btn.setCheckable(True)
        self.nav_settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.nav_settings_btn.clicked.connect(lambda: self.pages.setCurrentIndex(1))
        self.nav_group.addButton(self.nav_settings_btn)
        side_layout.addWidget(self.nav_settings_btn)

        side_layout.addStretch(1)

        body_layout.addWidget(sidebar)

        # --- 右側內容堆疊區 ---
        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_fences_page())
        self.pages.addWidget(self._build_settings_page())
        body_layout.addWidget(self.pages, 1)

        outer_layout.addLayout(body_layout, 1)

        # --- 視窗正下方置中版權宣告 ---
        footer = QFrame()
        footer.setStyleSheet("background-color: #111318; border-top: 1px solid #202534;")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(12, 7, 12, 7)
        copyright_label = QLabel("Copyright © Liyuchiutiger Gongminshen")
        copyright_label.setObjectName("CopyrightLabel")
        copyright_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer_layout.addWidget(copyright_label)
        outer_layout.addWidget(footer)

        # --- 左下角可自由移動的互動吉祥物 ---
        self.mascot = mascot.MascotWidget("image/LiyuChillGuy.svg", parent=root)
        self.mascot.position_changed.connect(self._on_mascot_moved)
        self.mascot.reset_requested.connect(self._reset_mascot_position)
        self.mascot.raise_()
        self._place_mascot_bottom_left()

    def _place_mascot_bottom_left(self):
        root = self.centralWidget()
        if not root or not hasattr(self, "mascot"):
            return
        x = 32
        y = max(0, root.height() - self.mascot.height() - 34)
        self.mascot.move(x, y)
        self.mascot.raise_()

    def _on_mascot_moved(self, x: int, y: int):
        self.app_settings["mascot_pos"] = [x, y]
        self.save_data()

    def _reset_mascot_position(self):
        self.app_settings.pop("mascot_pos", None)
        self.mascot.set_has_custom_pos(False)
        self._place_mascot_bottom_left()
        self.save_data()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        root = self.centralWidget()
        if root and hasattr(self, "mascot"):
            if not self.mascot.has_custom_pos():
                self._place_mascot_bottom_left()
            else:
                max_x = max(0, root.width() - self.mascot.width())
                max_y = max(0, root.height() - self.mascot.height())
                self.mascot.move(
                    max(0, min(self.mascot.x(), max_x)),
                    max(0, min(self.mascot.y(), max_y)),
                )
                self.mascot.raise_()

    def _build_fences_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)

        title = QLabel("柵欄管理")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        sub = QLabel("所有檔案保留在桌面原處不搬移，雙擊柵欄標題欄可捲簾收合。")
        sub.setObjectName("SubtitleLabel")
        sub.setWordWrap(True)
        layout.addWidget(sub)

        # 新增柵欄卡片
        create_card = QFrame()
        create_card.setObjectName("Card")
        create_layout = QHBoxLayout(create_card)
        create_layout.setContentsMargins(14, 12, 14, 12)
        create_layout.setSpacing(10)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("輸入新柵欄名稱（按 Enter 快速建立）...")
        self.name_input.returnPressed.connect(self.add_fence)
        create_layout.addWidget(self.name_input, 1)

        add_btn = QPushButton("新增柵欄")
        add_btn.setObjectName("PrimaryButton")
        add_btn.setIcon(icons.fa("plus", color="#ffffff"))
        add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_btn.clicked.connect(self.add_fence)
        create_layout.addWidget(add_btn)

        layout.addWidget(create_card)

        # 柵欄清單卡片
        list_card = QFrame()
        list_card.setObjectName("Card")
        list_layout = QVBoxLayout(list_card)
        list_layout.setContentsMargins(14, 14, 14, 14)
        list_layout.setSpacing(12)

        list_header = QHBoxLayout()
        sec_title = QLabel("已建立的桌面柵欄")
        sec_title.setObjectName("SectionTitle")
        list_header.addWidget(sec_title)
        list_header.addStretch(1)

        rescan_btn = QPushButton("重新整理")
        rescan_btn.setIcon(icons.fa("arrows-rotate", color="#d1d5db"))
        rescan_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        rescan_btn.clicked.connect(self.sync_desktop_files)
        list_header.addWidget(rescan_btn)
        list_layout.addLayout(list_header)

        self.list_widget = QListWidget()
        self.list_widget.setIconSize(QSize(15, 15))
        self.list_widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list_widget.customContextMenuRequested.connect(self._show_list_context_menu)
        self.list_widget.itemDoubleClicked.connect(self.edit_selected_settings)
        self.list_widget.installEventFilter(self)
        list_layout.addWidget(self.list_widget, 1)

        # 底部操作列
        actions_row = QHBoxLayout()
        actions_row.setSpacing(8)

        rename_btn = QPushButton("重新命名")
        rename_btn.setIcon(icons.fa("pen", color="#93c5fd"))
        rename_btn.setToolTip("重新命名選取的柵欄（快捷鍵 F2）")
        rename_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        rename_btn.clicked.connect(self.rename_selected_fence)
        actions_row.addWidget(rename_btn)

        edit_btn = QPushButton("外觀與規則")
        edit_btn.setIcon(icons.fa("sliders", color="#93c5fd"))
        edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        edit_btn.clicked.connect(self.edit_selected_settings)
        actions_row.addWidget(edit_btn)

        self.lock_btn = QPushButton("全部鎖定")
        self.lock_btn.setIcon(icons.fa("lock", color="#d1d5db"))
        self.lock_btn.setCheckable(True)
        self.lock_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lock_btn.clicked.connect(self.toggle_lock)
        actions_row.addWidget(self.lock_btn)

        actions_row.addStretch(1)

        del_btn = QPushButton("刪除柵欄")
        del_btn.setObjectName("DangerButton")
        del_btn.setIcon(icons.fa("trash-can", color="#fca5a5"))
        del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        del_btn.clicked.connect(self.delete_selected)
        actions_row.addWidget(del_btn)

        list_layout.addLayout(actions_row)
        layout.addWidget(list_card, 1)
        return page

    def _build_settings_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)

        title = QLabel("偏好設定")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        sub = QLabel("自訂開機啟動與 Windows 桌面整合行為。")
        sub.setObjectName("SubtitleLabel")
        layout.addWidget(sub)

        # 系統與桌面設定卡片
        sys_card = QFrame()
        sys_card.setObjectName("Card")
        sys_layout = QVBoxLayout(sys_card)
        sys_layout.setContentsMargins(18, 16, 18, 16)
        sys_layout.setSpacing(12)

        sec1 = QLabel("桌面與啟動選項")
        sec1.setObjectName("SectionTitle")
        sys_layout.addWidget(sec1)

        self.autostart_cb = FluentCheckBox("開機時自動啟動 Screen Fence")
        self.autostart_cb.setChecked(storage.is_autostart_enabled())
        self.autostart_cb.toggled.connect(self.toggle_autostart)
        sys_layout.addWidget(self.autostart_cb)

        self.public_desktop_cb = FluentCheckBox("同步掃描公用桌面捷徑（Public Desktop）")
        self.public_desktop_cb.toggled.connect(self.toggle_public_desktop)
        sys_layout.addWidget(self.public_desktop_cb)

        self.hide_native_cb = FluentCheckBox("隱藏 Windows 全部原生桌面圖示（結束程式時自動恢復）")
        self.hide_native_cb.toggled.connect(self.set_hide_native_desktop)
        sys_layout.addWidget(self.hide_native_cb)

        layout.addWidget(sys_card)

        # 運作原理卡片
        info_card = QFrame()
        info_card.setObjectName("Card")
        info_layout = QVBoxLayout(info_card)
        info_layout.setContentsMargins(18, 16, 18, 16)
        info_layout.setSpacing(6)

        sec2 = QLabel("桌面分區運作機制")
        sec2.setObjectName("SectionTitle")
        info_layout.addWidget(sec2)

        desc = QLabel(
            "• 零檔案搬移：不建立額外資料夾、不修改檔案屬性，所有檔案皆留在桌面原處。\n"
            "• 自由整理：可拖曳分類與自訂外觀，雙擊柵欄標題欄即可捲簾收合／展開。\n"
            "• 安全可逆：若開啟隱藏原生桌面圖示，結束本程式時會自動恢復顯示。"
        )
        desc.setObjectName("SubtitleLabel")
        desc.setWordWrap(True)
        info_layout.addWidget(desc)

        layout.addWidget(info_card)
        layout.addStretch(1)
        return page

    def _migrate_legacy_if_needed(self, fences_data: list[dict]) -> bool:
        path_map = desktop_bridge.migrate_legacy_assets(storage.LEGACY_ASSETS_DIR)
        if not path_map:
            return False

        for record in fences_data:
            updated = []
            for p in record.get("pinned_paths", []):
                norm = os.path.normcase(os.path.abspath(p))
                updated.append(path_map.get(norm, p))
            record["pinned_paths"] = updated
        return True

    def load_data(self):
        fences_data, app_settings = storage.load_config()
        self.app_settings = app_settings

        migrated = self._migrate_legacy_if_needed(fences_data)

        removed_desktop_box = False
        for item in fences_data:
            if item.get("is_desktop_box"):
                removed_desktop_box = True
                continue
            self.create_fence(item)

        hide_native = bool(self.app_settings.get("hide_native_desktop", False))
        self._sync_lock_button()

        self.public_desktop_cb.blockSignals(True)
        self.public_desktop_cb.setChecked(bool(self.app_settings.get("include_public_desktop", True)))
        self.public_desktop_cb.blockSignals(False)

        self.set_hide_native_desktop(hide_native, save=False)
        if hide_native:
            QTimer.singleShot(250, lambda: desktop_bridge.set_native_desktop_icons_visible(False))

        # 回復吉祥物記憶位置（若未手動移動過則預設左下角）
        saved_pos = self.app_settings.get("mascot_pos")
        if isinstance(saved_pos, list) and len(saved_pos) == 2:
            self.mascot.set_has_custom_pos(True)
            self.mascot.move(int(saved_pos[0]), int(saved_pos[1]))
            self.mascot.raise_()
        else:
            self._place_mascot_bottom_left()

        if removed_desktop_box or migrated:
            self.save_data()

        if migrated:
            QTimer.singleShot(
                400,
                lambda: QMessageBox.information(
                    self,
                    "已完成舊版檔案還原",
                    "偵測到舊版 fence_assets 資料夾內的檔案，已全部安全還原回桌面原處並保留您的柵欄分類。",
                ),
            )

    def set_hide_native_desktop(self, hide: bool, save: bool = True):
        self.app_settings["hide_native_desktop"] = bool(hide)

        self.hide_native_cb.blockSignals(True)
        self.hide_native_cb.setChecked(bool(hide))
        self.hide_native_cb.blockSignals(False)

        if hasattr(self, "tray_hide_native_action"):
            self.tray_hide_native_action.blockSignals(True)
            self.tray_hide_native_action.setChecked(bool(hide))
            self.tray_hide_native_action.blockSignals(False)

        if hide:
            if desktop_bridge.set_native_desktop_icons_visible(False):
                self._native_icons_hidden_by_us = True
            self.sync_desktop_files()
        else:
            desktop_bridge.set_native_desktop_icons_visible(True)
            self._native_icons_hidden_by_us = False

        if save:
            self.save_data()

    def toggle_public_desktop(self, enabled: bool):
        self.app_settings["include_public_desktop"] = bool(enabled)
        self._setup_desktop_watcher()
        self.sync_desktop_files()
        self.save_data()

    def toggle_autostart(self, enabled: bool):
        if not storage.set_autostart(enabled):
            QMessageBox.warning(self, "錯誤", "無法修改登錄檔，請嘗試以管理員權限執行。")
            self.autostart_cb.blockSignals(True)
            self.autostart_cb.setChecked(not enabled)
            self.autostart_cb.blockSignals(False)

    def _sync_lock_button(self):
        all_locked = bool(self.fences) and all(f.locked for f in self.fences.values())
        self.lock_btn.blockSignals(True)
        self.lock_btn.setChecked(all_locked)
        self.lock_btn.setText("全部解鎖" if all_locked else "全部鎖定")
        icon_name = "lock-open" if all_locked else "lock"
        icon_color = "#ffffff" if all_locked else "#d1d5db"
        self.lock_btn.setIcon(icons.fa(icon_name, color=icon_color))
        self.lock_btn.blockSignals(False)

    def _format_list_label(self, fence: FenceWindow) -> str:
        tags = []
        if fence.auto_rules.get("catch_all") or rules.has_explicit_rule(fence.auto_rules):
            tags.append("規則")
        if fence.locked:
            tags.append("鎖定")
        suffix = f"   ·  {' / '.join(tags)}" if tags else ""
        return f"{fence.windowTitle()}  ({len(fence.display_paths)}){suffix}"

    def _refresh_list_labels(self):
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            if not item:
                continue
            fid = item.data(Qt.ItemDataRole.UserRole)
            fence = self.fences.get(fid)
            if fence:
                item.setText(self._format_list_label(fence))
                ic = icons.fa("lock", color="#60a5fa") if fence.locked else icons.fa("table-cells-large", color="#9ca3af")
                item.setIcon(ic)

    def _sync_desktop_uniqueness(self, all_fenced_paths: set[str]):
        """確保拖進柵欄的桌面檔案原圖示自動隱藏、移出或刪柵欄時自動恢復顯示（桌面保持唯一）。"""
        desired_hidden = {
            os.path.abspath(p)
            for p in all_fenced_paths
            if os.path.exists(p) and desktop_bridge.is_on_desktop(p)
        }
        desired_norms = {os.path.normcase(p): p for p in desired_hidden}
        current_norms = {os.path.normcase(p): p for p in self._hidden_desktop_items}

        for norm, path in desired_norms.items():
            if norm not in current_norms:
                if desktop_bridge.hide_desktop_item(path):
                    self._hidden_desktop_items.add(path)

        for norm, path in list(current_norms.items()):
            if norm not in desired_norms:
                desktop_bridge.unhide_desktop_item(path)
                self._hidden_desktop_items.discard(path)

    def sync_desktop_files(self):
        """掃描桌面並即時更新所有柵欄顯示內容與桌面唯一性狀態。"""
        include_public = bool(self.app_settings.get("include_public_desktop", True))

        managed_paths = set(self._hidden_desktop_items)
        specs: list[dict] = []
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            if not item:
                continue
            fid = item.data(Qt.ItemDataRole.UserRole)
            fence = self.fences.get(fid)
            if fence:
                managed_paths.update(fence.pinned_paths)
                specs.append(fence.to_spec())

        desktop_files = desktop_bridge.scan_desktop_items(
            include_public=include_public, managed_paths=managed_paths
        )

        classified = rules.classify_desktop_files(desktop_files, specs)
        all_fenced: set[str] = set()
        for fid, paths in classified.items():
            all_fenced.update(paths)
            fence = self.fences.get(fid)
            if fence:
                fence.set_display_paths(paths)

        self._sync_desktop_uniqueness(all_fenced)
        self._refresh_list_labels()

    def create_fence(self, data: dict):
        fid = data["id"]
        title = data.get("title", "新盒子")

        fence = FenceWindow(
            fence_id=fid,
            title=title,
            x=data.get("x", 100),
            y=data.get("y", 100),
            w=data.get("w", 320),
            h=data.get("h", 240),
            pinned_paths=data.get("pinned_paths", []),
            excluded_paths=data.get("excluded_paths", []),
            auto_rules=data.get("auto_rules"),
            settings=data.get("settings"),
            is_desktop_box=bool(data.get("is_desktop_box", False)),
        )
        fence.moved.connect(self.save_data)
        fence.resized.connect(self.save_data)
        fence.settings_changed.connect(self.save_data)
        fence.settings_requested.connect(self.open_fence_settings)
        fence.title_renamed.connect(self.update_title_in_list)
        fence.delete_requested.connect(self.handle_fence_delete)
        fence.create_fence_requested.connect(self.add_fence_via_dialog)
        fence.lock_toggled.connect(self.handle_lock_toggled)
        fence.items_transferred.connect(self.handle_items_transferred)
        fence.external_files_dropped.connect(self.handle_external_files_dropped)
        fence.items_virtual_removed.connect(self.handle_items_virtual_removed)
        fence.items_trashed.connect(self.handle_items_trashed)
        fence.items_reordered.connect(self.handle_items_reordered)
        fence.item_renamed.connect(self.handle_item_renamed)

        fence.show()
        self.fences[fid] = fence

        list_item = QListWidgetItem(
            icons.fa("table-cells-large", color="#9ca3af"), self._format_list_label(fence)
        )
        list_item.setData(Qt.ItemDataRole.UserRole, fid)
        self.list_widget.addItem(list_item)

    @staticmethod
    def _remove_path_from_list(path_list: list[str], target_path: str) -> list[str]:
        target_norm = os.path.normcase(os.path.abspath(target_path))
        return [p for p in path_list if os.path.normcase(os.path.abspath(p)) != target_norm]

    @staticmethod
    def _add_path_unique(path_list: list[str], target_path: str) -> list[str]:
        abs_target = os.path.abspath(target_path)
        target_norm = os.path.normcase(abs_target)
        if any(os.path.normcase(os.path.abspath(p)) == target_norm for p in path_list):
            return path_list
        return path_list + [abs_target]

    def handle_items_transferred(self, source_fid: str, target_fid: str, paths: list[str]):
        """跨柵欄單筆／批次拖放：轉換歸屬，檔案維持於桌面原處。"""
        if target_fid not in self.fences or not paths:
            return

        for path in paths:
            for fid, fence in self.fences.items():
                if fid == target_fid:
                    fence.pinned_paths = self._add_path_unique(fence.pinned_paths, path)
                    fence.excluded_paths = self._remove_path_from_list(fence.excluded_paths, path)
                else:
                    fence.pinned_paths = self._remove_path_from_list(fence.pinned_paths, path)

        self.sync_desktop_files()
        self.save_data()

    def handle_external_files_dropped(self, target_fid: str, paths: list[str]):
        """外部拖入檔案：收入目標柵欄（檔案留在桌面原處）。"""
        if target_fid not in self.fences:
            return

        for path in paths:
            for fid, fence in self.fences.items():
                if fid == target_fid:
                    fence.pinned_paths = self._add_path_unique(fence.pinned_paths, path)
                    fence.excluded_paths = self._remove_path_from_list(fence.excluded_paths, path)
                else:
                    fence.pinned_paths = self._remove_path_from_list(fence.pinned_paths, path)

        self.sync_desktop_files()
        self.save_data()

    def handle_items_virtual_removed(self, fid: str, paths: list[str]):
        """從指定柵欄批次移出項目（不刪除任何桌面檔案）。"""
        fence = self.fences.get(fid)
        if not fence or not paths:
            return

        has_rule = rules.has_explicit_rule(fence.auto_rules) or fence.auto_rules.get("catch_all")
        for path in paths:
            fence.pinned_paths = self._remove_path_from_list(fence.pinned_paths, path)
            if has_rule:
                fence.excluded_paths = self._add_path_unique(fence.excluded_paths, path)

        self.sync_desktop_files()
        self.save_data()

    def handle_items_trashed(self, _fid: str, paths: list[str]):
        for path in paths:
            abs_path = os.path.abspath(path)
            self._hidden_desktop_items.discard(abs_path)
            for fence in self.fences.values():
                fence.pinned_paths = self._remove_path_from_list(fence.pinned_paths, abs_path)
                fence.excluded_paths = self._remove_path_from_list(fence.excluded_paths, abs_path)
        self.sync_desktop_files()
        self.save_data()

    def handle_items_reordered(self, fid: str, ordered_paths: list[str]):
        """同柵欄拖曳換位置後，儲存新的手動順序。"""
        fence = self.fences.get(fid)
        if not fence:
            return
        fence.pinned_paths = list(ordered_paths)
        fence.settings["sort_by"] = "manual"
        self.save_data()

    def handle_item_renamed(self, _fid: str, old_path: str, new_path: str):
        """檔案原地重新命名後，同步更新各柵欄的釘選與排除路徑並存檔。"""
        old_norm = os.path.normcase(os.path.abspath(old_path))
        new_abs = os.path.abspath(new_path)

        for fence in self.fences.values():
            fence.pinned_paths = [
                new_abs if os.path.normcase(os.path.abspath(p)) == old_norm else p
                for p in fence.pinned_paths
            ]
            fence.excluded_paths = [
                new_abs if os.path.normcase(os.path.abspath(p)) == old_norm else p
                for p in fence.excluded_paths
            ]

        self.sync_desktop_files()
        self.save_data()

    def open_fence_settings(self, fence_id: str):
        fence = self.fences.get(fence_id)
        if not fence:
            return

        original_settings = fence.settings.copy()
        dialog = FenceSettingsDialog(
            fence.windowTitle(),
            fence.settings,
            fence.auto_rules,
            excluded_count=len(fence.excluded_paths),
            parent=self,
        )
        # 調整外觀時即時同步預覽桌面上真實的柵欄
        dialog.preview_changed.connect(
            lambda preview_cfg: fence.update_settings(preview_cfg, emit_signal=False)
        )
        if dialog.exec():
            if dialog.reset_excluded:
                fence.excluded_paths = []
            if dialog.new_fence_name and dialog.new_fence_name != fence.windowTitle():
                fence.set_title(dialog.new_fence_name)
            fence.update_settings(dialog.settings, dialog.auto_rules)
            self.sync_desktop_files()
            self.save_data()
        else:
            # 使用者按下取消時，完整還原為原本的外觀設定
            fence.update_settings(original_settings, emit_signal=False)

    def rename_selected_fence(self):
        """重新命名清單中選取的柵欄。"""
        item = self.list_widget.currentItem()
        if not item:
            return
        fence_id = item.data(Qt.ItemDataRole.UserRole)
        fence = self.fences.get(fence_id)
        if not fence:
            return

        dlg = QInputDialog(self)
        dlg.setWindowTitle("重新命名柵欄")
        dlg.setLabelText("請輸入新的柵欄名稱:")
        dlg.setTextValue(fence.windowTitle())
        dlg.setOkButtonText("確定")
        dlg.setCancelButtonText("取消")
        dlg.setStyleSheet(styles.MAIN_STYLE)
        styles.apply_dark_titlebar(dlg)

        if dlg.exec():
            cleaned = dlg.textValue().strip()
            if cleaned and cleaned != fence.windowTitle():
                fence.set_title(cleaned)
                self._refresh_list_labels()
                self.save_data()

    def _show_list_context_menu(self, pos):
        item = self.list_widget.itemAt(pos)
        if not item:
            return
        self.list_widget.setCurrentItem(item)
        menu = QMenu(self)
        menu.setStyleSheet(styles.MAIN_STYLE)

        rename_act = menu.addAction(icons.fa("pen", color="#93c5fd"), "重新命名 (F2)")
        edit_act = menu.addAction(icons.fa("sliders", color="#d1d5db"), "外觀與規則")
        menu.addSeparator()
        del_act = menu.addAction(icons.fa("trash-can", color="#f87171"), "刪除柵欄")

        action = menu.exec(self.list_widget.mapToGlobal(pos))
        if action == rename_act:
            self.rename_selected_fence()
        elif action == edit_act:
            self.edit_selected_settings()
        elif action == del_act:
            self.delete_selected()

    def eventFilter(self, obj, event):
        if (
            obj is getattr(self, "list_widget", None)
            and event.type() == event.Type.KeyPress
            and event.key() == Qt.Key.Key_F2
        ):
            self.rename_selected_fence()
            return True
        return super().eventFilter(obj, event)

    def edit_selected_settings(self):
        item = self.list_widget.currentItem()
        if not item:
            return
        fence_id = item.data(Qt.ItemDataRole.UserRole)
        self.open_fence_settings(fence_id)

    def add_fence_via_dialog(self):
        """由桌面柵欄右鍵選單快速建立新柵欄。"""
        dlg = QInputDialog(self)
        dlg.setWindowTitle("新建柵欄")
        dlg.setLabelText("請輸入新柵欄名稱:")
        dlg.setTextValue("新柵欄")
        dlg.setOkButtonText("確定")
        dlg.setCancelButtonText("取消")
        dlg.setStyleSheet(styles.MAIN_STYLE)
        styles.apply_dark_titlebar(dlg)
        if dlg.exec():
            self._create_new_fence(dlg.textValue().strip() or "新柵欄")

    def add_fence(self):
        title = self.name_input.text().strip() or "新柵欄"
        self._create_new_fence(title)
        self.name_input.clear()

    def _create_new_fence(self, title: str):
        offset = (len(self.fences) % 8) * 30

        item = {
            "id": str(uuid.uuid4()),
            "title": title,
            "x": 420 + offset,
            "y": 40 + offset,
            "w": 320,
            "h": 240,
            "pinned_paths": [],
            "excluded_paths": [],
            "auto_rules": rules.normalize_rule({}),
            "settings": {
                "color": styles.DEFAULT_FENCE_COLOR,
                "opacity": styles.DEFAULT_FENCE_OPACITY,
                "font_size": 13,
                "ghost_mode": False,
                "view_mode": "icon",
                "sort_by": "name",
                "locked": False,
            },
            "is_desktop_box": False,
        }
        self.create_fence(item)
        self._sync_lock_button()
        self.sync_desktop_files()
        self.save_data()

    def handle_fence_delete(self, fid: str):
        """解散自訂盒子，項目自動回到「桌面」盒子。"""
        if fid in self.fences:
            fence = self.fences[fid]
            if fence.is_desktop_box:
                return
            for i in range(self.list_widget.count()):
                item = self.list_widget.item(i)
                if item and item.data(Qt.ItemDataRole.UserRole) == fid:
                    self.list_widget.takeItem(i)
                    break

            fence.close()
            del self.fences[fid]
            self._sync_lock_button()
            self.sync_desktop_files()
            self.save_data()

    def handle_lock_toggled(self, fid: str, locked: bool):
        if fid in self.fences:
            self.fences[fid].set_locked(locked)
            self._sync_lock_button()
            self._refresh_list_labels()
            self.save_data()

    def update_title_in_list(self, _fid: str, _new_title: str):
        self._refresh_list_labels()
        self.save_data()

    def delete_selected(self):
        item = self.list_widget.currentItem()
        if not item:
            return

        fence_id = item.data(Qt.ItemDataRole.UserRole)
        fence = self.fences.get(fence_id)
        if not fence:
            self.list_widget.takeItem(self.list_widget.row(item))
            return

        if fence.is_desktop_box:
            QMessageBox.information(
                self, "無法解散", "「桌面」為預設未分類項目存放區，無法解散。"
            )
            return

        if styles.ask_confirm(
            self,
            "解散盒子確認",
            f"確定要解散「{fence.windowTitle()}」嗎？\n盒子內的所有項目將自動回到「桌面」區，不會刪除任何檔案。",
        ):
            self.handle_fence_delete(fence_id)

    def toggle_lock(self):
        locked = self.lock_btn.isChecked()
        for fence in self.fences.values():
            fence.set_locked(locked)
        self._sync_lock_button()
        self._refresh_list_labels()
        self.save_data()

    def save_data(self):
        data = []
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            if not item:
                continue
            fid = item.data(Qt.ItemDataRole.UserRole)
            fence = self.fences.get(fid)
            if fence:
                data.append(fence.to_spec())
        storage.save_config(data, self.app_settings)


def notify_existing_instance() -> bool:
    socket = QLocalSocket()
    socket.connectToServer(SINGLE_INSTANCE_KEY)
    if socket.waitForConnected(300):
        socket.write(b"SHOW")
        socket.flush()
        socket.waitForBytesWritten(300)
        socket.disconnectFromServer()
        return True
    return False


def start_single_instance_server(manager: ControlManager) -> QLocalServer:
    QLocalServer.removeServer(SINGLE_INSTANCE_KEY)
    server = QLocalServer(manager)

    def on_new_connection():
        client = server.nextPendingConnection()
        if client:
            client.waitForReadyRead(200)
            client.close()
            client.deleteLater()
        manager.show_manager()

    server.newConnection.connect(on_new_connection)
    server.listen(SINGLE_INSTANCE_KEY)
    return server


def global_exception_handler(exctype, value, tb):
    error_msg = "".join(traceback.format_exception(exctype, value, tb))
    print(error_msg, file=sys.stderr)
    if QApplication.instance() is not None:
        QMessageBox.critical(
            None,
            "致命錯誤",
            f"程式發生未預期的錯誤:\n{value}\n\n詳細資訊已記錄在主控台。",
        )


if __name__ == "__main__":
    sys.excepthook = global_exception_handler

    try:
        app = QApplication(sys.argv)
        app.setQuitOnLastWindowClosed(False)
        app.setStyleSheet(styles.MAIN_STYLE)

        if notify_existing_instance():
            sys.exit(0)

        app_icon = icons.create_app_icon()
        app.setWindowIcon(app_icon)

        manager = ControlManager(app_icon=app_icon)
        _instance_server = start_single_instance_server(manager)
        manager.show()
        sys.exit(app.exec())
    except Exception:
        traceback.print_exc()
