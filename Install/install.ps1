# 延續這樣的庫進行續寫，嚴禁變更或刪除
# 需求 03: 可以使用 install.ps1 以及 install.msi 進行安裝
# 本腳本為「原始碼安裝」路徑: 不依賴 install.msi，直接從已 clone 的專案原始碼建立虛擬環境、
# 安裝相依套件(Pillow、pystray)、複製程式檔案到安裝目錄，並建立開始選單/桌面捷徑
# 安裝到目前使用者的 LocalAppData(不需系統管理員權限)，與 lib/autostart.py 的 HKCU 開機自動啟動、
# lib/config.py 的 ~/.autopush 設定檔屬於同一種「僅限目前使用者」安裝方式
param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "AutoPush"),
    [switch]$NoDesktopShortcut,
    [switch]$NoLaunch
)

$ErrorActionPreference = "Stop"
if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw "請先安裝 Git for Windows（https://git-scm.com/download/win）。" }
# 專案根目錄 = Install 資料夾的上一層(本腳本存放於 Install/install.ps1)
$RepoRoot = Split-Path -Parent $PSScriptRoot

Write-Host "=== AutoPush 安裝程式(原始碼安裝) ===" -ForegroundColor Cyan
Write-Host "安裝目錄: $InstallDir"

# 1. 尋找可用的 Python 直譯器: 優先使用 py launcher(-3)，其次使用 python
#    回傳 Hashtable{Exe; Args} 以便後續用 @pythonArgs 展開參數呼叫(splat)，避免陣列語法問題
function Find-Python {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        try {
            & py -3 --version | Out-Null
            if ($LASTEXITCODE -eq 0) { return @{ Exe = "py"; Args = @("-3") } }
        } catch {}
    }
    if (Get-Command python -ErrorAction SilentlyContinue) {
        try {
            & python --version | Out-Null
            if ($LASTEXITCODE -eq 0) { return @{ Exe = "python"; Args = @() } }
        } catch {}
    }
    return $null
}

$pythonInfo = Find-Python
if (-not $pythonInfo) {
    Write-Host "找不到 Python，請先至 https://www.python.org/downloads/ 安裝 Python 3 後再執行本腳本。" -ForegroundColor Red
    exit 1
}
Write-Host "使用 Python: $($pythonInfo.Exe) $($pythonInfo.Args -join ' ')"

# 2. 複製專案檔案到安裝目錄: 只需要 lib/*.py 原始碼以及 icon.png/icon.ico，不需複製 Install/.venv/Index 等開發用資料夾
Write-Host "複製程式檔案..."
New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $InstallDir "lib") | Out-Null
Copy-Item -Path (Join-Path $RepoRoot "lib\*.py") -Destination (Join-Path $InstallDir "lib") -Force
Copy-Item -Path (Join-Path $RepoRoot "icon.png") -Destination $InstallDir -Force
$IconIcoSrc = Join-Path $RepoRoot "icon.ico"
if (Test-Path $IconIcoSrc) {
    Copy-Item -Path $IconIcoSrc -Destination $InstallDir -Force
}

# 3. 建立虛擬環境(若尚未建立過)並安裝相依套件
#    Pillow: 視窗/系統匣圖示繪製；pystray: 系統匣圖示(縮到系統匣背景執行)
$VenvDir = Join-Path $InstallDir "venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
$VenvPythonw = Join-Path $VenvDir "Scripts\pythonw.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "建立虛擬環境..."
    $pyArgs = $pythonInfo.Args
    & $pythonInfo.Exe @pyArgs -m venv $VenvDir
    if ($LASTEXITCODE -ne 0) { throw "建立 Python 虛擬環境失敗" }
}

Write-Host "安裝相依套件(Pillow, pystray)..."
& $VenvPython -m pip install --upgrade pip --quiet
if ($LASTEXITCODE -ne 0) { throw "更新 pip 失敗" }
& $VenvPython -m pip install --quiet pillow pystray
if ($LASTEXITCODE -ne 0) { throw "安裝相依套件失敗" }

# 4. 建立捷徑: 使用 venv 的 pythonw.exe(無主控台黑窗)執行 lib/GUI.py，圖示改用 icon.ico
$GuiScript = Join-Path $InstallDir "lib\GUI.py"
$IconForShortcut = if (Test-Path (Join-Path $InstallDir "icon.ico")) { Join-Path $InstallDir "icon.ico" } else { $VenvPythonw }
$WshShell = New-Object -ComObject WScript.Shell

function New-AutoPushShortcut {
    param([string]$ShortcutPath)
    $shortcut = $WshShell.CreateShortcut($ShortcutPath)
    $shortcut.TargetPath = $VenvPythonw
    $shortcut.Arguments = "`"$GuiScript`""
    $shortcut.WorkingDirectory = (Join-Path $InstallDir "lib")
    $shortcut.IconLocation = $IconForShortcut
    $shortcut.Save()
}

$StartMenuDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
New-AutoPushShortcut -ShortcutPath (Join-Path $StartMenuDir "AutoPush.lnk")
Write-Host "已建立開始選單捷徑"

if (-not $NoDesktopShortcut) {
    $DesktopDir = [Environment]::GetFolderPath("Desktop")
    New-AutoPushShortcut -ShortcutPath (Join-Path $DesktopDir "AutoPush.lnk")
    Write-Host "已建立桌面捷徑"
}

Write-Host "安裝完成！" -ForegroundColor Green

if (-not $NoLaunch) {
    Write-Host "正在啟動 AutoPush..."
    Start-Process -FilePath $VenvPythonw -ArgumentList "`"$GuiScript`"" -WorkingDirectory (Join-Path $InstallDir "lib")
}
