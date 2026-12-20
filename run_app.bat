@echo off
setlocal
cd /d "%~dp0"
title Attendance - Development
chcp 65001 >nul
"venv\Scripts\python.exe" -X utf8 "src\main.py"
if errorlevel 1 pause
