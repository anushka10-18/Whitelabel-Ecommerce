@echo off
setlocal EnableExtensions
title Store - Starting
cd /d "%~dp0"

set PYTHONHOME=
set PYTHONPATH=

set "PYEXE="
where py >nul 2>&1
if not errorlevel 1 set "PYEXE=py"
if not defined PYEXE (
    where python >nul 2>&1
    if not errorlevel 1 set "PYEXE=python"
)
if not defined PYEXE (
    echo ERROR: Python was not found. Install Python 3.10+ and run this file again.
    pause
    exit /b 1
)

if not exist "venv\Scripts\python.exe" (
    echo [1/6] Creating Python environment...
    %PYEXE% -m venv venv || goto FAIL
)
set "VPY=venv\Scripts\python.exe"

echo [2/6] Installing packages (Django + Pillow)...
"%VPY%" -m pip install --disable-pip-version-check -q -r requirements.txt || goto FAIL

echo [3/6] Preparing settings...
"%VPY%" setup_env.py || goto FAIL

echo [4/6] Preparing database...
"%VPY%" manage.py migrate || goto FAIL

echo [5/6] Checking store owner account...
"%VPY%" manage.py shell -c "from django.contrib.auth.models import User; import sys; sys.exit(0 if User.objects.filter(is_superuser=True).exists() else 3)"
if errorlevel 3 (
    echo.
    echo No store owner account yet. Please create one now.
    "%VPY%" manage.py createsuperuser || goto FAIL
    echo.
    choice /C YN /M "Load the AURA demo catalogue so you can try the store"
    if not errorlevel 2 "%VPY%" seed_data.py
)

"%VPY%" manage.py check_razorpay
echo [6/6] Starting the store at http://127.0.0.1:8000/
start "" "http://127.0.0.1:8000/"
"%VPY%" manage.py runserver 127.0.0.1:8000
goto END

:FAIL
echo.
echo Something went wrong. Read the message above.
pause
exit /b 1

:END
