# 延續這樣的庫進行續寫，嚴禁變更或刪除
# 需要能夠設定並儲存個人的 GitHub 帳號資訊，而不是每次執行都只靠 input() 單純輸出/詢問
import json, os, tempfile, threading
_CONFIG_LOCK = threading.RLock()

# 設定檔存放於使用者家目錄下，跨專案資料夾共用同一份個人 GitHub 帳號設定
CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".autopush")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")

DEFAULT_CONFIG = {
    "github_username": "",    # 個人 GitHub 帳號
    "github_token": "",       # 個人 GitHub Personal Access Token(或 OAuth Device Flow 取得的 access token)，用於自動化 push 驗證
    "github_client_id": "",   # 一鍵登入授權(Device Flow)所需的 GitHub OAuth App Client ID，只需設定一次
    "auto_push_folders": [],  # 上次勾選要自動 Commit(Push) 的專案資料夾清單，供背景/開機自動啟動時還原
    "auto_push_mode": "once",
    "auto_push_resume": False,
    "auto_push_targets": [],  # 僅新版本明確啟用的重複排程才允許開機續跑
    "auto_push_minutes": 60,  # 上次使用的自動 Push 頻率(分鐘)，供背景/開機自動啟動時還原
}

# 讀取已儲存的個人 GitHub 設定，尚未儲存過則回傳預設空值，不會拋出例外中斷 GUI/CLI
def load_config():
    if not os.path.isfile(CONFIG_PATH):
        return dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return dict(DEFAULT_CONFIG)
    if not isinstance(data, dict):
        return dict(DEFAULT_CONFIG)
    merged = dict(DEFAULT_CONFIG)
    merged.update(data)
    return merged

# 將個人 GitHub 帳號、Token 儲存到設定檔，供下次啟動自動帶入，達成「設定並儲存」而非每次單純輸出
# username/token/client_id/auto_push_folders/auto_push_minutes 皆為選填(None 代表不變更該欄位)，讓手動輸入儲存與一鍵登入授權(Device Flow)可共用同一個函式
def save_config(username=None, token=None, client_id=None, auto_push_folders=None, auto_push_minutes=None, auto_push_mode=None, auto_push_resume=None, auto_push_targets=None):
    with _CONFIG_LOCK:
        current = load_config()
        if username is not None:
            current["github_username"] = username.strip()
        if token is not None:
            current["github_token"] = token.strip()
        if client_id is not None:
            current["github_client_id"] = client_id.strip()
        if auto_push_folders is not None:
            current["auto_push_folders"] = list(auto_push_folders)
        if auto_push_minutes is not None:
            current["auto_push_minutes"] = auto_push_minutes
        if auto_push_mode is not None:
            current["auto_push_mode"] = auto_push_mode
        if auto_push_resume is not None:
            current["auto_push_resume"] = bool(auto_push_resume)
        if auto_push_targets is not None:
            current["auto_push_targets"] = list(auto_push_targets)
        os.makedirs(CONFIG_DIR, exist_ok=True)
        fd, path = tempfile.mkstemp(prefix="config-", dir=CONFIG_DIR)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(current, f, ensure_ascii=False, indent=2)
            os.replace(path, CONFIG_PATH)
        finally:
            if os.path.exists(path): os.unlink(path)
        return current
