@echo off
rem Starts the launcher without leaving a console window open.
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" main.py %*
