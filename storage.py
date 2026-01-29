import json
import os
import shutil

CONFIG_FILE = "config.json"
ASSETS_DIR = "fence_assets"

def save_fences(fences_data):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(fences_data, f, indent=4, ensure_ascii=False)
    except Exception as e:
        print(f"Error saving config: {e}")

def load_fences():
    if not os.path.exists(CONFIG_FILE):
        return []
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading config: {e}")
        return []

def get_desktop_path():
    return os.path.join(os.path.expanduser("~"), "Desktop")

def ensure_資産_dir(fence_id):
    path = os.path.join(ASSETS_DIR, fence_id)
    if not os.path.exists(path):
        os.makedirs(path, exist_ok=True)
    return path

def move_to_fence(source_path, fence_id):
    if not os.path.exists(source_path):
        return source_path
        
    fence_dir = ensure_資産_dir(fence_id)
    filename = os.path.basename(source_path)
    dest_path = os.path.join(fence_dir, filename)
    
    # If file with same name exists, handle it (e.g., versioning or skip)
    if os.path.exists(dest_path) and os.path.abspath(source_path) != os.path.abspath(dest_path):
        base, ext = os.path.splitext(filename)
        counter = 1
        while os.path.exists(os.path.join(fence_dir, f"{base}_{counter}{ext}")):
            counter += 1
        dest_path = os.path.join(fence_dir, f"{base}_{counter}{ext}")

    try:
        if os.path.abspath(source_path) != os.path.abspath(dest_path):
            shutil.move(source_path, dest_path)
        return os.path.abspath(dest_path)
    except Exception as e:
        print(f"Error moving file to fence: {e}")
        return source_path

def restore_from_fence(path):
    if not os.path.exists(path):
        return path
        
    desktop = get_desktop_path()
    filename = os.path.basename(path)
    dest_path = os.path.join(desktop, filename)
    
    if os.path.exists(dest_path):
        base, ext = os.path.splitext(filename)
        counter = 1
        while os.path.exists(os.path.join(desktop, f"{base}_{counter}{ext}")):
            counter += 1
        dest_path = os.path.join(desktop, f"{base}_{counter}{ext}")
        
    try:
        shutil.move(path, dest_path)
        return dest_path
    except Exception as e:
        print(f"Error restoring file from fence: {e}")
        return path

def set_autostart(enabled):
    import sys
    import winreg
    
    app_name = "ScreenFence"
    # Get the actual path of the executable or script
    if getattr(sys, 'frozen', False):
        app_path = sys.executable
    else:
        app_path = os.path.abspath(sys.argv[0])
        
    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE)
        if enabled:
            winreg.SetValueEx(key, app_name, 0, winreg.REG_SZ, f'"{app_path}"')
        else:
            try:
                winreg.DeleteValue(key, app_name)
            except FileNotFoundError:
                pass
        winreg.CloseKey(key)
        return True
    except Exception as e:
        print(f"Registry error: {e}")
        return False

def is_autostart_enabled():
    import winreg
    app_name = "ScreenFence"
    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_READ)
        try:
            winreg.QueryValueEx(key, app_name)
            enabled = True
        except FileNotFoundError:
            enabled = False
        winreg.CloseKey(key)
        return enabled
    except Exception as e:
        print(f"Registry read error: {e}")
        return False
