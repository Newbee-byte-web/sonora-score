param(
  [ValidateRange(1, 65535)]
  [int]$Port = 8765,
  [switch]$NoOpen,
  [switch]$CheckOnly,
  [switch]$NoPause
)

$root = $PSScriptRoot
$venvDir = Join-Path $root '.venv'
$venvPython = Join-Path $venvDir 'Scripts\python.exe'
$server = Join-Path $root 'web\bridge_server.py'
$checkScript = Join-Path $root 'web\environment_check.py'
$lockFile = Join-Path $root 'requirements.lock.txt'
$env:PYTHONUTF8 = '1'

try { $Host.UI.RawUI.WindowTitle = 'Sonora 声谱 - 一键安装' } catch { }
Set-Location -LiteralPath $root

function Fail-Install {
  param([string]$Message, [int]$Code = 1)
  Write-Host ''
  Write-Host $Message -ForegroundColor Red
  if (-not $NoPause -and -not $NoOpen) {
    try { Read-Host '按回车关闭窗口' | Out-Null } catch { }
  }
  exit $Code
}

function Test-SonoraRunning {
  param([int]$TestPort)
  try {
    $response = Invoke-RestMethod -Uri "http://127.0.0.1:$TestPort/api/v1/health" -TimeoutSec 2
    return ($response.ok -eq $true -and $response.serviceName -eq 'sonora-local-bridge')
  } catch {
    return $false
  }
}

function Test-PortBusy {
  param([int]$TestPort)
  try {
    $listenerRow = Get-NetTCPConnection -LocalPort $TestPort -State Listen -ErrorAction SilentlyContinue
    return ($null -ne $listenerRow)
  } catch {
    return $false
  }
}

function Get-PythonVersion {
  param([string]$Exe, [string[]]$Prefix = @())
  try {
    $out = & $Exe @Prefix -c "import sys; print('%d.%d.%d' % sys.version_info[:3])" 2>$null
    if ($LASTEXITCODE -ne 0) { return $null }
    $text = ($out | Out-String).Trim()
    if ($text -match '^\d+\.\d+\.\d+$') { return $text }
    return $null
  } catch {
    return $null
  }
}

function Find-Python312 {
  $candidates = New-Object System.Collections.ArrayList
  $pyLauncher = Get-Command py.exe -ErrorAction SilentlyContinue
  if ($pyLauncher) {
    [void]$candidates.Add([pscustomobject]@{ Exe = $pyLauncher.Source; Prefix = @('-3.12'); Label = 'py -3.12' })
  }
  foreach ($name in @('python.exe', 'python3.exe', 'python')) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source) {
      [void]$candidates.Add([pscustomobject]@{ Exe = $cmd.Source; Prefix = @(); Label = $name })
    }
  }
  foreach ($candidate in $candidates) {
    $savedPrefix = @($candidate.Prefix)
    $version = Get-PythonVersion -Exe $candidate.Exe -Prefix $savedPrefix
    if ($version -and $version -match '^3\.12\.') {
      return [pscustomobject]@{ Exe = $candidate.Exe; Prefix = $savedPrefix; Label = $candidate.Label; Version = $version }
    }
  }
  return $null
}

function Test-TorchReady {
  try {
    $out = & $venvPython -c "import torch, torchaudio; print('torch=' + torch.__version__); print('torchaudio=' + torchaudio.__version__)" 2>$null
    if ($LASTEXITCODE -ne 0) { return $false }
    $text = ($out | Out-String)
    return ($text -match 'torch=2\.4\.1\+cpu' -and $text -match 'torchaudio=2\.4\.1\+cpu')
  } catch {
    return $false
  }
}

function Invoke-CheckOnly {
  $checkExe = $null
  $checkPrefix = @()
  if (Test-Path -LiteralPath $venvPython) {
    $checkExe = $venvPython
  } else {
    $base = Find-Python312
    if (-not $base) {
      Write-Host '没有找到可用的 Python 3.12，也还没有 .venv。' -ForegroundColor Red
      Write-Host '请先安装 Python 3.12，再双击 安装Sonora.cmd。'
      if (-not $NoPause) { try { Read-Host '按回车关闭窗口' | Out-Null } catch { } }
      exit 1
    }
    $checkExe = $base.Exe
    $checkPrefix = @($base.Prefix)
  }
  $args = @($checkScript)
  if (Test-SonoraRunning -TestPort $Port) { $args += @('--port', "$Port") }
  & $checkExe @checkPrefix @args
  exit $LASTEXITCODE
}

Write-Host ''
Write-Host '  Sonora 声谱 · 一键安装与环境体检' -ForegroundColor Cyan
Write-Host '  会检查 Python 3.12，准备 .venv，安装 CPU 依赖，检测模型缓存和端口，然后启动。'
Write-Host ''

if (-not (Test-Path -LiteralPath $checkScript)) {
  Fail-Install "找不到 web\environment_check.py，安装包不完整。请重新解压 sonora-score 发布包。"
}
if (-not (Test-Path -LiteralPath $server) -or -not (Test-Path -LiteralPath $lockFile)) {
  Fail-Install "找不到 web\bridge_server.py 或 requirements.lock.txt，安装包不完整。请重新解压 sonora-score 发布包。"
}

if ($CheckOnly) {
  Invoke-CheckOnly
  exit 0
}

Write-Host '[1/5] 检查端口与 Python 版本…' -ForegroundColor Cyan
if (Test-SonoraRunning -TestPort $Port) {
  Write-Host "  Sonora 已经在运行：http://127.0.0.1:$Port/web/" -ForegroundColor Green
  Write-Host '  如果环境体检提示缺少组件：先关闭正在运行的 Sonora 服务窗口，再运行本安装器。'
  if (-not $NoOpen) { Start-Process "http://127.0.0.1:$Port/web/#/checkup" }
  exit 0
}

$requestedPort = $Port
if (Test-PortBusy -TestPort $Port) {
  $replacement = $null
  for ($candidatePort = $Port + 1; $candidatePort -le $Port + 25 -and $candidatePort -le 65535; $candidatePort++) {
    if (Test-SonoraRunning -TestPort $candidatePort) {
      Write-Host "  端口 $Port 被占用，但 Sonora 已在 $candidatePort 运行：http://127.0.0.1:$candidatePort/web/" -ForegroundColor Green
      if (-not $NoOpen) { Start-Process "http://127.0.0.1:$candidatePort/web/#/checkup" }
      exit 0
    }
    if (-not (Test-PortBusy -TestPort $candidatePort)) { $replacement = $candidatePort; break }
  }
  if ($null -eq $replacement) {
    Fail-Install "端口 $($Port) 附近都被占用。请关闭占用端口的程序，或用 -Port 指定其他端口。"
  }
  $Port = $replacement
  Write-Host "  端口 $requestedPort 被其他程序占用，将改用空闲端口 $Port。" -ForegroundColor Yellow
} else {
  Write-Host "  端口 $Port 空闲，将用于 Sonora 本地服务。"
}

$basePython = Find-Python312
$venvVersion = $null
if (Test-Path -LiteralPath $venvPython) {
  $venvVersion = Get-PythonVersion -Exe $venvPython
}
$venvValid = ($venvVersion -and $venvVersion -match '^3\.12\.')
if (-not $basePython -and -not $venvValid) {
  Write-Host ''
  Write-Host '没有找到可用的 Python 3.12。' -ForegroundColor Red
  Write-Host '请到 https://www.python.org/downloads/ 下载 Python 3.12（64 位），'
  Write-Host '安装时勾选 “Add python.exe to PATH”，然后重新双击 安装Sonora.cmd。'
  if (-not $NoOpen) { try { Start-Process 'https://www.python.org/downloads/' } catch { } }
  Fail-Install 'Python 3.12 尚未准备好。'
}
if ($basePython) {
  Write-Host "  Python $($basePython.Version) · $($basePython.Label)" -ForegroundColor Green
} else {
  Write-Host "  使用已有 .venv 的 Python $venvVersion" -ForegroundColor Green
}
if (-not $venvValid -and $venvVersion) {
  Write-Host "  现有 .venv 的 Python $venvVersion 不兼容，将自动重建。" -ForegroundColor Yellow
}

Write-Host ''
Write-Host '[2/5] 准备项目虚拟环境 .venv…' -ForegroundColor Cyan
if ($venvValid) {
  Write-Host '  .venv 已存在且可用。'
} else {
  if (-not $basePython) { Fail-Install '没有可用的 Python 3.12，无法创建 .venv。' }
  if (Test-Path -LiteralPath $venvDir) {
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $backupLeaf = ".venv.broken-$stamp"
    try {
      Rename-Item -LiteralPath $venvDir -NewName $backupLeaf -ErrorAction Stop
      Write-Host "  旧 .venv 已移开为 $backupLeaf（没有删除）。" -ForegroundColor Yellow
    } catch {
      Fail-Install "无法替换 .venv（可能正被占用）。请关闭 Sonora 窗口后重试。$($_.Exception.Message)"
    }
  }
  $venvPrefix = @($basePython.Prefix)
  Write-Host '  正在创建 .venv…'
  & $basePython.Exe @venvPrefix -m venv $venvDir
  if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $venvPython)) {
    Fail-Install '创建 .venv 失败。请确认 Python 3.12 完整安装（含 venv 模块），再重试。'
  }
  Write-Host '  .venv 创建完成。' -ForegroundColor Green
}

Write-Host ''
Write-Host '[3/5] 安装 CPU 依赖（首次可能下载数百 MB）…' -ForegroundColor Cyan
if (Test-TorchReady) {
  Write-Host '  CPU 版 PyTorch / torchaudio 已安装，跳过。'
} else {
  Write-Host '  正在安装 torch==2.4.1+cpu / torchaudio==2.4.1+cpu…'
  & $venvPython -m pip install --disable-pip-version-check --upgrade 'torch==2.4.1+cpu' 'torchaudio==2.4.1+cpu' --index-url https://download.pytorch.org/whl/cpu
  if ($LASTEXITCODE -ne 0) {
    Fail-Install 'CPU 版 PyTorch 安装失败。请检查网络后重新运行 安装Sonora.cmd。'
  }
  if (-not (Test-TorchReady)) { Fail-Install '安装完成后仍检测不到 CPU 版 PyTorch；请重新运行安装器。' }
}

Write-Host '  正在补齐并校验 requirements.lock.txt 中的固定依赖…'
& $venvPython -m pip install --disable-pip-version-check --no-deps -r $lockFile
if ($LASTEXITCODE -ne 0) {
  Fail-Install '依赖安装失败。请检查网络后重新运行 安装Sonora.cmd。'
}

Write-Host ''
Write-Host '[4/5] 模型缓存与环境体检…' -ForegroundColor Cyan
$env:PYTHONUTF8 = '1'
& $venvPython $checkScript
if ($LASTEXITCODE -ne 0) {
  Fail-Install '环境体检没有通过。请按上面“怎么办”的提示处理后，再重新运行 安装Sonora.cmd。'
}
Write-Host ''
Write-Host "  端口 $Port 已预留；若安装期间被占用，请关闭相关程序后重新运行安装器。"

Write-Host ''
Write-Host '[5/5] 启动 Sonora 并打开环境体检页面…' -ForegroundColor Cyan
Write-Host "  页面：http://127.0.0.1:$Port/web/#/checkup"
Write-Host '  保持这个窗口打开；按 Ctrl+C 或关闭窗口即可停止服务。'
Write-Host ''
$serverArgs = @($server, '--port', "$Port")
if (-not $NoOpen) { $serverArgs += '--open' }
& $venvPython @serverArgs
$serverExit = $LASTEXITCODE
if ($serverExit -ne 0) {
  Write-Host "Sonora 服务退出，代码：$serverExit" -ForegroundColor Red
  if (-not $NoPause) { try { Read-Host '按回车关闭窗口' | Out-Null } catch { } }
}
exit $serverExit
