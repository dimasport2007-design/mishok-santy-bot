@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo   Starting @mishok_santy_bot (Local Server)
echo   Close this window or press Ctrl+C to stop
echo ============================================
.\.venv\Scripts\python.exe run.py
pause
