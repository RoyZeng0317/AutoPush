# Windows x64 developer build. Does not install or push to GitHub.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
if (-not (Get-Command py -ErrorAction SilentlyContinue)) { throw "Install 64-bit Python 3.12 with the py launcher first." }
& py -3.12 -m venv .venv
if ($LASTEXITCODE -ne 0) { throw "Python virtual environment creation failed." }
$Python = Join-Path $Root ".venv\Scripts\python.exe"
& $Python -m pip install "cx_Freeze==8.7.2" pillow pystray
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }
& $Python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw "Tests failed." }
& $Python setup.py bdist_msi
if ($LASTEXITCODE -ne 0) { throw "MSI generation failed." }
$Packages = @(Get-ChildItem (Join-Path $Root "dist") -Filter "*1.1.1*.msi")
if ($Packages.Count -ne 1) { throw "Could not identify a single 1.1.1 MSI. Check the dist directory." }
$Packages | Select-Object Name,Length
Write-Host "Build done. MSI requires Windows clean-VM install and launch QA before distribution."
