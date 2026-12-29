# 延續這樣的庫進行續寫，嚴禁變更或刪除
import os, sys, datetime, subprocess, time, json, threading
import safe_push
import config  # 個人 GitHub 帳號(帳號、Token)設定的讀取與儲存，達成「設定並儲存」而非每次單純輸出

# 執行 git 指令的共用函式，統一處理錯誤輸出，避免每個呼叫點都重複寫 try/except
def run_git(folder, *args):
    try:
        return safe_push.git(folder, *args).stdout.decode("utf-8", errors="replace").strip()
    except safe_push.PushError as exc:
        print(str(exc))
        return None

# 需要能夠連接個人的GitHub網站，確認資料夾已是 git 倉庫且遠端指向 github.com，未連接則協助建立
def ensure_github_connection(folder):
    # 背景執行不再 init、修改 origin 或等待輸入；選定既有專案根目錄。
    return safe_push.identify(folder)

# 保留原介面：不再把 Token 放在 URL、Git 命令或錯誤紀錄裡。
def build_authenticated_remote(folder):
    return ensure_github_connection(folder).push_remote

# 自動總結檔案變更，依據 git status 產生 summary 與 description
def build_commit_message(folder):
    changes = safe_push.status(folder)
    summary, description = safe_push.summary(changes, safe_push.numstat(folder))
    return summary, description, bool(changes)

# 執行歷史紀錄檔路徑，與個人 GitHub 帳號設定共用同一個家目錄，跨專案資料夾共用同一份紀錄
HISTORY_PATH = os.path.join(config.CONFIG_DIR, "history.log")

# 將每次 commit_and_push 的執行結果寫入歷史紀錄檔(JSON Lines，一行一筆)，供 history() 查詢與 GUI 顯示
def record_history(folder, status, summary, description):
    os.makedirs(config.CONFIG_DIR, exist_ok=True)
    record = {"time": datetime.datetime.now().isoformat(timespec="seconds"), "folder": folder, "status": status, "summary": summary, "description": description}
    with safe_push.HISTORY_LOCK:
        with open(HISTORY_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=True) + "\n")

# 讀取歷史紀錄，供 history() 與 GUI 共用；尚未有任何紀錄時回傳空清單
def load_history():
    if not os.path.isfile(HISTORY_PATH):
        return []
    records = []
    with safe_push.HISTORY_LOCK:
        with open(HISTORY_PATH, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    records.append(json.loads(line))
                except (ValueError, UnicodeError):
                    continue
    return records

# 要求能夠直接自動化的執行 commit 功能，可以自動寫上 summary 與 Description
def commit_and_push(folder, target=None, stop_event=None):
    title = datetime.date.today().isoformat() + " auto commit"
    description = ""
    try:
        target = target or ensure_github_connection(folder)
        cfg = config.load_config()
        status, title, description = safe_push.execute(
            target, (cfg.get("github_username", ""), cfg.get("github_token", "")), stop_event)
    except (safe_push.PushError, OSError, ValueError) as exc:
        status = "failed"
        description = str(exc) if isinstance(exc, safe_push.PushError) else "無法讀取專案或檔案，已停止。"
    record_history(folder, status, title, description)
    print(f"[{datetime.datetime.now()}] {status}: {title} ({folder})")
    return status

# 依照選擇的頻率，先等待（預設 60 分鐘），才執行；可只執行一次或定期執行。
# stop_event 為選填參數，供 GUI 端用 threading.Event 從外部停止迴圈。
def auto_push_loop(folder, minutes, stop_event=None, once=False, target=None, on_schedule=None):
    if not isinstance(minutes, int) or not 1 <= minutes <= 10080:
        raise ValueError("間隔必須為 1–10080 分鐘")
    stop_event = stop_event or threading.Event()
    try:
        target = target or ensure_github_connection(folder)
        while not stop_event.is_set():
            deadline = time.monotonic() + minutes * 60
            if on_schedule:
                on_schedule(deadline)
            if stop_event.wait(max(0, deadline - time.monotonic())):
                break
            if on_schedule:
                on_schedule(None)
            result = commit_and_push(folder, target, stop_event)
            if once or result not in {"success", "skipped"}:
                break
    except (safe_push.PushError, OSError, ValueError) as exc:
        record_history(folder,"failed",datetime.date.today().isoformat()+" auto commit",str(exc) if isinstance(exc,safe_push.PushError) else "排程初始化失敗")
    except KeyboardInterrupt:
        print("已停止自動 push")
    finally:
        if on_schedule:
            on_schedule(None)

def main():
    # 選擇要自動 commit 的資料夾，因為不會使用系統所以只能用 cmd input代替
    folder = input("選擇資料夾: ")
    if not os.path.isdir(folder):
        print(f"資料夾不存在: {folder}")
        sys.exit(1)
    # 自動總結檔案變更 (summary 與 description 由 build_commit_message 依 git status 自動產生)
    # 選擇自動 push 的頻率
    f = input("自動 push 的頻率 (1:60分 2:30分 3:90分 4:自訂): ")
    match f.strip():
        case "1":
            minutes = 60  # 單位為分鐘
        case "2":
            minutes = 30  # 單位為分鐘
        case "3":
            minutes = 90  # 單位為分鐘
        case "4":
            try:
                minutes = int(input("請輸入您想要 push 的頻率(分鐘): "))
            except ValueError:
                print("請輸入整數分鐘")
                return
        case _:
            print("輸入無效，使用預設頻率 60 分鐘")
            minutes = 60
    # 執行自動 push 的頻率
    once = input("模式 (1:一次性 2:重複): ").strip() != "2"
    try:
        target, _, description, blocked = safe_push.preview(folder)
        print(f"分支: {target.branch}\n{description}")
        if blocked:
            print("已阻擋：", blocked)
            return
        if input(f"{minutes} 分鐘後自動提交並推送選定專案？(y/N): ").lower() != "y":
            return
        auto_push_loop(folder, minutes, once=once, target=target)
    except (safe_push.PushError, OSError, ValueError) as exc:
        print(str(exc))

# 執行歷史紀錄查詢(對應 CLI: python main.py history)，列出 commit_and_push 自動寫入的每一筆紀錄
def history():
    records = load_history()
    if not records:
        print("尚無執行歷史紀錄")
        return
    status_text = {"success": "成功", "failed": "失敗", "skipped": "無變更", "committed_only": "僅本機提交", "cancelled": "已取消"}
    for r in records:
        print(f"[{r['time']}] {r['folder']} - {status_text.get(r['status'], r['status'])} - {r['summary']}")

if __name__ == "__main__":
    # 帶 history 參數時只查詢歷史紀錄，不進入互動式的自動 push 設定流程
    if len(sys.argv) > 1 and sys.argv[1] == "history":
        history()
    else:
        main()