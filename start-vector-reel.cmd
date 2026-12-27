@echo off
setlocal
set "SVM_MOVIE=%~f1"
cd /d "%~dp0"
set "SVM_PYTHON=python"
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "SVM_PYTHON=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if defined VIRTUAL_ENV set "SVM_PYTHON=%VIRTUAL_ENV%\Scripts\python.exe"
if exist ".venv\Scripts\python.exe" set "SVM_PYTHON=%~dp0.venv\Scripts\python.exe"
if defined SVM_MOVIE (
  "%SVM_PYTHON%" -B -X utf8 research\auto-layers\reel.py --video "%SVM_MOVIE%" --open
) else (
  "%SVM_PYTHON%" -B -X utf8 research\auto-layers\reel.py --pick --open
)
if errorlevel 1 pause
