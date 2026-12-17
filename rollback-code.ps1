# 一键回滚：退回到最近的某个历史版本并重启服务，可选连带恢复该版本对应的数据备份。
# 用法：双击 回滚代码.bat 进入交互模式；或带参数执行：
#   powershell -File rollback-code.ps1 -To HEAD~1                回退一个版本
#   powershell -File rollback-code.ps1 -To abc1234 -DataBackup   连带恢复最近一次数据备份
param(
    [string]$To = '',
    [switch]$DataBackup,
    [switch]$ListOnly
)
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$git = Join-Path $root 'runtime\git\cmd\git.exe'
$taskName = 'AI Video Assets Service'
$interactive = [string]::IsNullOrEmpty($To)

function Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }

function Run-Native($exe, $argList) {
    $out = & {
        $ErrorActionPreference = 'Continue'
        & $exe @argList 2>&1
    }
    foreach ($line in $out) { if ($line -is [string]) { Write-Host $line } }
    return $LASTEXITCODE
}

function Restart-Service {
    $patterns = @('serve:app', 'service_launcher.py')
    $procs = Get-CimInstance Win32_Process | Where-Object {
        $cl = [string]$_.CommandLine
        ($_.Name -like 'python*') -and (($patterns | Where-Object { $cl -like "*$_*" }).Count -gt 0)
    }
    foreach ($p in $procs) { Stop-Process -Id $p.ProcessId -Force -Confirm:$false -ErrorAction SilentlyContinue }
    Start-Sleep -Seconds 2
    Start-ScheduledTask -TaskName $taskName
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 3
        try {
            $health = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/health' -TimeoutSec 5
            if ($health.ok) { return $true }
        } catch { }
    }
    return $false
}

# ---------- 1. 展示最近版本 ----------
Step '最近 8 个版本'
$logs = @(& $git -C $root log -8 --format='%h|%ad|%s' --date='format:%Y-%m-%d %H:%M')
$entries = @()
for ($i = 0; $i -lt $logs.Count; $i++) {
    $parts = $logs[$i] -split '\|', 3
    $entries += [pscustomobject]@{ N = $i; Hash = $parts[0]; Date = $parts[1]; Msg = $parts[2] }
}
$entries | ForEach-Object { Write-Host ("  [{0}] {1}  {2}  {3}" -f $_.N, $_.Hash, $_.Date, $_.Msg) }
if ($ListOnly) { exit 0 }

# ---------- 2. 选择目标版本 ----------
if (-not $To) {
    $ans = Read-Host "`n回退到第几条（直接回车 = 1，即上一个版本；0 放弃）"
    if ($ans -eq '' -or $ans -eq '1') { $To = 'HEAD~1' }
    elseif ($ans -eq '0') { Write-Host '已取消。'; exit 0 }
    else { $To = "HEAD~$ans" }
}
$target = (& $git -C $root rev-parse $To 2>$null)
if (-not $target) { Write-Host "[ERROR] 无法解析目标版本 $To。"; exit 1 }
$target = $target.Trim()
$current = (& $git -C $root rev-parse HEAD).Trim()
if ($target -eq $current) { Write-Host '目标版本与当前版本相同，无需回滚。'; exit 0 }
$targetShort = (& $git -C $root log -1 --format='%h %s' $target)

# ---------- 3. 可选：恢复数据备份 ----------
$backupRoot = Join-Path $root 'backups'
$chosenBackup = ''
if (-not $DataBackup -and $interactive) {
    $ans2 = Read-Host '是否同时恢复数据备份（数据库/上传/登录态）？回车=否，输入 y=恢复最近一次'
    if ($ans2 -eq 'y') { $DataBackup = $true }
}
if ($DataBackup) {
    $dirs = @(Get-ChildItem $backupRoot -Directory -Filter 'update-*' -ErrorAction SilentlyContinue | Sort-Object Name -Descending | Select-Object -First 10)
    if ($dirs.Count -eq 0) {
        Write-Host '没有可用的数据备份（backups\update-*），跳过数据恢复。' -ForegroundColor Yellow
    } else {
        $chosenBackup = $dirs[0].FullName
        if ($dirs.Count -gt 1) {
            Write-Host '最近的备份：'
            for ($i = 0; $i -lt $dirs.Count; $i++) { Write-Host ("  [{0}] {1}" -f $i, $dirs[$i].Name) }
            $ans3 = Read-Host '选择哪个备份（回车 = 0，即最近一次）'
            $idx = 0
            if ($ans3 -ne '') { $idx = [int]$ans3 }
            $chosenBackup = $dirs[$idx].FullName
        }
    }
}

# ---------- 4. 确认并执行 ----------
Write-Host ""
Write-Host "当前版本: $current" -ForegroundColor Cyan
Write-Host "回滚目标: $targetShort" -ForegroundColor Cyan
if ($chosenBackup) { Write-Host "数据恢复: $chosenBackup" -ForegroundColor Cyan }
if ($interactive) {
    $ans4 = Read-Host '确认执行回滚？(y = 执行，其他 = 取消)'
    if ($ans4 -ne 'y') { Write-Host '已取消。'; exit 0 }
}

Step '停止服务并回滚代码'
$patterns = @('serve:app', 'service_launcher.py')
$procs = Get-CimInstance Win32_Process | Where-Object {
    $cl = [string]$_.CommandLine
    ($_.Name -like 'python*') -and (($patterns | Where-Object { $cl -like "*$_*" }).Count -gt 0)
}
foreach ($p in $procs) { Stop-Process -Id $p.ProcessId -Force -Confirm:$false -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 2
Run-Native $git @('-C', $root, 'reset', '--hard', $target) | Out-Null

if ($chosenBackup) {
    Step '恢复数据备份'
    $dbBak = Join-Path $chosenBackup 'ai_video_assets.db'
    if (Test-Path $dbBak) {
        # 清理 WAL/SHM 残留，避免旧事务日志覆盖恢复的数据
        foreach ($ext in @('-wal', '-shm')) {
            $f = Join-Path $root "backend\ai_video_assets.db$ext"
            if (Test-Path $f) { Remove-Item $f -Force -Confirm:$false }
        }
        Copy-Item $dbBak (Join-Path $root 'backend\ai_video_assets.db') -Force
        Write-Host '数据库已恢复。'
    }
    foreach ($dir in @('backend\uploads', 'backend\data')) {
        $src = Join-Path $chosenBackup $dir
        if (Test-Path $src) {
            robocopy $src (Join-Path $root $dir) /E /R:1 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null
            Write-Host "目录 $dir 已恢复。"
        }
    }
}

# ---------- 5. 重启并验证 ----------
Step '重启服务'
if (Restart-Service) {
    Write-Host "回滚完成，服务运行正常（目标版本 $($target.Substring(0,7))）。" -ForegroundColor Green
    Write-Host '提示：之后随时可再双击 拉取更新.bat 重新更新到远端最新代码。'
} else {
    Write-Host '[ERROR] 回滚后服务未就绪，请查看 service.log 排查；也可用 回滚代码.bat 选择更早版本。' -ForegroundColor Red
}
