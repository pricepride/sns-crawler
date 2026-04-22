@echo off
chcp 65001 >nul
echo ================================================
echo   SNS Crawler — 자동화 설정
echo ================================================
echo.

set "SCRIPT_DIR=%~dp0"
set "VBS=%SCRIPT_DIR%launcher_silent.vbs"
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "TASK_NAME=SNS_Crawler_AutoStart"

echo [선택] 자동화 방법을 선택하세요:
echo.
echo   1. Windows 시작 시 자동 실행 (Startup 폴더)
echo   2. Windows 작업 스케줄러 등록 (부팅 후 1분)
echo   3. 둘 다 설치
echo   4. 자동 시작 제거
echo.
set /p "choice=번호 입력 (1/2/3/4): "

if "%choice%"=="1" goto startup_only
if "%choice%"=="2" goto task_only
if "%choice%"=="3" goto both
if "%choice%"=="4" goto remove
goto end

:startup_only
echo.
echo [설치] Startup 폴더에 바로가기 추가 중...
copy /Y "%VBS%" "%STARTUP%\SNS_Crawler.vbs" >nul
echo  ✅ 완료: Windows 시작 시 자동 실행됩니다.
goto done

:task_only
echo.
echo [설치] 작업 스케줄러에 등록 중...
schtasks /create /f /tn "%TASK_NAME%" ^
  /tr "wscript.exe \"%VBS%\"" ^
  /sc onlogon ^
  /delay 0001:00 ^
  /rl highest
echo  ✅ 완료: 로그인 후 1분 뒤 자동 시작됩니다.
goto done

:both
echo.
echo [설치] 두 가지 모두 설치 중...
copy /Y "%VBS%" "%STARTUP%\SNS_Crawler.vbs" >nul
schtasks /create /f /tn "%TASK_NAME%" ^
  /tr "wscript.exe \"%VBS%\"" ^
  /sc onlogon ^
  /delay 0001:00 ^
  /rl highest
echo  ✅ 완료: Startup + Task Scheduler 모두 등록됨
goto done

:remove
echo.
echo [제거] 자동 시작 설정 제거 중...
del /f /q "%STARTUP%\SNS_Crawler.vbs" 2>nul
schtasks /delete /f /tn "%TASK_NAME%" 2>nul
echo  ✅ 완료: 자동 시작 제거됨
goto done

:done
echo.
echo ================================================
echo   지금 바로 실행하시겠습니까?
set /p "run=지금 시작 (Y/N): "
if /i "%run%"=="Y" (
    echo.
    echo [실행] 백그라운드로 크롤러 시작 중...
    wscript.exe "%VBS%"
    timeout /t 2 /nobreak >nul
    start http://localhost:5051
    echo  ✅ 크롤러가 백그라운드에서 실행 중입니다.
    echo  🌐 대시보드: http://localhost:5051
)

:end
echo.
pause
