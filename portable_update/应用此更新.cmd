@echo off
chcp 65001 >nul
title Sonora v1.9.1 更新
echo 离线安装 v1.9.1 小更新（仅用于已解压的 v1.9.0 便携版）
echo 请保持本窗口打开，更新过程中不要启动 Sonora。
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0ApplySonoraUpdate.ps1"
set "SONORA_UPDATE_RESULT=%errorlevel%"
echo.
if not "%SONORA_UPDATE_RESULT%"=="0" echo 更新没有完成，请阅读上面的原因；原版仍可继续使用。
pause
exit /b %SONORA_UPDATE_RESULT%
