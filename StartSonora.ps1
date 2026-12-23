param(
  [int]$Port = 8765,
  [switch]$NoOpen
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$server = Join-Path $root 'web\bridge_server.py'
$portablePython = Join-Path $root 'runtime\python\python.exe'
$portable = Test-Path -LiteralPath $portablePython
$python = if ($portable) { $portablePython } else { Join-Path $root '.venv\Scripts\python.exe' }

function Test-SonoraAt([int]$candidatePort) {
  try {
    $response = Invoke-RestMethod -Uri "http://127.0.0.1:$candidatePort/api/v1/health" -TimeoutSec 2
    return ($response.ok -eq $true -and $response.serviceName -eq 'sonora-local-bridge')
  } catch {
    return $false
  }
}

try {
  $Host.UI.RawUI.WindowTitle = 'Sonora 声谱 - 本地服务'
} catch { }

Set-Location -LiteralPath $root

if (Test-SonoraAt $Port) {
  $url = "http://127.0.0.1:$Port/web/$(if ($portable) { '#/app/piano' })"
  Write-Host "Sonora 已经在运行：$url" -ForegroundColor Green
  if (-not $NoOpen) { Start-Process $url }
  exit 0
}

# A non-Sonora program may already own the default port.  In an offline
# portable package there is no installer to explain port conflicts, so try
# the next few loopback ports automatically.
$chosen = $false
$originalPort = $Port
for ($candidatePort = $originalPort; $candidatePort -le $originalPort + 20; $candidatePort++) {
  if (Test-SonoraAt $candidatePort) {
    $url = "http://127.0.0.1:$candidatePort/web/$(if ($portable) { '#/app/piano' })"
    Write-Host "Sonora 已经在运行：$url" -ForegroundColor Green
    if (-not $NoOpen) { Start-Process $url }
    exit 0
  }
  $listener = $null
  try { $listener = Get-NetTCPConnection -LocalPort $candidatePort -State Listen -ErrorAction SilentlyContinue } catch { }
  if (-not $listener) { $Port = $candidatePort; $chosen = $true; break }
}
if (-not $chosen) {
  Write-Host '端口 8765–8785 都被其他程序占用，无法自动选择。请关闭占用端口的程序后重试。' -ForegroundColor Red
  Read-Host '按回车关闭窗口'
  exit 1
}
$url = "http://127.0.0.1:$Port/web/$(if ($portable) { '#/app/piano' })"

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
if ($portable) {
  Write-Host '  离线钢琴便携版：运行环境、依赖与钢琴模型已内置，无需安装或再次下载。'
  if ($Port -ne $originalPort) { Write-Host "  默认端口被占用，已自动改用 $Port。" }
} else {
  Write-Host '  首次启动由 Python 自动打开浏览器。'
}
Write-Host '  保持这个窗口打开；按 Ctrl+C 或关闭窗口即可停止。'
Write-Host ''

$env:PYTHONUTF8 = '1'
if ($portable) {
  $runtime = Join-Path $root 'runtime'
  $env:PYTHONNOUSERSITE = '1'
  $env:PYTHONDONTWRITEBYTECODE = '1'
  $env:SONORA_PORTABLE_PROFILE = 'piano'
  $env:TORCH_HOME = Join-Path $runtime 'models'
  $env:HF_HUB_OFFLINE = '1'
  $env:TRANSFORMERS_OFFLINE = '1'
  $env:PIP_NO_INDEX = '1'
  $env:PATH = (Join-Path $runtime 'python') + ';' + $env:PATH
}
$serverArgs = @($server, '--port', "$Port")
if (-not $NoOpen) { $serverArgs += '--open' }
& $python @serverArgs
$exitCode = $LASTEXITCODE
if ($exitCode -ne 0) {
  Write-Host "Sonora 服务退出，代码：$exitCode" -ForegroundColor Red
  Read-Host '按回车关闭窗口'
}
exit $exitCode
