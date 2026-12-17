@echo off
title AI Video Assets - Rollback
cd /d "%~dp0"
echo ============================================================
echo   AI Video Assets - 回滚到历史版本并重启服务
echo   （可选连带恢复更新前的数据备份，不丢业务数据）
echo ============================================================
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0rollback-code.ps1"
echo.
pause
