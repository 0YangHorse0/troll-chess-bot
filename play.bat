@echo off
cd /d "%~dp0"
.venv\Scripts\python.exe play.py %*
pause
