@echo off
chcp 65001 >nul
cd /d "%~dp0"

REM 가상환경이 있으면 활성화
if exist ".venv\Scripts\activate.bat" (
    call ".venv\Scripts\activate.bat"
) else if exist "venv\Scripts\activate.bat" (
    call "venv\Scripts\activate.bat"
)

REM 여기에 공공데이터포털 인증키를 넣거나, 시스템 환경변수(MOLIT_SERVICE_KEY)를 사용하세요.
if "%MOLIT_SERVICE_KEY%"=="" (
    set "MOLIT_SERVICE_KEY=1472981687f5e66f317a7bb8e4db20057f653b5f8012684a619fb95d38325d06"
)

echo ==================================================
echo [1/3] 네이버 매물 수집 실행 (naver_listings_only.py)
echo ==================================================
python -u naver_listings_only.py
if errorlevel 1 (
    echo [ERROR] naver_listings_only.py 실행 중 오류가 발생했습니다. 이후 작업을 모두 중단합니다.
    pause
    exit /b 1
)

echo.
echo ==================================================
echo [2/3] 국토부 실거래가 수집 실행 (fetch_real_tx.py)
echo ==================================================
python -u fetch_real_tx.py
if errorlevel 1 (
    echo [ERROR] fetch_real_tx.py 실행 중 오류가 발생했습니다. 이후 작업을 모두 중단합니다.
    pause
    exit /b 1
)

echo.
echo ==================================================
echo [3/3] JSON 결과 파일 GitHub 일괄 업로드
echo ==================================================
powershell -NoProfile -Command "$d = Get-Date -Format 'yyyy-MM-dd'; ('{\"updated_at\":\"' + $d + '\"}') | Set-Content -Path 'meta.json' -Encoding UTF8"
git add listings_30pyeong.json real_transactions.json meta.json
git commit -m "Update 30pyeong listings and real transactions (%date%)"
git push

echo.
echo [DONE] 모든 작업이 완료되었습니다.
pause
