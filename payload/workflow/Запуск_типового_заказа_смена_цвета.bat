@echo off
chcp 65001 >nul
setlocal
set "CUTRITE_V12_DIR=C:\V12"
echo ============================================================================
echo   ЗАПУСК ТИПОВОГО ЗАКАЗА В ПРОИЗВОДСТВО (СМЕНА ЦВЕТА ЛДСП И КРОМКИ)
echo   Децимальные шифры ГОСТ, пильные размеры и УП ЧПУ (.mpr) НЕ МЕНЯЮТСЯ!
echo ============================================================================
set "MODEL_PATH=%~1"
if "%MODEL_PATH%"=="" (
    set "MODEL_PATH=%USERPROFILE%\Documents\02_Инженерные_Материалы_и_САПР\Архив_Bazis_и_SolidToBazis\Модели\Samples\Секретер.b3d"
)
if not exist "%MODEL_PATH%" (
    echo [!] Модель по умолчанию не найдена: %MODEL_PATH%
    set /p MODEL_PATH="Укажите путь к файлу модели (.b3d / .json / .ptx): "
)
set "CIPHER=МК.741121.001"
set /p NEW_ORDER="Введите номер заказа (по умолчанию 4050): "
if "%NEW_ORDER%"=="" set "NEW_ORDER=4050"
set /p CUTRITE_VER="Версия Cut Rite (12 или 9, по умолчанию 12): "
if "%CUTRITE_VER%"=="" set "CUTRITE_VER=12"
echo.
echo Доступные цветовые пресеты:
echo   0 - бук_базовый  (ДСП бук 16 + ДВП 3 + кромка BUK-2 / BUK-04)
echo   1 - дуб_сонома   (ЛДСП Дуб Сонома 16 + ХДФ Дуб Сонома 3 + кромка SONOMA-2 / SONOMA-04)
echo   2 - белый_глянец (ЛДСП Белый Глянец 16 + ХДФ Белый 3 + кромка WHITE-2 / WHITE-04)
echo   3 - венге_лофт   (ЛДСП Венге Магия 16 + ХДФ Венге 3 + кромка WENGE-2 / WENGE-04)
echo   4 - серый_графит (ЛДСП Серый Графит 16 + ХДФ Графит 3 + кромка GRAFIT-2 / GRAFIT-04)
echo   5 - кашемир      (ЛДСП Кашемир Серый 16 + ХДФ Кашемир 3 + кромка CASHMERE-2 / CASHMERE-04)
echo   6 - орех_экко    (ЛДСП Орех Экко 16 + ХДФ Орех 3 + кромка OREH-2 / OREH-04)
echo   Enter - ввести свои названия материала ЛДСП и кромки вручную
echo.
set /p PRESET_CHOICE="Выберите пресет (0..6 или имя пресета, или Enter для ручного ввода): "
if "%PRESET_CHOICE%"=="0" set "PRESET_CHOICE=бук_базовый"
if "%PRESET_CHOICE%"=="1" set "PRESET_CHOICE=дуб_сонома"
if "%PRESET_CHOICE%"=="2" set "PRESET_CHOICE=белый_глянец"
if "%PRESET_CHOICE%"=="3" set "PRESET_CHOICE=венге_лофт"
if "%PRESET_CHOICE%"=="4" set "PRESET_CHOICE=серый_графит"
if "%PRESET_CHOICE%"=="5" set "PRESET_CHOICE=кашемир"
if "%PRESET_CHOICE%"=="6" set "PRESET_CHOICE=орех_экко"

if not "%PRESET_CHOICE%"=="" (
    python -X utf8 "%CUTRITE_V12_DIR%\Workflow\model_to_saw.py" "%MODEL_PATH%" --order "%NEW_ORDER%" --cipher "%CIPHER%" --preset "%PRESET_CHOICE%" --cutrite-ver "%CUTRITE_VER%"
    pause
    exit /b
)

set /p MAT_LDSP="Введите цвет/фактуру ЛДСП 16 мм (например, ЛДСП Дуб Галифакс 16): "
set /p MAT_DVP="Введите цвет ХДФ/ДВП 3 мм (например, ХДФ Белый 3): "
set /p EDGE_2="Введите цвет/код кромки 2.0 мм (например, ПВХ 2x19 Дуб Галифакс): "
set /p EDGE_04="Введите цвет/код кромки 0.4 мм (например, ПВХ 0.4x19 Дуб Галифакс): "

python -X utf8 "%CUTRITE_V12_DIR%\Workflow\model_to_saw.py" "%MODEL_PATH%" --order "%NEW_ORDER%" --cipher "%CIPHER%" --mat-ldsp "%MAT_LDSP%" --mat-dvp "%MAT_DVP%" --edge-thick "%EDGE_2%" --edge-thin "%EDGE_04%" --cutrite-ver "%CUTRITE_VER%"
pause