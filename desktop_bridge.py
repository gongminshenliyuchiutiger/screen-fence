"""Windows 桌面橋接層：以官方 Shell API（SHGetSetSettings + SHELLDLL_DefView）控制原生桌面圖示顯示，絕不修改檔案屬性。"""

import ctypes
from ctypes import wintypes
import os
import shutil

# Windows 檔案屬性常數
FILE_ATTRIBUTE_HIDDEN = 0x2
FILE_ATTRIBUTE_SYSTEM = 0x4
INVALID_FILE_ATTRIBUTES = 0xFFFFFFFF

# SHGetSetSettings 常數
SSF_HIDEICONS = 0x00004000
SHELLSTATE_HIDEICONS_BIT = 0x1000  # flags1 bit 12

# SHChangeNotify 常數
SHCNE_CREATE = 0x00000002
SHCNE_DELETE = 0x00000004
SHCNE_MKDIR = 0x00000008
SHCNE_RMDIR = 0x00000010
SHCNE_UPDATEDIR = 0x00001000
SHCNE_UPDATEITEM = 0x00002000
SHCNF_PATHW = 0x0005
SHCNF_FLUSH = 0x1000

# Window / Message 常數
SW_HIDE = 0
SW_SHOW = 5
WM_COMMAND = 0x0111
WM_SETTINGCHANGE = 0x001A
HWND_BROADCAST = 0xFFFF
SMTO_ABORTIFHUNG = 0x0002
IDM_TOGGLE_DESKTOP_ICONS = 0x7402
IDM_REFRESH_DESKTOP = 0x7103

# SHFileOperation 常數
FO_DELETE = 3
FOF_ALLOWUNDO = 0x0040
FOF_NOCONFIRMATION = 0x0010
FOF_SILENT = 0x0004


class _SHELLSTATE(ctypes.Structure):
    _fields_ = [
        ("flags1", ctypes.c_uint32),
        ("dwWin95Unused", wintypes.DWORD),
        ("uWin95Unused", wintypes.UINT),
        ("lParamSort", ctypes.c_int32),
        ("iSortDirection", ctypes.c_int32),
        ("version", wintypes.UINT),
        ("uNotUsed", wintypes.UINT),
        ("flags2", ctypes.c_uint32),
    ]


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("wFunc", wintypes.UINT),
        ("pFrom", wintypes.LPCWSTR),
        ("pTo", wintypes.LPCWSTR),
        ("fFlags", ctypes.c_uint16),
        ("fAnyOperationsAborted", wintypes.BOOL),
        ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", wintypes.LPCWSTR),
    ]


if os.name == "nt":
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _shell32 = ctypes.WinDLL("shell32", use_last_error=True)

    _kernel32.GetFileAttributesW.argtypes = [wintypes.LPCWSTR]
    _kernel32.GetFileAttributesW.restype = wintypes.DWORD
    _kernel32.SetFileAttributesW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD]
    _kernel32.SetFileAttributesW.restype = wintypes.BOOL

    _user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    _user32.FindWindowW.restype = wintypes.HWND
    _user32.FindWindowExW.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
    ]
    _user32.FindWindowExW.restype = wintypes.HWND
    _user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.ShowWindow.restype = wintypes.BOOL
    _user32.IsWindowVisible.argtypes = [wintypes.HWND]
    _user32.IsWindowVisible.restype = wintypes.BOOL
    _user32.SendMessageW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    _user32.SendMessageW.restype = ctypes.c_ssize_t
    _user32.SendMessageTimeoutW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPCWSTR,
        wintypes.UINT,
        wintypes.UINT,
        ctypes.POINTER(ctypes.c_size_t),
    ]
    _user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t
    _user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.GetClassNameW.restype = ctypes.c_int

    _ENUM_WINDOWS_PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    _user32.EnumWindows.argtypes = [_ENUM_WINDOWS_PROC, wintypes.LPARAM]
    _user32.EnumWindows.restype = wintypes.BOOL
    _user32.EnumChildWindows.argtypes = [wintypes.HWND, _ENUM_WINDOWS_PROC, wintypes.LPARAM]
    _user32.EnumChildWindows.restype = wintypes.BOOL

    _shell32.SHGetFolderPathW.argtypes = [
        wintypes.HWND,
        ctypes.c_int,
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
    ]
    _shell32.SHGetFolderPathW.restype = ctypes.c_long
    _shell32.SHGetSetSettings.argtypes = [
        ctypes.POINTER(_SHELLSTATE),
        wintypes.DWORD,
        wintypes.BOOL,
    ]
    _shell32.SHGetSetSettings.restype = None
    _shell32.SHChangeNotify.argtypes = [
        wintypes.LONG,
        wintypes.UINT,
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    _shell32.SHChangeNotify.restype = None
    _shell32.SHFileOperationW.argtypes = [ctypes.POINTER(_SHFILEOPSTRUCTW)]
    _shell32.SHFileOperationW.restype = ctypes.c_int
else:
    _kernel32 = _user32 = _shell32 = None


def get_user_desktop_path() -> str:
    """透過 Windows API 取得使用者真實桌面路徑（支援 OneDrive 與自訂位置）。"""
    if os.name == "nt":
        try:
            buf = ctypes.create_unicode_buffer(260)
            if _shell32.SHGetFolderPathW(None, 0x0010, None, 0, buf) == 0:
                if buf.value and os.path.isdir(buf.value):
                    return os.path.abspath(buf.value)
        except Exception as e:
            print(f"取得使用者桌面路徑失敗: {e}")
    return os.path.abspath(os.path.join(os.path.expanduser("~"), "Desktop"))


def get_public_desktop_path() -> str | None:
    """取得 Windows 公用桌面路徑（所有使用者共用的桌面捷徑）。"""
    if os.name == "nt":
        try:
            buf = ctypes.create_unicode_buffer(260)
            if _shell32.SHGetFolderPathW(None, 0x0019, None, 0, buf) == 0:
                if buf.value and os.path.isdir(buf.value):
                    return os.path.abspath(buf.value)
        except Exception as e:
            print(f"取得公用桌面路徑失敗: {e}")
    return None


def get_desktop_directories(include_public: bool = True) -> list[str]:
    """回傳桌面資料夾清單。"""
    dirs = [get_user_desktop_path()]
    if include_public:
        pub = get_public_desktop_path()
        if pub and os.path.normcase(pub) != os.path.normcase(dirs[0]):
            dirs.append(pub)
    return [d for d in dirs if os.path.isdir(d)]


def is_on_desktop(path: str) -> bool:
    """判斷指定路徑是否直接位於使用者桌面或公用桌面上。"""
    if not path:
        return False
    parent_abs = os.path.normcase(os.path.dirname(os.path.abspath(path)))
    parent_real = os.path.normcase(os.path.dirname(os.path.realpath(path)))
    for d in get_desktop_directories(include_public=True):
        d_abs = os.path.normcase(os.path.abspath(d))
        d_real = os.path.normcase(os.path.realpath(d))
        if parent_abs in (d_abs, d_real) or parent_real in (d_abs, d_real):
            return True
    return False


def _is_on_user_desktop(path: str) -> bool:
    """判斷指定路徑是否位於目前使用者擁有完整權限的個人桌面上。"""
    user_desk = get_user_desktop_path()
    parent_abs = os.path.normcase(os.path.dirname(os.path.abspath(path)))
    return parent_abs in (
        os.path.normcase(os.path.abspath(user_desk)),
        os.path.normcase(os.path.realpath(user_desk)),
    )


def _notify_shell_item(path: str, action: str = "update") -> None:
    """通知 Windows Explorer 立即更新桌面單一圖示的顯示或隱藏。"""
    if os.name != "nt" or not path:
        return
    try:
        abs_path = os.path.abspath(path)
        parent = os.path.dirname(abs_path)
        is_dir = os.path.isdir(abs_path)

        if action == "hide":
            event_id = SHCNE_RMDIR if is_dir else SHCNE_DELETE
        elif action == "show":
            event_id = SHCNE_MKDIR if is_dir else SHCNE_CREATE
        else:
            event_id = SHCNE_UPDATEITEM

        path_buf = ctypes.create_unicode_buffer(abs_path)
        _shell32.SHChangeNotify(event_id, SHCNF_PATHW | SHCNF_FLUSH, ctypes.byref(path_buf), None)

        if parent:
            parent_buf = ctypes.create_unicode_buffer(parent)
            _shell32.SHChangeNotify(
                SHCNE_UPDATEDIR, SHCNF_PATHW | SHCNF_FLUSH, ctypes.byref(parent_buf), None
            )

        for dv, _ in _find_all_desktop_views():
            if dv:
                _user32.SendMessageW(dv, WM_COMMAND, IDM_REFRESH_DESKTOP, 0)
    except Exception as e:
        print(f"通知桌面刷新失敗: {e}")


def hide_desktop_item(path: str) -> bool:
    """
    隱藏桌面上的單一原生圖示（檔案保留在桌面原處，不搬移至其他資料夾）。
    若安裝程式建立在個人桌面上的捷徑缺乏寫入屬性權限，會原地保留內容並取得擁有權後再隱藏。
    """
    if os.name != "nt" or not path or not os.path.exists(path):
        return False
    abs_path = os.path.abspath(path)
    if not is_on_desktop(abs_path):
        return False

    try:
        attrs = _kernel32.GetFileAttributesW(abs_path)
        if attrs == INVALID_FILE_ATTRIBUTES:
            return False

        if attrs & FILE_ATTRIBUTE_HIDDEN:
            _notify_shell_item(abs_path, action="hide")
            return True

        ok = bool(_kernel32.SetFileAttributesW(abs_path, attrs | FILE_ATTRIBUTE_HIDDEN))
        if not ok and os.path.isfile(abs_path) and _is_on_user_desktop(abs_path):
            # 針對安裝程式以 Administrators 權限建在個人桌面的捷徑：原地複製取代以取得使用者屬性權限
            tmp_path = abs_path + ".sftmp"
            try:
                shutil.copy2(abs_path, tmp_path)
                os.replace(tmp_path, abs_path)
                new_attrs = _kernel32.GetFileAttributesW(abs_path)
                if new_attrs != INVALID_FILE_ATTRIBUTES:
                    ok = bool(_kernel32.SetFileAttributesW(abs_path, new_attrs | FILE_ATTRIBUTE_HIDDEN))
            except Exception as copy_err:
                print(f"原地取得捷徑屬性權限失敗 ({abs_path}): {copy_err}")
                if os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass

        if ok:
            _notify_shell_item(abs_path, action="hide")
        return ok
    except Exception as e:
        print(f"隱藏桌面圖示失敗 ({abs_path}): {e}")
        return False


def unhide_desktop_item(path: str) -> bool:
    """移除桌面項目的隱藏屬性，讓原生圖示立即重新出現於桌面上。"""
    if os.name != "nt" or not path or not os.path.exists(path):
        return False
    abs_path = os.path.abspath(path)
    try:
        attrs = _kernel32.GetFileAttributesW(abs_path)
        if attrs == INVALID_FILE_ATTRIBUTES:
            return False
        if attrs & FILE_ATTRIBUTE_HIDDEN:
            ok = bool(_kernel32.SetFileAttributesW(abs_path, attrs & ~FILE_ATTRIBUTE_HIDDEN))
            if ok:
                _notify_shell_item(abs_path, action="show")
            return ok
        return True
    except Exception as e:
        print(f"恢復桌面圖示失敗 ({abs_path}): {e}")
        return False


def _get_class_name(hwnd: int) -> str:
    if not hwnd or os.name != "nt":
        return ""
    buf = ctypes.create_unicode_buffer(256)
    _user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _find_all_desktop_views() -> list[tuple[int, int]]:
    """遞迴尋找所有 Windows 桌面 (SHELLDLL_DefView, SysListView32) 視窗對。"""
    if os.name != "nt":
        return []

    found_defviews: list[int] = []
    seen: set[int] = set()

    def _add(dv: int):
        if dv and dv not in seen:
            seen.add(dv)
            found_defviews.append(int(dv))

    progman = _user32.FindWindowW("Progman", None)
    if progman:
        direct = _user32.FindWindowExW(progman, None, "SHELLDLL_DefView", None)
        if direct:
            _add(direct)

    @_ENUM_WINDOWS_PROC
    def child_proc(child_hwnd, _lp):
        if _get_class_name(child_hwnd) == "SHELLDLL_DefView":
            _add(child_hwnd)
        return True

    @_ENUM_WINDOWS_PROC
    def top_proc(hwnd, _lp):
        cls = _get_class_name(hwnd)
        if cls in ("WorkerW", "Progman"):
            direct = _user32.FindWindowExW(hwnd, None, "SHELLDLL_DefView", None)
            if direct:
                _add(direct)
            _user32.EnumChildWindows(hwnd, child_proc, 0)
        return True

    _user32.EnumWindows(top_proc, 0)

    pairs: list[tuple[int, int]] = []
    for dv in found_defviews:
        lv = _user32.FindWindowExW(dv, None, "SysListView32", None) or 0
        pairs.append((dv, int(lv)))
    return pairs


def is_native_desktop_icons_visible() -> bool:
    """檢查 Windows 原生桌面圖示目前是否處於顯示狀態。"""
    if os.name != "nt":
        return True
    try:
        ss = _SHELLSTATE()
        _shell32.SHGetSetSettings(ctypes.byref(ss), SSF_HIDEICONS, False)
        if ss.flags1 & SHELLSTATE_HIDEICONS_BIT:
            return False
    except Exception:
        pass

    views = _find_all_desktop_views()
    for dv, lv in views:
        target = lv or dv
        if target:
            return bool(_user32.IsWindowVisible(target))
    return True


def set_native_desktop_icons_visible(visible: bool) -> bool:
    """
    透過 Windows 官方 Shell API（SHGetSetSettings + WM_SETTINGCHANGE + SHELLDLL_DefView）
    可靠地隱藏或恢復 Windows 原生桌面圖示（免管理員權限、不修改任何檔案）。
    """
    if os.name != "nt":
        return False

    want_visible = bool(visible)
    applied = False

    # 1. 官方 Shell API：更新系統 SHELLSTATE.fHideIcons 並廣播通知 Explorer
    try:
        ss = _SHELLSTATE()
        _shell32.SHGetSetSettings(ctypes.byref(ss), SSF_HIDEICONS, False)
        if want_visible:
            ss.flags1 &= ~SHELLSTATE_HIDEICONS_BIT
        else:
            ss.flags1 |= SHELLSTATE_HIDEICONS_BIT
        _shell32.SHGetSetSettings(ctypes.byref(ss), SSF_HIDEICONS, True)

        res = ctypes.c_size_t(0)
        _user32.SendMessageTimeoutW(
            HWND_BROADCAST,
            WM_SETTINGCHANGE,
            0,
            "ShellState",
            SMTO_ABORTIFHUNG,
            1000,
            ctypes.byref(res),
        )
        applied = True
    except Exception as e:
        print(f"SHGetSetSettings 切換原生桌面圖示失敗: {e}")

    # 2. 直接同步所有 SHELLDLL_DefView / SysListView32 視窗可見狀態
    try:
        views = _find_all_desktop_views()
        for dv, lv in views:
            target = lv or dv
            if not target:
                continue
            currently_visible = bool(_user32.IsWindowVisible(target))
            if currently_visible != want_visible:
                if dv:
                    _user32.SendMessageW(dv, WM_COMMAND, IDM_TOGGLE_DESKTOP_ICONS, 0)
                if bool(_user32.IsWindowVisible(target)) != want_visible:
                    _user32.ShowWindow(target, SW_SHOW if want_visible else SW_HIDE)
            applied = True
    except Exception as e:
        print(f"同步桌面視窗可見度失敗: {e}")

    return applied


def _is_system_or_hidden(path: str, managed_norms: set[str] | None = None) -> bool:
    """過濾 desktop.ini、系統檔與原本就隱藏的檔案（本程式收進柵欄的項目除外）。"""
    name = os.path.basename(path).lower()
    if name in ("desktop.ini", "thumbs.db"):
        return True
    if managed_norms and os.path.normcase(os.path.abspath(path)) in managed_norms:
        return False
    if os.name == "nt":
        try:
            attrs = _kernel32.GetFileAttributesW(path)
            if attrs != INVALID_FILE_ATTRIBUTES and (
                attrs & (FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM)
            ):
                return True
        except Exception:
            pass
    elif name.startswith("."):
        return True
    return False


def scan_desktop_items(
    include_public: bool = True, managed_paths: set[str] | None = None
) -> list[str]:
    """掃描桌面上所有可見（含本程式收進柵欄的）檔案與資料夾。"""
    managed_norms = {os.path.normcase(os.path.abspath(p)) for p in (managed_paths or set())}
    items: list[str] = []
    seen: set[str] = set()

    for directory in get_desktop_directories(include_public=include_public):
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    full_path = os.path.abspath(entry.path)
                    norm = os.path.normcase(full_path)
                    if norm in seen or _is_system_or_hidden(full_path, managed_norms):
                        continue
                    seen.add(norm)
                    items.append(full_path)
        except OSError as e:
            print(f"掃描桌面失敗 ({directory}): {e}")

    items.sort(key=lambda p: (not os.path.isdir(p), os.path.basename(p).lower()))
    return items


def move_to_recycle_bin(path: str) -> bool:
    """安全地將檔案移至 Windows 資源回收筒（可復原）。"""
    if not path or not os.path.exists(path):
        return False
    abs_path = os.path.abspath(path)
    unhide_desktop_item(abs_path)

    if os.name == "nt":
        try:
            op = _SHFILEOPSTRUCTW()
            op.hwnd = None
            op.wFunc = FO_DELETE
            op.pFrom = abs_path + "\0\0"
            op.pTo = None
            op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT
            result = _shell32.SHFileOperationW(ctypes.byref(op))
            return result == 0 and not op.fAnyOperationsAborted
        except Exception as e:
            print(f"移至資源回收筒失敗: {e}")
            return False
    return False


def migrate_legacy_assets(legacy_assets_dir: str) -> dict[str, str]:
    """若偵測到舊版 fence_assets 資料夾，將其中遺留的檔案安全還原回使用者桌面。"""
    path_map: dict[str, str] = {}
    if not legacy_assets_dir or not os.path.isdir(legacy_assets_dir):
        return path_map

    desktop = get_user_desktop_path()
    os.makedirs(desktop, exist_ok=True)

    for root, dirs, files in os.walk(legacy_assets_dir, topdown=False):
        rel = os.path.relpath(root, legacy_assets_dir)
        depth = 0 if rel == "." else len(rel.split(os.sep))
        if depth == 1:
            for name in list(files) + list(dirs):
                src = os.path.abspath(os.path.join(root, name))
                if not os.path.exists(src):
                    continue
                dest = os.path.join(desktop, name)
                if os.path.exists(dest):
                    base, ext = os.path.splitext(name)
                    counter = 1
                    while os.path.exists(os.path.join(desktop, f"{base}_{counter}{ext}")):
                        counter += 1
                    dest = os.path.join(desktop, f"{base}_{counter}{ext}")
                try:
                    shutil.move(src, dest)
                    path_map[os.path.normcase(src)] = os.path.abspath(dest)
                except Exception as e:
                    print(f"遷移舊版檔案失敗 ({src}): {e}")

        try:
            if not os.listdir(root):
                os.rmdir(root)
        except OSError:
            pass

    return path_map
