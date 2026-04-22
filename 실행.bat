@echo off
chcp 65001 >nul
echo ================================================
echo   SNS Crawler Dashboard
echo ================================================
echo.

cd /d "%~dp0"

REM 패키지 설치
echo [1/3] 패키지 확인 중...
d:/Claude/.venv/Scripts/pip.exe install flask flask-cors instaloader youtube-search-python tweepy apscheduler requests playwright ntscraper openpyxl >nul 2>&1

REM playwright 브라우저 설치 (TikTok 크롤링용)
echo [2/3] Playwright 브라우저 설치 중 (최초 1회)...
d:/Claude/.venv/Scripts/playwright.exe install chromium >nul 2>&1

echo [3/3] 서버 시작 중... (포트 5051)
echo.
echo  대시보드: http://localhost:5051
echo  종료:    Ctrl+C
echo ================================================
echo.

start "" timeout /t 2 /nobreak >nul && start http://localhost:5051
d:/Claude/.venv/Scripts/python.exe app.py

pause
