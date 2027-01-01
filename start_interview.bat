@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto setup
py -3.11 -m venv .venv
if not errorlevel 1 goto setup
py -3.12 -m venv .venv
if not errorlevel 1 goto setup
python -m venv .venv
if errorlevel 1 goto fail
:setup
set "PY=.venv\Scripts\python.exe"
if exist ".venv\studio-ready" goto launch
echo Installing the full interview application. Please keep this window open.
"%PY%" -m pip install --upgrade pip
if errorlevel 1 goto fail
"%PY%" -m pip install -r requirements.txt
if errorlevel 1 goto fail
"%PY%" media_setup.py
if errorlevel 1 goto fail
echo ready>".venv\studio-ready"
:launch
"%PY%" launch.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Setup or launch failed. Review the error above and see README.md.
pause
exit /b 1
