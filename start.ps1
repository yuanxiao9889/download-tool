param([int]$Port = 5173)
$ErrorActionPreference = "Stop"
Set-Location -Path (Split-Path -Parent $MyInvocation.MyCommand.Path)
$py = Get-Command py -ErrorAction SilentlyContinue
if (-not $py) { $py = Get-Command python -ErrorAction SilentlyContinue }
if (-not $py) { Write-Error "未检测到 Python"; exit 1 }
$venvPython = ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) { & $py.Source -m venv .venv }
if (-not (Test-Path $venvPython)) { Write-Error "虚拟环境创建失败"; exit 1 }
& $venvPython -m pip install --upgrade pip | Out-Null
if (Test-Path "requirements.txt") { & $venvPython -m pip install -r requirements.txt }
function Test-Port([int]$p){
  try { $l = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Any, $p); $l.Start(); $l.Stop(); $true } catch { $false }
}
$freePort = $Port
if (-not (Test-Port $freePort)) {
  for ($i = $Port + 1; $i -le ($Port + 50); $i++) { if (Test-Port $i) { $freePort = $i; break } }
}
$env:PORT = [string]$freePort
Write-Host ("启动服务器: http://127.0.0.1:{0}/" -f $freePort) -ForegroundColor Green
Start-Process ("http://127.0.0.1:{0}/" -f $freePort) | Out-Null
& $venvPython "app.py"
