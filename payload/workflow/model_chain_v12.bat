@echo off
setlocal
set "JOB=model_test"
if not "%~1"=="" set "JOB=%~1"

if not defined CUTRITE_V12_DIR (
    for %%I in ("%~dp0..") do set "CUTRITE_V12_DIR=%%~fI"
)
if not exist "%CUTRITE_V12_DIR%\Work" set "CUTRITE_V12_DIR=C:\V12"
if not defined CUTRITE_SAW_ROOT set "CUTRITE_SAW_ROOT=C:\SawTransfer\B200"

set "MCINSTSESSION=0"

if exist "%CUTRITE_V12_DIR%\CutRite12.exe" (
    start "" /wait /b "%CUTRITE_V12_DIR%\CutRite12.exe" --ensure-daemon
)

cd /d "%CUTRITE_V12_DIR%\Work" || (
    echo ERROR: Work directory not found: %CUTRITE_V12_DIR%\Work
    exit /b 1
)
if exist !.err del !.err
if exist import.err del import.err
if exist sawlink.err del sawlink.err
if exist calcerr.err del calcerr.err
if exist "DATA\%JOB%.prl" del "DATA\%JOB%.prl" 2>nul
if exist "DATA\%JOB%.ctt" del "DATA\%JOB%.ctt" 2>nul
if exist "DATA\%JOB%.brd" del "DATA\%JOB%.brd" 2>nul
if exist "DATA\%JOB%.btc" del "DATA\%JOB%.btc" 2>nul
if exist "DATA\%JOB%.ptn" del "DATA\%JOB%.ptn" 2>nul
if exist "DATA\model_boards.brd" del "DATA\model_boards.brd" 2>nul

echo [1/4] Import parts...
if not exist "IMPORT\%JOB%.pnx" (
    echo ERROR: IMPORT\%JOB%.pnx not found!
    exit /b 1
)
start "" /wait /b "..\Import.exe" "IMPORT\%JOB%.pnx" /FORMAT:0 /AUTO
set "RC=%ERRORLEVEL%"
if exist import.err goto ERR_IMPORT
if not "%RC%"=="0" goto ERR_IMPORT

echo [2/4] Import boards...
set "BDX_FILE=IMPORT\%JOB%.bdx"
if not exist "%BDX_FILE%" (
    if /i "%JOB%"=="model_test" if exist "IMPORT\model_boards.bdx" set "BDX_FILE=IMPORT\model_boards.bdx"
)
if not exist "%BDX_FILE%" (
    echo ERROR: IMPORT\%JOB%.bdx not found!
    echo        Provide IMPORT\%JOB%.bdx alongside IMPORT\%JOB%.pnx.
    exit /b 1
)
start "" /wait /b "..\Import.exe" "%BDX_FILE%" /FORMAT:16 /AUTO
set "RC=%ERRORLEVEL%"
if /i "%BDX_FILE%"=="IMPORT\model_boards.bdx" (
    if exist "DATA\model_boards.brd" copy /y "DATA\model_boards.brd" "DATA\%JOB%.brd" >nul
)
if exist import.err goto ERR_IMPORT
if not "%RC%"=="0" goto ERR_IMPORT

echo [3/4] Optimise...
start "" /wait /b "..\Batch.exe" "%JOB%" /OPTIMISE /AUTO
set "RC=%ERRORLEVEL%"
if exist !.err goto ERR_OPT
if exist calcerr.err goto ERR_OPT
if not "%RC%"=="0" goto ERR_OPT

echo [4/4] SawLink transfer...
start "" /wait /b "..\SawLink.exe" /AUTO /1
set "RC=%ERRORLEVEL%"
if exist sawlink.err goto ERR_SAW
if not "%RC%"=="0" goto ERR_SAW

echo ============================================================
echo   SUCCESS: Cut Rite V12 optimization finished.
echo   Files on Sawteq B-200 (%CUTRITE_SAW_ROOT%):
dir /b "%CUTRITE_SAW_ROOT%\%JOB%*.saw" 2>nul
echo ============================================================
exit /b 0

:ERR_IMPORT
echo ERROR during Import (exit code %RC%):
if exist import.err type import.err
exit /b 1

:ERR_OPT
echo ERROR during batch optimise (exit code %RC%):
if exist !.err type !.err
if exist calcerr.err type calcerr.err
exit /b 1

:ERR_SAW
echo ERROR during SawLink transfer (exit code %RC%):
if exist sawlink.err type sawlink.err
exit /b 1
