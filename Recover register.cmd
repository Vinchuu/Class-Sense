@echo off
setlocal
cd /d "%~dp0"
set "PY=venv\Scripts\python.exe"
if exist "runtime\python.exe" set "PY=runtime\python.exe"
"%PY%" -E -s -B -X utf8 scripts\recover_register.py
if errorlevel 1 pause
