@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === نصب پیش‌نیازها (فقط بار اول طول می‌کشد) ===
pip install -r requirements.txt >nul 2>&1
echo === اجرای اپ نمره کیفی ===
python -m streamlit run app.py
pause
