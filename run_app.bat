@echo off
rem Quality Score app launcher (ASCII only - Persian text breaks cmd.exe)
cd /d "%~dp0"

echo === Step 1/2: Installing requirements (first run may take a few minutes) ===
python -m pip install -r requirements.txt
if errorlevel 1 goto pipfail

echo.
echo === Step 2/2: Starting the app - your browser will open automatically ===
python -m streamlit run app.py
goto end

:pipfail
echo.
echo [ERROR] pip install failed. Check your internet connection, or run manually:
echo    python -m pip install -r requirements.txt
echo.
:end
pause
