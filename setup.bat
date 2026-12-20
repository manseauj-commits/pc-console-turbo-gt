@echo off
cd /d "%~dp0"
if not exist .venv python -m venv .venv
.venv\Scripts\python -m pip install -q -r requirements.txt
.venv\Scripts\python shortcuts.py
echo.
echo Setup done. Start the launcher from the "PC Console Turbo GT" shortcut or the Start menu.
pause
