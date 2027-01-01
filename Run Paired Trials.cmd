@echo off
setlocal
cd /d "%~dp0"
set "CLASSSENSE_LIGHT=1"
set "OPENBLAS_NUM_THREADS=1"
set "python=runtime\python.exe"
if not exist "%python%" set "python=venv\Scripts\python.exe"
"%python%" -E -s -B -X utf8 scripts\paired_trials.py
set "result=%errorlevel%"
if /i not "%~1"=="--check" pause
exit /b %result%
