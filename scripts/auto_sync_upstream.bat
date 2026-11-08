@echo off
setlocal
cd /d "%~dp0\.."

:: Check if git is available
git --version >nul 2>&1
if errorlevel 1 exit /b 0

:: Only sync if we are on branch main and working tree is clean
for /f "tokens=*" %%b in ('git rev-parse --abbrev-ref HEAD 2^>nul') do set "CURRENT_BRANCH=%%b"
if not "%CURRENT_BRANCH%"=="main" exit /b 0

for /f "tokens=*" %%s in ('git status --porcelain 2^>nul') do (
    :: Uncommitted changes exist, skip auto-sync to avoid merge conflicts
    exit /b 0
)

:: Quick network fetch from company (timeout/fail gracefully)
echo [0/3] Checking upstream sync with importflow (company/main)...
git fetch company main --quiet --prune >nul 2>&1
if errorlevel 1 (
    echo [INFO] Upstream check skipped (offline or unreachable).
    exit /b 0
)

:: Compare commit hashes
for /f "tokens=*" %%a in ('git rev-parse HEAD 2^>nul') do set "LOCAL_HEAD=%%a"
for /f "tokens=*" %%b in ('git rev-parse company/main 2^>nul') do set "COMPANY_HEAD=%%b"

if "%LOCAL_HEAD%"=="%COMPANY_HEAD%" (
    echo [OK] Up to date with importflow upstream.
    exit /b 0
)

:: Merge new upstream commits if available
git merge company/main --ff-only --quiet >nul 2>&1
if not errorlevel 1 (
    echo [UPDATE] New updates received from importflow.
    git push origin main --quiet >nul 2>&1
    if not errorlevel 1 (
        echo [OK] Successfully backed up to your personal repository.
    )
) else (
    echo [INFO] Custom local commits present; fast-forward skipped safely.
)

exit /b 0
