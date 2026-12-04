@echo off
setlocal
set ROOT=%~dp0
set PORT=%SCHEDULER_PORT%
if "%PORT%"=="" set PORT=8000
echo Starting Class Scheduler v2 on http://127.0.0.1:%PORT% ...
"%ROOT%backend\.venv\Scripts\python.exe" "%ROOT%backend\run.py" --port %PORT%
