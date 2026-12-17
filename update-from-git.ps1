# 从远端仓库拉取最新代码并安全重启服务（不动基础数据）。
# 用法：双击 拉取更新.bat，或在 PowerShell 中执行本脚本。
# 安全机制：更新前自动备份数据；更新后健康检查不过则自动回滚到更新前版本。
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$git = Join-Path $root 'runtime\git\cmd\git.exe'
$venvPy = Join-Path $root '.venv\Scripts\python.exe'
$npm = Join-Path $root 'runtime\node\npm.cmd'
$frontend = Join-Path $root 'frontend'
$taskName = 'AI Video Assets Service'

if (-not (Test-Path $git)) { Write-Host '[ERROR] 找不到 runtime\git，请先在本机准备 Git。'; exit 1 }

function Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }

# 原生命令安全执行：屏蔽 PowerShell 5.1 对 stderr 的误中断，返回退出码
function Run-Native($exe, $argList) {
    $out = & {
        $ErrorActionPreference = 'Continue'
        & $exe @argList 2>&1
    }
    foreach ($line in $out) { if ($line -is [string]) { Write-Host $line } }
    return $LASTEXITCODE
}

# 重启常驻服务（结束旧进程再拉起），并做健康检查，返回是否就绪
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

# ---------- 1. 备份基础数据（数据库 / 上传文件 / 抖音登录态） ----------
Step '备份基础数据'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$backupDir = Join-Path $root "backups\update-$stamp"
New-Item -ItemType Directory -Path $backupDir -Force | Out-Null

# 数据库：优先用 SQLite 在线备份（事务一致，含未落盘内容），失败退回文件复制
$dbSrc = Join-Path $root 'backend\ai_video_assets.db'
$dbDst = Join-Path $backupDir 'ai_video_assets.db'
if (Test-Path $dbSrc) {
    $dbOk = $false
    try {
        $code = Run-Native $venvPy @('-c', 'import sqlite3,sys; s=sqlite3.connect(sys.argv[1]); d=sqlite3.connect(sys.argv[2]); s.backup(d); d.close(); s.close()', $dbSrc, $dbDst)
        $dbOk = ($code -eq 0) -and (Test-Path $dbDst)
    } catch { }
    if (-not $dbOk) {
        try { Copy-Item -Path $dbSrc -Destination $dbDst -Force }
        catch { Write-Host "[WARN] 数据库备份失败（可能被占用）：$($_.Exception.Message)" -ForegroundColor Yellow }
    }
}

# 目录：robocopy 尽力而为，跳过被登录浏览器占用的文件（代码更新不会触碰这些数据）
foreach ($dir in @('backend\uploads', 'backend\data')) {
    $src = Join-Path $root $dir
    if (Test-Path $src) {
        $dest = Join-Path $backupDir $dir
        robocopy $src $dest /E /R:1 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null
        if ($LASTEXITCODE -ge 8) {
            Write-Host "[WARN] 目录 $dir 部分文件未能备份（可能被占用），不影响代码更新。" -ForegroundColor Yellow
        }
    }
}
Write-Host "已备份到 backups\update-$stamp"

# ---------- 2. 拉取代码 ----------
Step '拉取远端最新代码'
Run-Native $git @('-C', $root, 'fetch', 'origin') | Out-Null
$local = (& $git -C $root rev-parse HEAD).Trim()
$remote = (& $git -C $root rev-parse origin/main).Trim()
if ($local -eq $remote) {
    Write-Host '代码已是最新，无需更新，服务不做任何变动。'
    # 本地与远端一致时，仍把局域网镜像补齐（可能是别处直接推过 GitHub）
    Run-Native $git @('-C', $root, 'push', 'lan', 'main') | Out-Null
    exit 0
}

$changed = @(& $git -C $root diff --name-only $local $remote)
if ((Run-Native $git @('-C', $root, 'pull', '--ff-only', 'origin', 'main')) -ne 0) {
    Write-Host '[ERROR] 拉取失败（本地可能有未提交改动，请先处理）。本次未做任何变更。'
    exit 1
}
# 同步到局域网镜像备份
Run-Native $git @('-C', $root, 'push', 'lan', 'main') | Out-Null

# ---------- 3. 按需更新依赖 ----------
if ($changed -contains 'backend/requirements.txt') {
    Step '后端依赖有变化，更新虚拟环境'
    Run-Native $venvPy @('-m', 'pip', 'install', '-r', (Join-Path $root 'backend\requirements.txt'), '-q') | Out-Null
}

$frontendChanged = $false
foreach ($f in $changed) { if ($f -like 'frontend/*' -and $f -notlike 'frontend/dist/*') { $frontendChanged = $true } }
if ($frontendChanged) {
    Step '前端源码有变化，重建前端'
    if ($changed -contains 'frontend/package.json') {
        Run-Native $npm @('--prefix', $frontend, 'install', '--no-audit', '--no-fund') | Out-Null
    }
    $assets = Join-Path $frontend 'dist\assets'
    if (Test-Path $assets) { Remove-Item -Path $assets -Recurse -Force -Confirm:$false }
    Run-Native $npm @('--prefix', $frontend, 'run', 'build') | Out-Null
}

# ---------- 4. 重启服务并做健康检查 ----------
Step '重启常驻服务'
Step '等待服务就绪'
$ok = Restart-Service

if ($ok) {
    Write-Host '更新完成，服务运行正常。' -ForegroundColor Green
    exit 0
}

# ---------- 5. 自动回滚 ----------
Write-Host '[WARN] 更新后服务未就绪，正在自动回滚到更新前版本…' -ForegroundColor Yellow
Run-Native $git @('-C', $root, 'reset', '--hard', $local) | Out-Null
Step '回滚完成，重启服务'
if (Restart-Service) {
    Write-Host "已自动回滚到更新前版本（$($local.Substring(0,7))），服务恢复正常。" -ForegroundColor Green
    Write-Host '请把本次更新的问题反馈给提交人，修复后重新推送。'
} else {
    Write-Host '[ERROR] 回滚后服务仍未就绪，请人工查看 service.log 排查。' -ForegroundColor Red
    Write-Host "回滚目标版本：$local；可用 回滚代码.bat 选择更早的版本。"
}
