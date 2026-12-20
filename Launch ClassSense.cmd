@echo off
setlocal
cd /d "%~dp0"
if not exist "runtime\python.exe" (
  call run_app.bat
  exit /b
)
"runtime\python.exe" -E -s -B -X utf8 "src\main.py"
if errorlevel 1 pause
