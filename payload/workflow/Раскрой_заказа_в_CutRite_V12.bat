@echo off
chcp 65001 >nul
setlocal
set "CUTRITE_V12_DIR=C:\V12"
echo ============================================================================
echo   РАСКРОЙ ЗАКАЗА В CUT RITE V12 (HOMAG Sawteq B-200 / CADmatic 4)
echo ============================================================================

set "EXIT_RC=0"
set "INPUT_FILE=%~1"
if "%INPUT_FILE%"=="" goto ASK_ORDER

echo Получен файл: %INPUT_FILE%
for %%F in ("%INPUT_FILE%") do (
    set "ORDER_NAME=%%~nF"
    set "INPUT_EXT=%%~xF"
    set "INPUT_DIR=%%~dpF"
    set "INPUT_NAME=%%~nxF"
)
if /i "%INPUT_EXT%"==".b3d" goto RUN_MODEL_PY
if /i "%INPUT_EXT%"==".json" goto RUN_MODEL_PY
if /i "%INPUT_EXT%"==".ptx" goto RUN_MODEL_PY
copy /y "%INPUT_FILE%" "%CUTRITE_V12_DIR%\Work\IMPORT\%INPUT_NAME%" >nul
if exist "%INPUT_DIR%%ORDER_NAME%.bdx" (
    copy /y "%INPUT_DIR%%ORDER_NAME%.bdx" "%CUTRITE_V12_DIR%\Work\IMPORT\%ORDER_NAME%.bdx" >nul
) else if /i "%ORDER_NAME%"=="model_test" if exist "%INPUT_DIR%model_boards.bdx" (
    copy /y "%INPUT_DIR%model_boards.bdx" "%CUTRITE_V12_DIR%\Work\IMPORT\model_boards.bdx" >nul
)
goto RUN_CHAIN

:ASK_ORDER
set /p ORDER_NAME="Введите имя или номер заказа (по умолчанию bazis_e2e): "
if "%ORDER_NAME%"=="" set "ORDER_NAME=bazis_e2e"

:RUN_CHAIN
echo Запуск конвейера Cut Rite V12 для заказа '%ORDER_NAME%'...
call "%CUTRITE_V12_DIR%\Workflow\model_chain_v12.bat" "%ORDER_NAME%"
set "EXIT_RC=%ERRORLEVEL%"
goto DONE

:RUN_MODEL_PY
echo Запуск раскроя и КД ГОСТ через model_to_saw.py...
python -X utf8 "%CUTRITE_V12_DIR%\Workflow\model_to_saw.py" "%INPUT_FILE%" --cutrite-ver 12
set "EXIT_RC=%ERRORLEVEL%"

:DONE
echo.
pause
exit /b %EXIT_RC%