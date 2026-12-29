@echo off
setlocal enabledelayedexpansion
title Sorour Logistics ERP - Live Launcher

set "ROOT_DIR=%~dp0"
cd /d "%ROOT_DIR%"

:: Backend port. The installed production app uses 28080: on a machine that also runs it,
:: set PORT to another value first, e.g.  set PORT=28090
if not defined PORT set PORT=28080

echo ===============================================================================
echo        Sorour Logistics ERP - Live System Launcher
echo ===============================================================================
echo.

:: 1. Verify Python
echo [1/4] Checking Python environment...
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not in PATH.
    echo Please install Python 3.12+ and add it to system PATH.
    pause
    exit /b 1
)
echo       [OK] Python is available.

:: 2. Only the backend owns the protected startup upgrade.
echo [2/4] Checking Backend API Server on port %PORT%...
set "RELEASE_DIR=%ROOT_DIR%frontend\build\windows\x64\runner\Release"
set "CLIENT_EXE=%RELEASE_DIR%\frontend.exe"
call "%ROOT_DIR%scripts\check_backend_port.bat" "%CLIENT_EXE%"
if errorlevel 2 exit /b 1
if not errorlevel 1 (
    echo       [+] Starting FastAPI backend on http://127.0.0.1:%PORT%...
    start "SorourLogistics Backend" /min python -m uvicorn main:app --host 127.0.0.1 --port %PORT% --reload
)

:: A listening port is insufficient. Do not announce success or open the client
:: while the backend is in maintenance, unreachable or still upgrading.
echo [3/4] Waiting for the backend database health check...
python -m scripts.wait_for_backend --port "%PORT%"
if errorlevel 1 (
    echo [ERROR] Database startup was not confirmed. Check the backend log.
    exit /b 1
)
echo       [OK] Backend database is ready.

:: 4. Launch Flutter Windows Desktop App
echo [4/4] Launching Sorour Logistics Desktop Client...
:: USE_RELEASE_EXE comes from check_backend_port.bat (1 only on PORT 28080: the prebuilt exe always talks to 28080)
if "%USE_RELEASE_EXE%"=="1" (
    start "" /D "%RELEASE_DIR%" "%CLIENT_EXE%"
    echo       [OK] Desktop application started successfully!
) else (
    echo       [INFO] Launching with Flutter engine against http://127.0.0.1:%PORT%...
    start "Sorour Logistics Desktop" /D "%ROOT_DIR%frontend" cmd /c "flutter run -d windows --dart-define=IMPORTFLOW_SERVER_URL=http://127.0.0.1:%PORT%"
)

echo.
echo ===============================================================================
echo    Sorour Logistics ERP is LIVE!
echo    - Backend API: http://127.0.0.1:%PORT%
echo    - API Docs:    http://127.0.0.1:%PORT%/docs
echo ===============================================================================
ping 127.0.0.1 -n 4 >nul 2>&1
exit /b 0
