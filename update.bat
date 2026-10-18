@echo off
rem Update app code from GitHub - data files are never touched (ASCII only)
cd /d "%~dp0"
echo === Updating code from GitHub (data files are NOT touched) ===
python updater.py
echo.
pause
