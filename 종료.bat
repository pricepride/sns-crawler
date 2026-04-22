@echo off
chcp 65001 >nul
echo SNS Crawler 종료 중...
taskkill /f /im python.exe /fi "WINDOWTITLE eq *app.py*" 2>nul
for /f "tokens=5" %%p in ('netstat -ano ^| findstr :5051') do (
    taskkill /f /pid %%p 2>nul
)
echo ✅ 종료 완료
timeout /t 2 /nobreak >nul
