@echo off
title AI Video Assets - Pull Updates
cd /d "%~dp0"
echo ============================================================
echo   AI Video Assets - 从远端拉取代码更新并重启服务
echo   （自动备份数据库/上传文件/登录态，不动基础数据）
echo ============================================================
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0update-from-git.ps1"
echo.
pause
