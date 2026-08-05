# 延續這樣的庫進行續寫，嚴禁變更或刪除
import tkinter as tk, os, sys, main, threading, config, webbrowser, device_auth # 需要能夠設定並儲存個人的 GitHub 帳號資訊，而不是只是單純輸出；device_auth 提供一鍵登入授權連線(OAuth Device Flow)
from tkinter import filedialog, messagebox, ttk
import autostart  # 開機自動啟動(登錄檔 Run 機碼)，讓 AutoPush 能在背景模式下運作
import pystray  # 系統匣圖示，讓 AutoPush 關閉視窗後仍可在背景繼續自動 Push
from PIL import Image, ImageDraw, ImageTk  # 產生系統匣圖示用

# icon.png 位於專案根目錄(lib 資料夾的上一層)，視窗圖示與系統匣圖示共用同一張圖
# 透過 cx_Freeze(setup.py) 打包成 install.msi 後 sys.frozen 會是 True，icon.png 改成與 .exe 放在同一層(見 setup.py 的 include_files)
if getattr(sys, "frozen", False):
    _BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    _BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICON_PATH = os.path.join(_BASE_DIR, "icon.png")

# 資料夾要求預設可以選擇: 文件、圖片、影片等使用者常用資料夾，不需每次手動瀏覽
DEFAULT_FOLDERS = {
    "文件": os.path.join(os.path.expanduser("~"), "Documents"),
    "圖片": os.path.join(os.path.expanduser("~"), "Pictures"),
    "影片": os.path.join(os.path.expanduser("~"), "Videos"),
    "下載": os.path.join(os.path.expanduser("~"), "Downloads"),
    "桌面": os.path.join(os.path.expanduser("~"), "Desktop"),
    "音樂": os.path.join(os.path.expanduser("~"), "Music"),
}

# GUI 介面要能夠直觀的控制自動 Commit(Push) 頻率以及勾選需要自動 Commit(Push) 的專案資料夾
class AutoPushGUI:
    def __init__(self, win):
        self.win = win
        self.win.title("AutoPush")
        self._icon_image = ImageTk.PhotoImage(Image.open(ICON_PATH))  # 需保留參照，否則會被垃圾回收導致視窗圖示消失
        self.win.iconphoto(True, self._icon_image)
        self.folder_vars = {}      # {資料夾路徑: tk.BooleanVar}
        self.running_threads = {}  # {資料夾路徑: (Thread, threading.Event)}
        self.tray_icon = None      # 系統匣圖示，關閉視窗改為縮到系統匣時才會建立

        # 需要能夠設定並儲存個人的 GitHub 帳號(帳號、Personal Access Token)，而不是只是單純輸出
        # 啟動時自動帶入已儲存的設定，儲存後寫入 config.json，下次開啟 GUI 不需重新輸入
        github_frame = tk.LabelFrame(win, text="個人 GitHub 帳號設定")
        github_frame.pack(fill="x", padx=10, pady=5)
        saved_config = config.load_config()

        tk.Label(github_frame, text="GitHub 帳號:").grid(row=0, column=0, sticky="e", padx=5, pady=2)
        self.github_username_var = tk.StringVar(value=saved_config.get("github_username", ""))
        tk.Entry(github_frame, textvariable=self.github_username_var, width=30).grid(row=0, column=1, padx=5, pady=2, sticky="w")

        tk.Label(github_frame, text="Personal Access Token:").grid(row=1, column=0, sticky="e", padx=5, pady=2)
        self.github_token_var = tk.StringVar(value=saved_config.get("github_token", ""))
        tk.Entry(github_frame, textvariable=self.github_token_var, width=30, show="*").grid(row=1, column=1, padx=5, pady=2, sticky="w")

        tk.Button(github_frame, text="儲存 GitHub 設定", command=self.save_github_settings).grid(row=0, column=2, rowspan=2, padx=5)

        # 一鍵登入授權連線 GitHub(OAuth Device Flow)，取代每次手動貼上 Personal Access Token；手動輸入欄位仍保留作為備用方式
        tk.Button(github_frame, text="使用 GitHub 登入授權", command=self.start_github_device_login).grid(row=2, column=0, columnspan=3, padx=5, pady=(0, 5), sticky="we")

        # 勾選需要自動 Commit(Push) 的專案資料夾
        folder_frame = tk.LabelFrame(win, text="專案資料夾")
        folder_frame.pack(fill="both", expand=True, padx=10, pady=5)
        self.folder_list_frame = tk.Frame(folder_frame)
        self.folder_list_frame.pack(fill="both", expand=True)

        # 資料夾要求預設可以選擇: 文件、圖片、影片等，透過下拉選單快速新增，不必每次手動瀏覽
        quick_frame = tk.Frame(folder_frame)
        quick_frame.pack(fill="x", pady=5)
        self.default_var = tk.StringVar(value=next(iter(DEFAULT_FOLDERS)))
        ttk.Combobox(
            quick_frame, textvariable=self.default_var,
            values=list(DEFAULT_FOLDERS.keys()), state="readonly", width=10
        ).pack(side="left")
        tk.Button(quick_frame, text="快速新增", command=self.add_default_folder).pack(side="left", padx=5)
        tk.Button(quick_frame, text="瀏覽其他資料夾", command=self.add_folder).pack(side="left")

        # 直觀控制自動 Commit(Push) 頻率
        freq_frame = tk.LabelFrame(win, text="自動 Push 頻率")
        freq_frame.pack(fill="x", padx=10, pady=5)
        self.freq_var = tk.IntVar(value=60)
        tk.Radiobutton(freq_frame, text="60 分鐘", variable=self.freq_var, value=60).pack(side="left")
        tk.Radiobutton(freq_frame, text="30 分鐘", variable=self.freq_var, value=30).pack(side="left")
        tk.Radiobutton(freq_frame, text="90 分鐘", variable=self.freq_var, value=90).pack(side="left")
        tk.Radiobutton(freq_frame, text="自訂", variable=self.freq_var, value=0).pack(side="left")
        self.custom_entry = tk.Entry(freq_frame, width=5)
        self.custom_entry.pack(side="left")
        tk.Label(freq_frame, text="分鐘").pack(side="left")

        # 還原上次勾選的專案資料夾與自動 Push 頻率，讓背景/開機自動啟動時知道要執行什麼
        for folder in saved_config.get("auto_push_folders", []):
            if os.path.isdir(folder):
                self._register_folder(folder)
        saved_minutes = saved_config.get("auto_push_minutes", 60)
        if saved_minutes in (30, 60, 90):
            self.freq_var.set(saved_minutes)
        else:
            self.freq_var.set(0)
            self.custom_entry.insert(0, str(saved_minutes))

        # 背景執行設定: 開機自動啟動(登錄檔 Run 機碼) + 關閉視窗時縮到系統匣，程式持續在背景自動 Push
        tray_frame = tk.LabelFrame(win, text="背景執行")
        tray_frame.pack(fill="x", padx=10, pady=5)
        self.autostart_var = tk.BooleanVar(value=autostart.is_enabled())
        tk.Checkbutton(
            tray_frame, text="開機自動啟動(background)，關閉視窗改為縮到系統匣",
            variable=self.autostart_var, command=self.toggle_autostart,
        ).pack(anchor="w", padx=5, pady=2)

        # 啟動/停止自動 Commit(Push)
        control_frame = tk.Frame(win)
        control_frame.pack(fill="x", padx=10, pady=5)
        tk.Button(control_frame, text="開始自動 Push", command=self.start_auto_push).pack(side="left", padx=5)
        tk.Button(control_frame, text="停止自動 Push", command=self.stop_auto_push).pack(side="left", padx=5)
        tk.Button(control_frame, text="完全結束程式", command=self.quit_app).pack(side="left", padx=5)

        self.status_label = tk.Label(win, text="尚未啟動")
        self.status_label.pack(fill="x", padx=10, pady=5)

        # 執行歷史紀錄：顯示 main.py 的 commit_and_push 自動寫入 history.log 的每次執行結果
        history_frame = tk.LabelFrame(win, text="執行歷史紀錄")
        history_frame.pack(fill="both", expand=True, padx=10, pady=5)
        self.history_listbox = tk.Listbox(history_frame, height=6)
        self.history_listbox.pack(fill="both", expand=True, padx=5, pady=5)
        self.refresh_history()

        # 關閉視窗(右上角 X)時不結束程式，改為縮到系統匣繼續背景自動 Push；要完全結束請按「完全結束程式」或系統匣選單的「結束」
        self.win.protocol("WM_DELETE_WINDOW", self.hide_to_tray)

    # 將目前輸入的個人 GitHub 帳號、Token 儲存到設定檔，達成「設定並儲存」而非只是單純輸出
    def save_github_settings(self):
        username = self.github_username_var.get().strip()
        token = self.github_token_var.get().strip()
        if not username or not token:
            messagebox.showwarning("提示", "請輸入 GitHub 帳號與 Personal Access Token")
            return
        config.save_config(username, token)
        messagebox.showinfo("已儲存", "個人 GitHub 帳號設定已儲存")

    # 一鍵登入授權連線 GitHub(OAuth Device Flow) 的進入點：取得/詢問 Client ID 後，交由背景執行緒完成授權流程避免卡住 GUI
    def start_github_device_login(self):
        cfg = config.load_config()
        client_id = cfg.get("github_client_id") or self._ask_client_id()
        if not client_id:
            return
        client_id = client_id.strip()
        config.save_config(client_id=client_id)
        threading.Thread(target=self._github_device_login_worker, args=(client_id,), daemon=True).start()

    # 彈出詢問 Client ID 的視窗，其中網址以可點擊連結呈現，按下即開啟瀏覽器跳轉到 GitHub OAuth App 建立頁面
    def _ask_client_id(self):
        setup_url = "https://github.com/settings/developers"
        dialog = tk.Toplevel(self.win)
        dialog.title("GitHub OAuth Client ID")
        dialog.transient(self.win)
        dialog.grab_set()
        dialog.resizable(False, False)

        tk.Label(dialog, text="首次使用需先輸入 GitHub OAuth App 的 Client ID").pack(padx=10, pady=(10, 2), anchor="w")

        link_label = tk.Label(dialog, text=setup_url, fg="blue", cursor="hand2")
        link_label.pack(padx=10, pady=(0, 2), anchor="w")
        link_label.bind("<Button-1>", lambda e: webbrowser.open(setup_url))

        tk.Label(dialog, text="(按下上方連結建立 OAuth App 並開啟 Device Flow 後取得)").pack(padx=10, pady=(0, 5), anchor="w")

        entry_var = tk.StringVar()
        entry = tk.Entry(dialog, textvariable=entry_var, width=40)
        entry.pack(padx=10, pady=5, fill="x")
        entry.focus_set()

        result: dict = {"value": None}

        def on_ok(event=None):
            result["value"] = entry_var.get().strip()
            dialog.destroy()

        def on_cancel():
            dialog.destroy()

        button_frame = tk.Frame(dialog)
        button_frame.pack(padx=10, pady=(0, 10), fill="x")
        tk.Button(button_frame, text="確定", command=on_ok).pack(side="right")
        tk.Button(button_frame, text="取消", command=on_cancel).pack(side="right", padx=5)
        entry.bind("<Return>", on_ok)

        dialog.wait_window()
        return result["value"]

    # 背景執行緒: 依序向 GitHub 要求裝置授權碼、開啟瀏覽器讓使用者授權、輪詢直到取得 access token
    def _github_device_login_worker(self, client_id):
        try:
            device = device_auth.request_device_code(client_id)
        except Exception as e:
            self.win.after(0, lambda: messagebox.showerror("錯誤", f"取得授權碼失敗: {e}"))
            return
        verification_uri = device.get("verification_uri")
        user_code = device.get("user_code")
        self.win.after(0, lambda: messagebox.showinfo(
            "GitHub 授權",
            f"請在開啟的瀏覽器頁面輸入驗證碼完成授權:\n{user_code}\n\n(若未自動開啟，請前往 {verification_uri})",
        ))
        webbrowser.open(verification_uri)
        token = device_auth.poll_for_token(
            client_id, device.get("device_code"), device.get("interval", 5), device.get("expires_in", 900)
        )
        if not token:
            self.win.after(0, lambda: messagebox.showerror("錯誤", "授權逾時或被拒絕，請重新點選登入"))
            return
        try:
            username = device_auth.fetch_username(token)
        except Exception:
            username = ""
        config.save_config(username=username, token=token)
        self.win.after(0, lambda: self._apply_github_login_result(username, token))

    # 授權成功後，於 GUI 主執行緒更新帳號/Token 輸入框並提示使用者，維持與手動輸入儲存相同的顯示狀態
    def _apply_github_login_result(self, username, token):
        self.github_username_var.set(username)
        self.github_token_var.set(token)
        messagebox.showinfo("已登入", f"已透過 GitHub 授權登入: {username or '(未知帳號)'}")

    # 將資料夾加入勾選清單，供 add_folder 與 add_default_folder 共用
    def _register_folder(self, folder):
        if not folder or folder in self.folder_vars:
            return
        var = tk.BooleanVar(value=True)
        tk.Checkbutton(self.folder_list_frame, text=folder, variable=var).pack(anchor="w")
        self.folder_vars[folder] = var

    # 手動瀏覽並加入勾選清單
    def add_folder(self):
        folder = filedialog.askdirectory()
        self._register_folder(folder)

    # 資料夾要求預設可以選擇: 文件、圖片、影片等，依下拉選單快速加入勾選清單
    def add_default_folder(self):
        key = self.default_var.get()
        folder = DEFAULT_FOLDERS.get(key)
        if not folder or not os.path.isdir(folder):
            messagebox.showerror("錯誤", f"找不到資料夾: {folder}")
            return
        self._register_folder(folder)

    # 讀取目前設定的頻率(分鐘)，自訂頻率時驗證輸入是否為有效數字
    def get_minutes(self):
        if self.freq_var.get() == 0:
            value = self.custom_entry.get().strip()
            if not value.isdigit():
                messagebox.showerror("錯誤", "請輸入有效的自訂頻率(分鐘)")
                return None
            return int(value)
        return self.freq_var.get()

    # 依照勾選的資料夾，各自開背景執行緒呼叫 main.auto_push_loop 執行自動化 commit/push
    def start_auto_push(self):
        minutes = self.get_minutes()
        if minutes is None:
            return
        selected = [folder for folder, var in self.folder_vars.items() if var.get()]
        if not selected:
            messagebox.showwarning("提示", "請先勾選需要自動 Commit(Push) 的專案資料夾")
            return
        # 記住這次的資料夾與頻率，供背景/開機自動啟動時還原並自動接續執行
        config.save_config(auto_push_folders=selected, auto_push_minutes=minutes)
        for folder in selected:
            if folder in self.running_threads:
                continue
            stop_event = threading.Event()
            thread = threading.Thread(
                target=main.auto_push_loop, args=(folder, minutes, stop_event), daemon=True
            )
            self.running_threads[folder] = (thread, stop_event)
            thread.start()
        self.status_label.config(text=f"執行中: {len(self.running_threads)} 個資料夾，頻率 {minutes} 分鐘")

    # 讀取並顯示執行歷史紀錄；自動 Push 在背景執行緒寫入 history.log，這裡改用定時輪詢刷新而非即時回呼
    def refresh_history(self):
        self.history_listbox.delete(0, tk.END)
        status_text = {"success": "成功", "failed": "失敗", "skipped": "無變更"}
        for r in main.load_history()[-50:][::-1]:
            self.history_listbox.insert(tk.END, f"[{r['time']}] {r['folder']} - {status_text.get(r['status'], r['status'])} - {r['summary']}")
        self.win.after(30000, self.refresh_history)

    # 停止所有正在執行的自動 Push 背景執行緒
    def stop_auto_push(self):
        for _thread, stop_event in self.running_threads.values():
            stop_event.set()
        self.running_threads.clear()
        self.status_label.config(text="已停止")

    # 依上次儲存的資料夾/頻率靜默接續執行，供開機自動啟動(--minimized)時使用；沒有已儲存的資料夾就不強行彈窗
    def start_auto_push_from_saved(self):
        cfg = config.load_config()
        folders = [f for f in cfg.get("auto_push_folders", []) if os.path.isdir(f)]
        if not folders:
            return
        for folder in folders:
            self._register_folder(folder)
        self.start_auto_push()

    # 開機自動啟動: 勾選/取消時同步寫入或移除 Windows 登錄檔 Run 機碼
    def toggle_autostart(self):
        try:
            if self.autostart_var.get():
                autostart.enable()
            else:
                autostart.disable()
        except OSError as e:
            messagebox.showerror("錯誤", f"設定開機自動啟動失敗: {e}")
            self.autostart_var.set(not self.autostart_var.get())

    # 產生系統匣圖示: 讀取專案根目錄下的 icon.png
    def _build_tray_image(self):
        return Image.open(ICON_PATH)

    # 關閉視窗(右上角 X)時不結束程式，改為隱藏視窗並顯示系統匣圖示，讓自動 Push 持續在背景執行
    def hide_to_tray(self):
        self.win.withdraw()
        if self.tray_icon is None:
            menu = pystray.Menu(
                pystray.MenuItem("顯示視窗", self._show_window_from_tray, default=True),
                pystray.MenuItem("結束", self._quit_from_tray),
            )
            self.tray_icon = pystray.Icon("AutoPush", self._build_tray_image(), "AutoPush", menu)
            threading.Thread(target=self.tray_icon.run, daemon=True).start()

    # pystray 選單點擊發生在系統匣自己的執行緒，需透過 win.after 轉回 Tkinter 主執行緒才能安全操作視窗
    def _show_window_from_tray(self, icon=None, item=None):
        self.win.after(0, self._show_window)

    def _show_window(self):
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()

    def _quit_from_tray(self, icon=None, item=None):
        self.win.after(0, self.quit_app)

    # 完全結束程式: 停止所有自動 Push 執行緒、關閉系統匣圖示後才真正退出
    def quit_app(self):
        self.stop_auto_push()
        if self.tray_icon is not None:
            self.tray_icon.stop()
            self.tray_icon = None
        self.win.destroy()

def root():
    # 開機自動啟動時會帶 --minimized 參數啟動，直接接續上次設定並縮到系統匣，不打擾使用者
    minimized = "--minimized" in sys.argv
    win = tk.Tk()
    app = AutoPushGUI(win)
    if minimized:
        app.start_auto_push_from_saved()
        app.hide_to_tray()
    win.mainloop()

if __name__ == "__main__":
    root()
