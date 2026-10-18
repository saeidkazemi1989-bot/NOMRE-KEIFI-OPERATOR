@echo off
chcp 65001 >nul
title Nomre Keifi Dashboard
cd /d "%~dp0"
echo === Installing Python dependencies (one-time / after update) ===
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo [ERROR] pip install failed. Check internet connection or Python.
    pause
    exit /b 1
)
echo === Starting dashboard ===
python run_web.py
pause
