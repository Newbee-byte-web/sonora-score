# Sonora v1.9.4 download helper for Windows PowerShell 5+.
# Downloads only from fixed HTTPS release URLs, then enforces the baked-in
# byte count and SHA-256. It never reads credentials or executes the ZIP.
param(
    [ValidateSet('full','update')][string]$Mode = 'full',
    [string]$Destination = '',
    [switch]$Yes
)
$ErrorActionPreference = 'Stop'
$meta = @{
    full = @{
        name = 'Sonora-Piano-v1.9.4.zip'
        label = '完整离线钢琴便携包（首次安装/换电脑）'
        bytes = 416231215
        sha256 = 'cc495c9945a13fc325097b56e3aa29aaa3e3e9ee9dbf7ada0a2d4d15448fe006'
    }
    update = @{
        name = 'Sonora-Piano-v1.9.3-to-v1.9.4-update.zip'
        label = '仅小更新（已解压 v1.9.3 便携版）'
        bytes = 1329731
        sha256 = '02676920ef25d6d5880d63e824c6ebb806b4157c28dce99dd574d995d4bbe830'
    }
}

Write-Host ''
Write-Host 'Sonora v1.9.4 安全下载助手' -ForegroundColor Cyan
Write-Host '固定HTTPS来源 · 断点续传/重试 · 下载后强制SHA256校验'
Write-Host '只GET公开Release文件；不登录、不读取浏览器/账号数据、不执行下载文件。' -ForegroundColor DarkGray
Write-Host ''
if (-not $Yes) {
    Write-Host '[1] ' + $meta.full.label + ('  {0:N0} MB' -f ($meta.full.bytes / 1MB))
    Write-Host '[2] ' + $meta.update.label + ('  {0:N0} KB' -f ($meta.update.bytes / 1KB))
    $choice = Read-Host '请输入序号（直接回车=1）'
    if ($choice -eq '2') { $Mode = 'update' } elseif ($choice -and $choice -ne '1') { Write-Host '请输入1或2。' -ForegroundColor Red; exit 2 }
    $Yes = $true
}
$item = $meta[$Mode]
$expectedHash = ([string]$item.sha256).ToLowerInvariant()
$expectedBytes = [long]$item.bytes
$curl = Get-Command curl.exe -ErrorAction SilentlyContinue
if (-not $curl) {
    Write-Host '找不到Windows自带的curl.exe（Windows 10 1803+/Windows 11通常已有）。请勿从陌生站下载curl；可改用浏览器或U盘，再核对Release里的SHA256。' -ForegroundColor Red
    exit 2
}
if (-not $Destination) { $Destination = Join-Path (Join-Path ([Environment]::GetFolderPath('UserProfile')) 'Downloads') $item.name }
elseif (Test-Path -LiteralPath $Destination -PathType Container) { $Destination = Join-Path $Destination $item.name }
$Destination = [IO.Path]::GetFullPath($Destination)
$parent = Split-Path -Parent $Destination
if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
$part = $Destination + '.part'

function Get-Sha256([string]$path) { return (Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash.ToLowerInvariant() }
function Test-Complete([string]$path) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return $false }
    if ((Get-Item -LiteralPath $path).Length -ne $expectedBytes) { return $false }
    return ((Get-Sha256 $path) -eq $expectedHash)
}
if (Test-Complete $Destination) {
    Write-Host ('已存在并通过校验：' + $Destination) -ForegroundColor Green
    Write-Host ('SHA256: ' + $expectedHash)
    exit 0
}
if (Test-Path -LiteralPath $Destination -PathType Leaf) {
    Write-Host ('目标位置已有同名文件，但大小或SHA256与发布不一致，未覆盖：' + $Destination) -ForegroundColor Red
    Write-Host '请改名/删除它，或换一个 -Destination 后重试。'
    exit 3
}

$release = 'https://github.com/Newbee-byte-web/sonora-score/releases/download/v1.9.4/' + $item.name
$sources = @(
    @{ name = 'GitHub 官方'; url = $release },
    @{ name = 'gh-proxy.com 公共镜像'; url = 'https://gh-proxy.com/' + $release },
    @{ name = 'ghproxy.net 公共镜像'; url = 'https://ghproxy.net/' + $release }
)
Write-Host ('文件：' + $item.name)
Write-Host ('大小：' + $expectedBytes + ' 字节；SHA256：' + $expectedHash)
Write-Host ('保存到：' + $Destination)
Write-Host '备用镜像只提供同一份公开文件；最终以你本机算出的SHA256为准。' -ForegroundColor DarkGray
foreach ($source in $sources) {
    Write-Host ''
    Write-Host ('尝试来源：' + $source.name) -ForegroundColor Cyan
    $curlArgs = @('-L','--fail','--show-error','--retry','4','--retry-delay','3','--connect-timeout','20','--speed-limit','1024','--speed-time','90','--continue-at','-','--output',$part,$source.url)
    & $curl.Source @curlArgs
    $curlExit = $LASTEXITCODE
    if (Test-Complete $part) {
        Move-Item -LiteralPath $part -Destination $Destination -Force
        if (-not (Test-Complete $Destination)) { Remove-Item -LiteralPath $Destination -Force; Write-Host '落盘后复核失败，已删除。' -ForegroundColor Red; exit 5 }
        Write-Host ''
        Write-Host '下载完成，字节数与SHA256均已通过校验。' -ForegroundColor Green
        Write-Host ('文件：' + $Destination)
        Write-Host ('SHA256：' + $expectedHash)
        Write-Host ''
        if ($Mode -eq 'update') {
            Write-Host '用途：先关闭Sonora黑色窗口，把这个更新ZIP全部解压到原v1.9.3的Sonora-Piano文件夹（与Sonora.exe同层），再双击“应用此更新.cmd”。'
        } else {
            Write-Host '下一步：右键这个ZIP →“全部解压缩”到普通文件夹，然后双击Sonora.exe。'
        }
        exit 0
    }
    if (Test-Path -LiteralPath $part) {
        $got = (Get-Item -LiteralPath $part).Length
        if ($got -ge $expectedBytes) {
            Write-Host ('收到 ' + $got + ' 字节但SHA256不匹配；删除这份数据，绝不冒充成功。') -ForegroundColor Red
            Remove-Item -LiteralPath $part -Force
        } else {
            Write-Host ('本次未完成（curl退出码 ' + $curlExit + '），已保留 ' + $got + ' 字节，换来源会从断点继续。') -ForegroundColor Yellow
        }
    } else {
        Write-Host ('该来源未得到文件（curl退出码 ' + $curlExit + '），尝试下一个。') -ForegroundColor Yellow
    }
}
Write-Host ''
Write-Host '所有来源都没有成功完成下载并通过SHA256校验。' -ForegroundColor Red
if (Test-Path -LiteralPath $part) { Write-Host ('未完成的分片保存在：' + $part + '；再次运行此助手可尝试续传。') }
Write-Host '也可从别的网络/网盘/U盘取得同一ZIP，核对上面的SHA256后使用。'
exit 1
