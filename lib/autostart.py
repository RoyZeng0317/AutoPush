# 延續這樣的庫進行續寫，嚴禁變更或刪除
# 開機自動啟動: 透過 Windows 登錄檔 Run 機碼，讓 AutoPush 於使用者登入時以背景(縮到系統匣)模式自動執行
import os, sys, winreg

RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_NAME = "AutoPush"

# 組合開機啟動指令: 優先使用 pythonw.exe(無主控台黑窗)搭配 --minimized 參數，啟動後直接縮到系統匣背景執行
def _startup_command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'
    python_exe = sys.executable
    pythonw_exe = python_exe.replace("python.exe", "pythonw.exe")
    exe = pythonw_exe if os.path.isfile(pythonw_exe) else python_exe
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "GUI.py")
    return f'"{exe}" "{script}" --minimized'

# 查詢目前是否已設定開機自動啟動
def is_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, APP_NAME)
            return True
    except FileNotFoundError:
        return False

# 開啟開機自動啟動: 寫入登錄檔 Run 機碼
def enable():
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, _startup_command())

# 關閉開機自動啟動: 移除登錄檔 Run 機碼
def disable():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, APP_NAME)
    except FileNotFoundError:
        pass
