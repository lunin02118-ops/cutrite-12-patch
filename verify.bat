@echo off
chcp 65001 >nul
setlocal
echo ============================================================================
echo   ПРОВЕРКА ЦЕЛОСТНОСТИ CUT RITE V12 (Нативный режим, без Python)
echo ============================================================================
echo.

start "" /wait /b "%~dp0Setup.exe" /VERIFY %*
set "EC=%ERRORLEVEL%"
echo.
echo %* | findstr /i /c:"/NOPAUSE" >nul || pause
exit /b %EC%