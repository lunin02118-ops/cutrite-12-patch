@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ============================================================================
echo   Cut Rite Modular V12 - Тихая установка (Sawteq B-200 Edition)
echo ============================================================================
echo.

start "" /wait /b "%~dp0Setup.exe" /SILENT %*
set "EC=%ERRORLEVEL%"

echo.
if not "%EC%"=="0" goto :FAIL
echo ============================================================================
echo   Установка Cut Rite V12 завершена успешно!
echo   - Запуск программы: Desktop\Cut Rite V12.lnk
echo   - Конвейер раскроя: Desktop\Раскрой заказа (Cut Rite V12).lnk
echo ============================================================================
goto :DONE

:FAIL
echo [!] Установка завершилась с ошибкой (код %EC%).

:DONE
echo.
echo %* | findstr /i /c:"/NOPAUSE" >nul || pause
exit /b %EC%