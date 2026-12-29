# AutoPush
- [繁體中文](#繁體中文)
- [English](#English)
# 繁體中文
## 安裝
### 01. Clone 專案
```bash
git clone https://github.com/RoyZeng0317/AutoPush.git
```
### 02. 用 .msi 執行檔安裝
[原版安裝檔（1.0.0，非本次升級）](Install/install.msi)
# English
## Install
### 01. Clone the project
```bash
git clone https://github.com/RoyZeng0317/AutoPush.git
```
### 02. use .msi file to install
[Legacy installer (1.0.0, not this upgrade)](Install/install.msi)

---

# AutoPush 1.1.1 Windows MSI 測試候選版

基準 commit：`df31cdbe0d2a413a8e1fad1ea9ec7e5d9df8b8be`。原專案與 GitHub main 未修改。

## 如何使用（Windows）

1. 安裝 Git for Windows 與 64-bit Python 3.12（目前原始碼候選版需 Python，不是新版 MSI）。
2. 解壓縮此套件，從其根目錄開啟 PowerShell，執行：
   ```powershell
   powershell -NoProfile -File .\Install\install.ps1
   ```
   若執行原則封鎖，請先自行核對腳本內容、確認安全，再依 Windows 的執行原則設定操作。安裝完成後可直接從開始功能表「AutoPush」進入 GUI。
3. 建議先用 Git 自己確認登入（Git Credential Manager 或 SSH），不需把 Token 分享給任何人。舊版輸入與 Device Flow 仍保留；Token 仍以原版設定格式存於個人家目錄，未改成 Windows Credential Manager 的加密儲存，因此建議清除已儲存 Token，改用 Git 本身認證。
4. 瀏覽並勾選一個已 clone 的 Git 專案**根目錄**（GitHub origin、目前分支已有對應遠端且與本機 HEAD 一致）。不要選整個桌面、下載資料夾或 Git 子目錄。
5. 按「預覽變更摘要」查閱目前新增、修改、刪除、改名、資料夾分布與 Git 可取得的增減行數。
6. 選 60 分鐘及「時間到執行一次」，按開始並確認。**不會立即 push**；倒數一小時後重新掃描並自動提交、正常（非強制）push。也可改 30/90 分鐘或自訂 1–10080 分鐘；重複模式每一輪完成後再等間隔。
7. 關閉視窗可縮至系統匣；必須保持程式與電腦運作，睡眠/關機時不能保證到時執行。一次性排程退出後不自動復活。重複排程若已明確勾選開機啟動，且同一目標仍安全，登入後才可接續等待。停止鍵取消等待；若 Git 操作已進行中則等待安全結束，可能保留本機提交。
8. 雙擊執行歷史紀錄查看完整摘要；本機已提交但推送未確認會標記「僅本機提交」，不會假裝成功或自行強制重試。

## 安全邊界

- 先讀取、再檢查 GitHub origin、分支與遠端 HEAD；禁止自動初始化整個資料夾、修改遠端、合併、強制推送。存在本機未推送提交、遠端不同步、衝突、變更目標等情況停下來由使用者確認。
- 以副檔名、路徑與常見憑證樣式，阻擋疑似 .env、私鑰、資料集、錄音、權重及超過 20 MiB 檔案；Git 忽略的檔案不會被加入。這是保守的防護，不等於完整秘密掃描。仍應設定 .gitignore、預覽與確認，尤其不要讓私人訓練資料位於公開 repo。
- 既有暫存區也會檢查；若第二次檢查才發現問題，可能留下暫存區，停止且不擅自重設、刪除使用者檔案。程式不會刪除原始資料。
- 一個專案同時間只允許一個 AutoPush 執行；不阻止你在其他終端使用 Git，所以不要在倒數到點時並行做 merge/rebase/commit。
- GitHub Actions 原有每六小時 Index 紀錄工作流程刻意保留，與此本地排程不同；雲端工作流程不能看到未推送的本機檔案。

## 新 MSI 建置（開發者）

原 GitHub 的 Install/install.msi 是舊版，不是本次升級。候選 ZIP 不包含舊 MSI；
Windows x64 可用 `Install/Build-MSI.ps1` 嘗試重新建置 1.1.1，產物在 dist；
需另行於乾淨 Win11 VM 驗證安裝、GUI 啟動與 Git 認證後，才能宣稱 MSI 可交付正式使用。
本次僅雲端 Linux 測試 Git 核心與排程，不假稱 Windows GUI 或 MSI 已驗證。

## 測試

```powershell
python -m unittest discover -s tests -v
python tests/live_schedule_test.py
```

不需 GitHub 帳號；使用隔離的暫存本地 Git 遠端。


Windows MSI QA：測試分支使用 GitHub-hosted Windows 2025 執行安裝、GUI 啟動及解除安裝；通過後才交付 CI 產物。
