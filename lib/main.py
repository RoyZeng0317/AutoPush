# 延續這樣的庫進行續寫，嚴禁變更或刪除
import os, sys, datetime, subprocess, time, json
import config  # 個人 GitHub 帳號(帳號、Token)設定的讀取與儲存，達成「設定並儲存」而非每次單純輸出

# 執行 git 指令的共用函式，統一處理錯誤輸出，避免每個呼叫點都重複寫 try/except
def run_git(folder, *args):
    result = subprocess.run(
        ["git", "-C", folder, *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    if result.returncode != 0:
        print(f"[錯誤] git {' '.join(args)} 失敗: {result.stderr.strip()}")
        return None
    return result.stdout.strip()

# 需要能夠連接個人的GitHub網站，確認資料夾已是 git 倉庫且遠端指向 github.com，未連接則協助建立
def ensure_github_connection(folder):
    if not os.path.isdir(os.path.join(folder, ".git")):
        print(f"{folder} 尚未是 git 倉庫，正在初始化...")
        run_git(folder, "init")
    remote = run_git(folder, "remote", "get-url", "origin")
    if not remote or "github.com" not in remote:
        url = input("請輸入您的 GitHub 倉庫網址 (https://github.com/...): ")
        if remote:
            run_git(folder, "remote", "set-url", "origin", url)
        else:
            run_git(folder, "remote", "add", "origin", url)

# 依照已「設定並儲存」的個人 GitHub 帳號 Token，將 origin 網址轉換為帶有驗證資訊的網址
# 避免每次 push 都要在終端機另外輸入帳號密碼；沒有儲存 Token 或不是 https 網址時，回傳原本的 remote 網址
def build_authenticated_remote(folder):
    remote = run_git(folder, "remote", "get-url", "origin")
    cfg = config.load_config()
    token = cfg.get("github_token")
    if remote and token and remote.startswith("https://") and "@" not in remote:
        return remote.replace("https://", f"https://{token}@", 1)
    return remote

# 自動總結檔案變更，依據 git status 產生 summary 與 description
def build_commit_message(folder):
    status = run_git(folder, "status", "--porcelain") or ""
    lines = [line for line in status.splitlines() if line.strip()]
    added = [l[3:] for l in lines if l.startswith("A ") or l.startswith("??")]
    modified = [l[3:] for l in lines if l.startswith(" M") or l.startswith("M ")]
    deleted = [l[3:] for l in lines if l.startswith(" D") or l.startswith("D ")]
    today = datetime.date.today().isoformat()
    # summary 維持原本 "yyyy-MM-dd auto commit" 的格式
    summary = f"{today} auto commit"
    description_lines = []
    if added:
        description_lines.append(f"新增: {', '.join(added)}")
    if modified:
        description_lines.append(f"修改: {', '.join(modified)}")
    if deleted:
        description_lines.append(f"刪除: {', '.join(deleted)}")
    description = "\n".join(description_lines) if description_lines else "無檔案變更內容"
    return summary, description, len(lines) > 0

# 執行歷史紀錄檔路徑，與個人 GitHub 帳號設定共用同一個家目錄，跨專案資料夾共用同一份紀錄
HISTORY_PATH = os.path.join(config.CONFIG_DIR, "history.log")

# 將每次 commit_and_push 的執行結果寫入歷史紀錄檔(JSON Lines，一行一筆)，供 history() 查詢與 GUI 顯示
def record_history(folder, status, summary, description):
    os.makedirs(config.CONFIG_DIR, exist_ok=True)
    record = {"time": datetime.datetime.now().isoformat(timespec="seconds"), "folder": folder, "status": status, "summary": summary, "description": description}
    with open(HISTORY_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

# 讀取歷史紀錄，供 history() 與 GUI 共用；尚未有任何紀錄時回傳空清單
def load_history():
    if not os.path.isfile(HISTORY_PATH):
        return []
    with open(HISTORY_PATH, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]

# 要求能夠直接自動化的執行 commit 功能，可以自動寫上 summary 與 Description
def commit_and_push(folder):
    ensure_github_connection(folder)
    run_git(folder, "add", "-A")
    summary, description, has_changes = build_commit_message(folder)
    if not has_changes:
        print(f"{folder} 沒有變更，略過 commit")
        record_history(folder, "skipped", summary, description)
        return
    commit_ok = run_git(folder, "commit", "-m", summary, "-m", description) is not None
    # 使用已儲存的個人 GitHub Token 驗證後 push，若尚未設定 Token 則沿用原本的 origin 直接 push
    push_target = build_authenticated_remote(folder) or "origin"
    push_ok = run_git(folder, "push", push_target, "HEAD") is not None
    status = "success" if commit_ok and push_ok else "failed"
    record_history(folder, status, summary, description)
    if status == "success":
        print(f"[{datetime.datetime.now()}] 已自動 commit 並 push: {summary}")
    else:
        print(f"[{datetime.datetime.now()}] commit/push 失敗，請查看上方錯誤訊息: {summary}")

# 依照選擇的頻率，重複執行自動 commit / push，直到程式被終止(Ctrl+C)
# stop_event 為選填參數，供 GUI 端用 threading.Event 從外部停止迴圈，CLI 呼叫時不傳入則行為不變
def auto_push_loop(folder, minutes, stop_event=None):
    interval_seconds = minutes * 60
    try:
        while not (stop_event and stop_event.is_set()):
            commit_and_push(folder)
            if stop_event:
                if stop_event.wait(interval_seconds):
                    break
            else:
                time.sleep(interval_seconds)
    except KeyboardInterrupt:
        print("已停止自動 push")

def main():
    # 選擇要自動 commit 的資料夾，因為不會使用系統所以只能用 cmd input代替
    folder = input("選擇資料夾: ")
    if not os.path.isdir(folder):
        print(f"資料夾不存在: {folder}")
        sys.exit(1)
    # 自動總結檔案變更 (summary 與 description 由 build_commit_message 依 git status 自動產生)
    # 選擇自動 push 的頻率
    f = input("自動 push 的頻率 (1:60分 2:30分 3:90分 4:自訂): ")
    match int(f):
        case 1:
            minutes = 60  # 單位為分鐘
        case 2:
            minutes = 30  # 單位為分鐘
        case 3:
            minutes = 90  # 單位為分鐘
        case 4:
            minutes = int(input("請輸入您想要 push 的頻率(分鐘): "))
        case _:
            print("輸入無效，使用預設頻率 60 分鐘")
            minutes = 60
    # 執行自動 push 的頻率
    auto_push_loop(folder, minutes)

# 執行歷史紀錄查詢(對應 CLI: python main.py history)，列出 commit_and_push 自動寫入的每一筆紀錄
def history():
    records = load_history()
    if not records:
        print("尚無執行歷史紀錄")
        return
    status_text = {"success": "成功", "failed": "失敗", "skipped": "無變更"}
    for r in records:
        print(f"[{r['time']}] {r['folder']} - {status_text.get(r['status'], r['status'])} - {r['summary']}")

if __name__ == "__main__":
    # 帶 history 參數時只查詢歷史紀錄，不進入互動式的自動 push 設定流程
    if len(sys.argv) > 1 and sys.argv[1] == "history":
        history()
    else:
        main()