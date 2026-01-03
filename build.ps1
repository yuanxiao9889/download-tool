param([int]$Port = 5173)
$ErrorActionPreference = "Stop"
Set-Location -Path (Split-Path -Parent $MyInvocation.MyCommand.Path)
$py = Get-Command py -ErrorAction SilentlyContinue
if (-not $py) { $py = Get-Command python -ErrorAction SilentlyContinue }
if (-not $py) { Write-Error "未检测到 Python"; exit 1 }
if (-not (Test-Path ".venv\Scripts\python.exe")) { & $py.Source -m venv .venv }
& ".venv\Scripts\python.exe" -m pip install --upgrade pip | Out-Null
& ".venv\Scripts\python.exe" -m pip install -r requirements.txt
& ".venv\Scripts\python.exe" -m pip install pyinstaller
& ".venv\Scripts\python.exe" -m PyInstaller -F app.py
Write-Host "构建完成：dist\\app.exe" -ForegroundColor Green
Write-Host "运行示例："
Write-Host "  set PORT=$Port && dist\\app.exe"
