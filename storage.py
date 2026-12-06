"""純虛擬設定儲存層：僅保存柵欄版面與虛擬分類規則，絕不搬移或建立實體檔案存放資料夾。"""

import json
import os
import sys
import tempfile


def get_base_dir() -> str:
    """取得應用程式根目錄（支援一般執行與 PyInstaller 打包後的執行檔）。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


BASE_DIR = get_base_dir()
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")
# 僅供啟動時偵測並將舊版遺留檔案安全還原回桌面
LEGACY_ASSETS_DIR = os.path.join(BASE_DIR, "fence_assets")

DEFAULT_APP_SETTINGS = {
    "hide_native_desktop": False,
    "include_public_desktop": True,
}


def _normalize_fence_record(item: dict) -> dict:
    """將舊版或新版柵欄設定統一正規化為 v2 虛擬柵欄格式。"""
    pinned = item.get("pinned_paths")
    if pinned is None:
        # 向下相容舊版 file_paths / files
        pinned = item.get("file_paths") or item.get("files") or []

    excluded = item.get("excluded_paths") or []
    auto_rules = item.get("auto_rules") or {}
    settings = item.get("settings") or {}

    return {
        "id": item["id"],
        "title": item.get("title", "新柵欄"),
        "x": int(item.get("x", 100)),
        "y": int(item.get("y", 100)),
        "w": int(item.get("w", 300)),
        "h": int(item.get("h", 220)),
        "pinned_paths": [os.path.abspath(p) for p in pinned if isinstance(p, str) and p],
        "excluded_paths": [os.path.abspath(p) for p in excluded if isinstance(p, str) and p],
        "auto_rules": auto_rules,
        "settings": settings,
        "is_desktop_box": bool(item.get("is_desktop_box", False)),
    }


def save_config(fences_data: list, app_settings: dict | None = None) -> bool:
    """使用原子寫入方式儲存完整虛擬柵欄設定（v2 格式）。"""
    payload = {
        "version": 2,
        "app_settings": {**DEFAULT_APP_SETTINGS, **(app_settings or {})},
        "fences": fences_data,
    }
    tmp_path = None
    try:
        os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(
            prefix="config_", suffix=".tmp", dir=os.path.dirname(CONFIG_FILE)
        )
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=4, ensure_ascii=False)
        os.replace(tmp_path, CONFIG_FILE)
        return True
    except Exception as e:
        print(f"儲存設定檔失敗: {e}")
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        return False


def load_config() -> tuple[list[dict], dict]:
    """讀取設定檔並回傳 (fences_list, app_settings)，自動相容舊版 list 格式。"""
    app_settings = DEFAULT_APP_SETTINGS.copy()
    if not os.path.exists(CONFIG_FILE):
        return [], app_settings

    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except Exception as e:
        print(f"讀取設定檔失敗: {e}")
        return [], app_settings

    if isinstance(raw, list):
        # 舊版 v1 格式
        raw_fences = raw
    elif isinstance(raw, dict):
        if isinstance(raw.get("app_settings"), dict):
            app_settings.update(raw["app_settings"])
        raw_fences = raw.get("fences", [])
    else:
        raw_fences = []

    fences = [
        _normalize_fence_record(item)
        for item in raw_fences
        if isinstance(item, dict) and "id" in item
    ]
    return fences, app_settings


def _get_autostart_command() -> str:
    """產生開機自動啟動的執行命令。"""
    if getattr(sys, "frozen", False):
        return f'"{os.path.abspath(sys.executable)}"'

    script_path = os.path.abspath(sys.argv[0])
    python_exe = os.path.abspath(sys.executable)
    pythonw_exe = os.path.join(os.path.dirname(python_exe), "pythonw.exe")
    launcher = pythonw_exe if os.path.exists(pythonw_exe) else python_exe
    return f'"{launcher}" "{script_path}"'


def set_autostart(enabled: bool) -> bool:
    """設定或移除 Windows 開機自動啟動登錄檔項目。"""
    if os.name != "nt":
        return False

    import winreg

    app_name = "ScreenFence"
    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE
        ) as key:
            if enabled:
                winreg.SetValueEx(key, app_name, 0, winreg.REG_SZ, _get_autostart_command())
            else:
                try:
                    winreg.DeleteValue(key, app_name)
                except FileNotFoundError:
                    pass
        return True
    except Exception as e:
        print(f"修改登錄檔失敗: {e}")
        return False


def is_autostart_enabled() -> bool:
    """檢查是否已啟用 Windows 開機自動啟動。"""
    if os.name != "nt":
        return False

    import winreg

    app_name = "ScreenFence"
    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_READ
        ) as key:
            try:
                winreg.QueryValueEx(key, app_name)
                return True
            except FileNotFoundError:
                return False
    except Exception as e:
        print(f"讀取登錄檔失敗: {e}")
        return False
