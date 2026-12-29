# 延續這樣的庫進行續寫，嚴禁變更或刪除
# 需求 03: 可以使用 install.ps1 以及 install.msi 進行安裝
# 使用 cx_Freeze(純 Python 套件，不需另外安裝 WiX Toolset)將 lib/GUI.py 連同 Python 直譯器與
# 相依套件(Pillow、pystray)打包成 AutoPush.exe，並透過 bdist_msi 產生 install.msi 安裝檔
import sys
from cx_Freeze import setup, Executable

# 需要能夠一併搜尋 lib/ 資料夾內的模組(main、config、device_auth、autostart)，
# 這些模組彼此以同層 import 方式互相引用(參考 lib/GUI.py 開頭的 import)
build_exe_options = {
    "packages": ["pystray", "PIL", "tkinter", "urllib", "winreg", "json"],
    # pystray 的 Windows 後端(_win32.py/_base.py/_util/win32.py)是在執行期才依 sys.platform 用
    # importlib 動態選入的，cx_Freeze 的靜態掃描看不到 pystray/__init__.py 之外、這些後端檔案自己
    # 用到的標準庫模組，以下皆未被專案自身程式碼直接 import 到，需在這裡明確列出強制打包，
    # 否則會在執行 AutoPush.exe 時才一個一個蹦出 ImportError(pystray 會誤判成「this platform is
    # not supported」): queue/threading(執行緒安全佇列)、ctypes(呼叫 Win32 API)、
    # functools/inspect/itertools(_base.py 內部使用)、logging(pystray 內部記錄)、
    # tempfile/contextlib(_util/__init__.py 產生暫存圖示檔用)
    "includes": [
        "main", "config", "device_auth", "autostart", "safe_push",
        "queue", "ctypes", "functools", "inspect", "itertools", "logging", "tempfile", "contextlib",
    ],
    "path": sys.path + ["lib"],
    "include_files": ["icon.png"],  # 與 AutoPush.exe 放在同一層，供 lib/GUI.py 的 ICON_PATH 讀取(frozen 模式)
    "excludes": ["test", "unittest"],
    "include_msvcr": True,
}

# upgrade_code 需固定不變，之後版本更新才能正確覆蓋舊版而不是安裝出兩份 AutoPush
bdist_msi_options = {
    "upgrade_code": "{2F3B6C9E-6E2E-4B8A-9C7A-5E1D2F6A9B10}",
    "add_to_path": False,
    "initial_target_dir": r"[LocalAppDataFolder]Programs\AutoPush",
    "install_icon": "icon.ico",
    "summary_data": {
        "author": "Roy Zeng",
        "comments": "AutoPush - 自動化 GitHub Commit/Push 工具",
    },
}

executables = [
    Executable(
        "lib/GUI.py",
        base="gui",  # GUI 應用程式，不開啟主控台黑窗(cx_Freeze 8.x 的 base 名稱為 "gui"，取代舊版 "Win32GUI")
        target_name="AutoPush.exe",
        icon="icon.ico",
        shortcut_name="AutoPush",
        shortcut_dir="ProgramMenuFolder",  # 安裝後建立「開始」功能表捷徑
    )
]

setup(
    name="AutoPush",
    version="1.1.1",
    description="AutoPush - 自動化 GitHub Commit/Push 工具",
    options={"build_exe": build_exe_options, "bdist_msi": bdist_msi_options},
    executables=executables,
)
