@echo off
setlocal
cd /d "%~dp0"
set "SVM_PYTHON=python"
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "SVM_PYTHON=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if defined VIRTUAL_ENV set "SVM_PYTHON=%VIRTUAL_ENV%\Scripts\python.exe"
if exist ".venv\Scripts\python.exe" set "SVM_PYTHON=.venv\Scripts\python.exe"
"%SVM_PYTHON%" -B -X utf8 research\auto-layers\app.py --open --port 0 %*
if errorlevel 1 pause
