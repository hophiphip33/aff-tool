# Dong bo code cua tool voi GitHub: luu thay doi -> lay ban moi -> gui len.
# Khong dung --force, khong xoa thay doi. Trung nhau thi dung lai va bao.
param([switch]$Quiet)
$ErrorActionPreference = 'Continue'
$Root = $PSScriptRoot
$env:GIT_TERMINAL_PROMPT = '0'
if ($Quiet) { $env:GCM_INTERACTIVE = 'never' }
$LogDir = Join-Path $Root 'logs'
$Marker = Join-Path $LogDir 'DONG_BO_BI_TRUNG.txt'
New-Item -ItemType Directory -Force $LogDir | Out-Null

function Write-SyncLog([string]$Text) {
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $Text"
    Add-Content -LiteralPath (Join-Path $LogDir 'dong_bo.log') -Value $line -Encoding UTF8
    if (-not $Quiet) { Write-Host $line }
}
function Invoke-Git([string[]]$GitArgs) {
    $script:GitOut = (& git -C $Root @GitArgs 2>&1 | ForEach-Object { "$_" }) -join "`n"
    return $LASTEXITCODE
}
function Stop-Sync([string]$Text, [int]$Code) { Write-SyncLog $Text; exit $Code }

if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Stop-Sync 'LOI: may nay chua cai Git.' 1 }
if (-not (Test-Path (Join-Path $Root '.git'))) { Stop-Sync 'LOI: chua chay cai_dong_bo.bat.' 1 }

# Tool dang lam video thi khong doi code giua chung.
$lock = Join-Path $Root 'cache\muse_dang_dung.lock'
if (Test-Path $lock) {
    $lockPid = 0
    [void][int]::TryParse("$(Get-Content -LiteralPath $lock -TotalCount 1)".Trim(), [ref]$lockPid)
    if ($lockPid -gt 0 -and (Get-Process -Id $lockPid -ErrorAction SilentlyContinue)) {
        Stop-Sync 'Tool dang chay Muse, de lan sau dong bo.' 0
    }
}
if ((Test-Path (Join-Path $Root '.git\rebase-merge')) -or (Test-Path (Join-Path $Root '.git\rebase-apply'))) {
    Stop-Sync 'LOI: lan dong bo truoc con dang do, can nguoi xu ly.' 2
}

if ((Invoke-Git @('add', '-A')) -ne 0) { Stop-Sync "LOI add: $GitOut" 1 }
# Chan file bi mat, du .gitignore co bi sua.
[void](Invoke-Git @('ls-files', '--', '.env', '.muse_profile*'))
if ($GitOut) { [void](Invoke-Git @('reset', '-q')); Stop-Sync 'LOI: file bi mat (.env / .muse_profile) bi dua vao danh sach gui. Da dung, chua gui gi.' 3 }
[void](Invoke-Git @('diff', '--cached', '--quiet'))
if ($LASTEXITCODE -eq 1) {
    if ((Invoke-Git @('commit', '-q', '-m', "Tu dong luu tu $env:COMPUTERNAME $(Get-Date -Format 'yyyy-MM-dd HH:mm')")) -ne 0) { Stop-Sync "LOI commit: $GitOut" 1 }
    Write-SyncLog 'Da luu thay doi tren may nay.'
}

if ((Invoke-Git @('fetch', '-q', 'origin', 'main')) -ne 0) { Stop-Sync "Chua ket noi duoc GitHub, lan sau thu lai: $GitOut" 1 }
if ((Invoke-Git @('rebase', 'origin/main')) -ne 0) {
    $why = $GitOut
    [void](Invoke-Git @('rebase', '--abort'))
    $first = -not (Test-Path $Marker)
    Set-Content -LiteralPath $Marker -Value "Hai may cung sua mot cho. Khong mat gi, nhung can gop tay.`r`n$why" -Encoding UTF8
    Write-SyncLog 'BI TRUNG: hai may cung sua mot cho. Code may nay giu nguyen, chua gui len.'
    if ($Quiet -and $first) {
        [void](New-Object -ComObject WScript.Shell).Popup('Hai may cung sua mot cho trong code. Khong mat gi. Hay nho Claude gop lai.', 60, 'Dong bo aff_tool', 48)
    }
    exit 2
}
[void](Invoke-Git @('rev-list', '--count', 'origin/main..HEAD'))
if ($GitOut -ne '0') {
    if ((Invoke-Git @('push', '-q', 'origin', 'HEAD:main')) -ne 0) { Stop-Sync "Chua gui duoc, lan sau thu lai: $GitOut" 1 }
    Write-SyncLog 'Da gui code len GitHub.'
}
# Web App Up Video nam canh tool (..\app-video-ai): git rieng, nhanh app-video-ai trong cung kho GitHub.
# Server ..\local-video-api co key va phien dang nhap: khong dong bo.
$ToolRoot = $Root
$Web = 'app-video-ai'
$Root = Join-Path (Split-Path $ToolRoot -Parent) $Web
if (Test-Path (Join-Path $Root '.git')) {
    [void](Invoke-Git @('rev-parse', '--abbrev-ref', 'HEAD'))
    if ($GitOut -ne $Web) { Stop-Sync "$Web`: khong o dung nhanh, bo qua." 1 }
    if ((Invoke-Git @('add', '-A')) -ne 0) { Stop-Sync "$Web`: LOI add: $GitOut" 1 }
    [void](Invoke-Git @('diff', '--cached', '--quiet'))
    if ($LASTEXITCODE -eq 1 -and (Invoke-Git @('commit', '-q', '-m', "Tu dong luu tu $env:COMPUTERNAME $(Get-Date -Format 'yyyy-MM-dd HH:mm')")) -ne 0) { Stop-Sync "$Web`: LOI commit: $GitOut" 1 }
    if ((Invoke-Git @('fetch', '-q', 'origin', $Web)) -ne 0) { Stop-Sync "$Web`: chua lay duoc ban tren GitHub: $GitOut" 1 }
    if ((Invoke-Git @('rebase', "origin/$Web")) -ne 0) {
        [void](Invoke-Git @('rebase', '--abort'))
        Stop-Sync "$Web`: BI TRUNG, hai may cung sua mot cho. Code may nay giu nguyen, nho Claude gop lai." 2
    }
    [void](Invoke-Git @('rev-list', '--count', "origin/$Web..HEAD"))
    if ($GitOut -ne '0') {
        if ((Invoke-Git @('push', '-q', 'origin', "HEAD:$Web")) -ne 0) { Stop-Sync "$Web`: chua gui duoc: $GitOut" 1 }
        Write-SyncLog "$Web`: da gui len GitHub."
    }
}
$Root = $ToolRoot
if (Test-Path $Marker) { Remove-Item -LiteralPath $Marker }
if (-not $Quiet) { Write-SyncLog 'Xong: may nay da giong ban tren GitHub.' }
exit 0
