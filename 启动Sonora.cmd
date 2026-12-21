@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
title Sonora 声谱 - 本地服务
if not exist ".venv\Scripts\python.exe" (
  echo 找不到 .venv\Scripts\python.exe。
  echo 请在项目根目录先准备已有依赖的 python 虚拟环境（见 requirements.txt）。
  pause
  exit /b 1
)
echo.
echo   Sonora 声谱 · 本地服务
echo   启动后浏览器会打开 http://127.0.0.1:8765/web/
echo   关闭这个窗口或按 Ctrl+C 即可停止。
echo.
".venv\Scripts\python.exe" "web\bridge_server.py" --open
echo.
echo Sonora 服务已停止。
pause
