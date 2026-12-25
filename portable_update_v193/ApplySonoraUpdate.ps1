# Sonora v1.9.3 offline delta updater (Windows PowerShell 5+).
# The update ZIP is extracted over the existing v1.9.2 Sonora-Piano folder.
$ErrorActionPreference = 'Stop'
$root = [IO.Path]::GetFullPath($PSScriptRoot)
$updateDir = Join-Path $root '_update_v1.9.3'
$manifestPath = Join-Path $updateDir 'manifest.json'
$payloadRoot = Join-Path $updateDir 'payload'

function Fail([string]$message, [int]$code = 1) {
    Write-Host ''
    Write-Host "更新未完成：$message" -ForegroundColor Red
    Write-Host '未修改的文件保持原样；可用原 v1.9.2 继续。'
    exit $code
}

function Get-Sha256([string]$path) {
    return (Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash.ToLowerInvariant()
}

if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) {
    Fail '找不到 _update_v1.9.3\manifest.json。请把更新 ZIP 里的所有内容解压到现有 Sonora-Piano 文件夹（和 Sonora.exe 同层）后再运行。' 2
}
if (-not (Test-Path -LiteralPath (Join-Path $root 'Sonora.exe') -PathType Leaf) -or
    -not (Test-Path -LiteralPath (Join-Path $root 'runtime\python\python.exe') -PathType Leaf)) {
    Fail '这里不是已解压的 Sonora-Piano v1.9.2 文件夹。请退出更新包，进入有 Sonora.exe 和 runtime 文件夹的旧版目录再运行。' 2
}

try {
    $manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
} catch {
    Fail ('更新清单无法读取：' + $_.Exception.Message) 2
}
if ($manifest.fromVersion -ne '1.9.2' -or $manifest.toVersion -ne '1.9.3' -or -not $manifest.files) {
    Fail '更新清单版本或内容不正确。'
}

# Never touch a running service's files; ask the user to close the black launcher window first.
$busyPorts = @()
foreach ($port in 8765..8785) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $pending = $client.BeginConnect('127.0.0.1', $port, $null, $null)
        if ($pending.AsyncWaitHandle.WaitOne(50, $false)) {
            try { $client.EndConnect($pending); $busyPorts += $port } catch { }
        }
    } catch { } finally { $client.Close() }
}
if ($busyPorts.Count -gt 0) {
    Fail ('检测到本地端口 ' + ($busyPorts -join ', ') + ' 正在监听。请先关闭 Sonora 的黑色启动窗口（或占用该端口的旧服务），再双击此更新。') 3
}

# Validate every old/new hash and path before changing even one file.
$rootPrefix = $root.TrimEnd('\') + '\'
$plan = @()
$alreadyNew = $true
foreach ($entry in $manifest.files) {
    $relative = ([string]$entry.path).Replace('/', '\')
    if ([string]::IsNullOrWhiteSpace($relative) -or [IO.Path]::IsPathRooted($relative) -or $relative.Split('\') -contains '..') {
        Fail ('更新清单包含不安全路径：' + $entry.path)
    }
    $dest = [IO.Path]::GetFullPath((Join-Path $root $relative))
    if (-not $dest.ToLowerInvariant().StartsWith($rootPrefix.ToLowerInvariant())) {
        Fail ('更新路径越出应用目录：' + $entry.path)
    }
    $payload = [IO.Path]::GetFullPath((Join-Path $payloadRoot $relative))
    if (-not $payload.ToLowerInvariant().StartsWith(([IO.Path]::GetFullPath($payloadRoot).TrimEnd('\') + '\').ToLowerInvariant()) -or
        -not (Test-Path -LiteralPath $payload -PathType Leaf)) {
        Fail ('更新包缺少文件：' + $entry.path)
    }
    if ((Get-Sha256 $payload) -ne ([string]$entry.sha256).ToLowerInvariant()) {
        Fail ('更新包内文件校验失败（可能下载/解压损坏）：' + $entry.path)
    }
    $exists = Test-Path -LiteralPath $dest -PathType Leaf
    $currentHash = if ($exists) { Get-Sha256 $dest } else { '' }
    if ($currentHash -ne ([string]$entry.sha256).ToLowerInvariant()) { $alreadyNew = $false }
    if ($currentHash -ne ([string]$entry.sha256).ToLowerInvariant()) {
        if ($entry.fromSha256) {
            if (-not $exists -or $currentHash -ne ([string]$entry.fromSha256).ToLowerInvariant()) {
                Fail ('当前文件不是预期 v1.9.2 版本，已停止：' + $entry.path)
            }
        } elseif ($exists) {
            Fail ('发现不属于 v1.9.2 的同名新文件，为防覆盖已停止：' + $entry.path)
        }
    }
    $plan += [pscustomobject]@{ Path = $relative; Dest = $dest; Payload = $payload; OldHash = [string]$entry.fromSha256; NewHash = [string]$entry.sha256; AlreadyNew = ($currentHash -eq ([string]$entry.sha256).ToLowerInvariant()) }
}
if ($alreadyNew) {
    Write-Host '这个目录已经完成 v1.9.2 → v1.9.3 更新，无需重复操作。'
    exit 0
}

$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$backup = Join-Path $root ('logs\web\update_backup_v1.9.3_' + $stamp)
New-Item -ItemType Directory -Path $backup -Force | Out-Null
$applied = @()
try {
    foreach ($item in $plan) {
        if ($item.AlreadyNew) { continue }
        if ($item.OldHash) {
            $bak = Join-Path $backup $item.Path
            New-Item -ItemType Directory -Path (Split-Path -Parent $bak) -Force | Out-Null
            Copy-Item -LiteralPath $item.Dest -Destination $bak -Force
        }
        New-Item -ItemType Directory -Path (Split-Path -Parent $item.Dest) -Force | Out-Null
        $temp = $item.Dest + '.sonora_new_' + $PID
        Copy-Item -LiteralPath $item.Payload -Destination $temp -Force
        Move-Item -LiteralPath $temp -Destination $item.Dest -Force
        $applied += $item
    }
    foreach ($item in $plan) {
        if ((Get-Sha256 $item.Dest) -ne $item.NewHash) { throw ('写入后校验失败：' + $item.Path) }
    }
} catch {
    $message = $_.Exception.Message
    Write-Host ('替换失败：' + $message + '，正在恢复备份…') -ForegroundColor Yellow
    for ($i = $applied.Count - 1; $i -ge 0; $i--) {
        $item = $applied[$i]
        try {
            if ($item.OldHash) {
                Copy-Item -LiteralPath (Join-Path $backup $item.Path) -Destination $item.Dest -Force
            } elseif (Test-Path -LiteralPath $item.Dest) {
                Remove-Item -LiteralPath $item.Dest -Force
            }
        } catch { Write-Host ('回滚警告：' + $item.Path + ' ' + $_.Exception.Message) -ForegroundColor Yellow }
    }
    Fail $message
}

$note = @{
    fromVersion = '1.9.2'; toVersion = '1.9.3'; appliedAt = (Get-Date).ToString('s')
    backup = $backup.Replace($root + '\', ''); filesUpdated = @($plan | Where-Object { -not $_.AlreadyNew }).Count
} | ConvertTo-Json
Set-Content -LiteralPath (Join-Path $updateDir 'applied_v1.9.3.json') -Value $note -Encoding UTF8
Write-Host ''
Write-Host '更新成功：Sonora v1.9.2 → v1.9.3（API 0.12.3）' -ForegroundColor Green
Write-Host ('全部 ' + $plan.Count + ' 个文件已通过 SHA256 校验；原文件备份在：' + $backup)
Write-Host '现在可以关闭这个窗口，再双击同目录的 Sonora.exe 体验。你的账号、谱库与设置不会因本次更新被删除。'
exit 0
