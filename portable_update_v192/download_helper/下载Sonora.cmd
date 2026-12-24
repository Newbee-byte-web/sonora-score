@echo off
chcp 65001 >nul
title Sonora 下载助手
echo Sonora v1.9.2 下载助手 - 固定HTTPS来源，下载后核对SHA256
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0Sonora-下载助手.ps1"
set "SONORA_DL_RESULT=%errorlevel%"
echo.
if not "%SONORA_DL_RESULT%"=="0" echo 下载没有完成，请阅读上面的原因；没有把未通过校验的文件当作成功。
pause
exit /b %SONORA_DL_RESULT%
