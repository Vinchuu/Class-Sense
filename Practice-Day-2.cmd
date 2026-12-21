@echo off
setlocal
cd /d "%~dp0"
set "python=runtime\python.exe"
if not exist "%python%" set "python=venv\Scripts\python.exe"
"%python%" -E -s -B -X utf8 scripts\day_one.py --day-two %*
if errorlevel 1 pause
