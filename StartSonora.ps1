param(
  [int]$Port = 8765,
  [switch]$NoOpen
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$url = "http://127.0.0.1:$Port/web/"
$health = "http://127.0.0.1:$Port/api/v1/health"
$python = Join-Path $root '.venv\Scripts\python.exe'
$server = Join-Path $root 'web\bridge_server.py'

function Test-SonoraRunning {
  try {
    $response = Invoke-RestMethod -Uri $health -TimeoutSec 2
    return ($response.ok -eq $true -and $response.serviceName -eq 'sonora-local-bridge')
  } catch {
    return $false
  }
}

try {
  $Host.UI.RawUI.WindowTitle = 'Sonora 声谱 - 本地服务'
} catch { }

Set-Location -LiteralPath $root

if (Test-SonoraRunning) {
  Write-Host "Sonora 已经在运行：$url" -ForegroundColor Green
  if (-not $NoOpen) { Start-Process $url }
  exit 0
}

$listener = $null
try { $listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue } catch { }
if ($listener) {
  Write-Host "端口 $Port 已被其他程序占用，而且它不是 Sonora 服务。" -ForegroundColor Red
  Write-Host "请关闭占用端口的程序，或用 -Port 换一个端口。"
  Read-Host '按回车关闭窗口'
  exit 1
}

if (-not (Test-Path -LiteralPath $python)) {
  Write-Host "找不到 .venv\Scripts\python.exe" -ForegroundColor Red
  Write-Host '首次使用：关闭本窗口，双击项目根目录的 安装Sonora.cmd。'
  Write-Host '它会检查 Python 3.12、创建 .venv、安装 CPU 依赖并自动启动。'
  Read-Host '按回车关闭窗口'
  exit 1
}

if (-not (Test-Path -LiteralPath $server)) {
  Write-Host "找不到 web\bridge_server.py" -ForegroundColor Red
  Read-Host '按回车关闭窗口'
  exit 1
}

Write-Host ''
Write-Host '  Sonora 声谱 · 本地服务' -ForegroundColor Cyan
Write-Host "  页面： $url"
Write-Host '  首次启动由 Python 自动打开浏览器。'
Write-Host '  保持这个窗口打开；按 Ctrl+C 或关闭窗口即可停止。'
Write-Host ''

$env:PYTHONUTF8 = '1'
$serverArgs = @($server, '--port', "$Port")
if (-not $NoOpen) { $serverArgs += '--open' }
& $python @serverArgs
$exitCode = $LASTEXITCODE
if ($exitCode -ne 0) {
  Write-Host "Sonora 服务退出，代码：$exitCode" -ForegroundColor Red
  Read-Host '按回车关闭窗口'
}
exit $exitCode
