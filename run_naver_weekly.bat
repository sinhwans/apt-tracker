@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

set LOG_FILE=naver_collector.log
set TARGET_FILE=listings_30pyeong.json

echo [%date% %time%] Start naver_listings_only.py >> "%LOG_FILE%"
python naver_listings_only.py >> "%LOG_FILE%" 2>&1
set PY_EXIT=%ERRORLEVEL%
echo [%date% %time%] End naver_listings_only.py (exit=%PY_EXIT%) >> "%LOG_FILE%"

if not %PY_EXIT%==0 (
    echo [%date% %time%] Skip git upload because python script failed. >> "%LOG_FILE%"
    exit /b %PY_EXIT%
)

if not exist "%TARGET_FILE%" (
    echo [%date% %time%] Skip git upload: %TARGET_FILE% not found. >> "%LOG_FILE%"
    exit /b 1
)

echo [%date% %time%] Git stage %TARGET_FILE% >> "%LOG_FILE%"
git add "%TARGET_FILE%" >> "%LOG_FILE%" 2>&1

git diff --cached --quiet
if %ERRORLEVEL%==0 (
    echo [%date% %time%] No changes in %TARGET_FILE%, skip commit and push. >> "%LOG_FILE%"
    exit /b 0
)

echo [%date% %time%] Git commit >> "%LOG_FILE%"
git commit -m "Update %TARGET_FILE%" >> "%LOG_FILE%" 2>&1
if not %ERRORLEVEL%==0 (
    echo [%date% %time%] Git commit failed. >> "%LOG_FILE%"
    exit /b 1
)

echo [%date% %time%] Git pull --rebase >> "%LOG_FILE%"
git pull --rebase >> "%LOG_FILE%" 2>&1
if not %ERRORLEVEL%==0 (
    echo [%date% %time%] Git pull --rebase failed (check conflict in repo). >> "%LOG_FILE%"
    exit /b 1
)

echo [%date% %time%] Git push >> "%LOG_FILE%"
git push >> "%LOG_FILE%" 2>&1
if not %ERRORLEVEL%==0 (
    echo [%date% %time%] Git push failed. >> "%LOG_FILE%"
    exit /b 1
)

echo [%date% %time%] Git upload completed successfully. >> "%LOG_FILE%"
exit /b 0
