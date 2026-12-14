@echo off
setlocal
set "ROOT=%~dp0.."
for %%I in ("%ROOT%") do set "ROOT=%%~fI"

set "VSINST=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer"
if not exist "%VSINST%\vswhere.exe" (
    echo [ERROR] vswhere.exe not found. Install Visual Studio Build Tools.
    exit /b 1
)
set "VSDIR="
pushd "%VSINST%"
for /f "usebackq tokens=*" %%I in (`vswhere.exe -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VSDIR=%%I"
popd
if not defined VSDIR (
    echo [ERROR] MSVC x86/x64 toolchain not found.
    exit /b 1
)

echo [1/5] Building x86 lic_v21.dll (zero-CRT)...
setlocal
call "%VSDIR%\VC\Auxiliary\Build\vcvars32.bat" || exit /b 1
cd /d "%ROOT%\src"
cl /nologo /O2 /GS- /W3 /c /Fo"%TEMP%\lic_v21.obj" lic_v21.c || exit /b 1
link /nologo /DLL /NODEFAULTLIB /ENTRY:DllMain /BASE:0x62000000 /DYNAMICBASE:NO /NXCOMPAT:NO /DEF:lic_v21.def /OUT:"%ROOT%\payload\bin\lic_v21.dll" /IMPLIB:"%TEMP%\lic_v21.lib" "%TEMP%\lic_v21.obj" kernel32.lib || exit /b 1
endlocal

echo [2/5] Building x86 helperL.dll...
setlocal
call "%VSDIR%\VC\Auxiliary\Build\vcvars32.bat" || exit /b 1
cd /d "%ROOT%\src"
cl /nologo /O2 /LD /MT /W3 /Fo"%TEMP%\helperL.obj" helperL.c /link /DEF:helperL.def /OUT:"%ROOT%\payload\bin\helperL.dll" /IMPLIB:"%TEMP%\helperL.lib" kernel32.lib user32.lib || exit /b 1
endlocal

echo [3/5] Building x64 CutRite12.exe...
setlocal
call "%VSDIR%\VC\Auxiliary\Build\vcvars64.bat" || exit /b 1
cd /d "%ROOT%\src"
rc /nologo /fo "%TEMP%\CutRite12.res" CutRite12.rc || exit /b 1
cl /nologo /O2 /std:c++20 /utf-8 /EHsc /MT /W3 /Fo"%TEMP%\CutRite12.obj" CutRite12.cpp "%TEMP%\CutRite12.res" /link /SUBSYSTEM:WINDOWS /OUT:"%ROOT%\payload\bin\CutRite12.exe" kernel32.lib user32.lib shell32.lib advapi32.lib || exit /b 1

echo [4/5] Building x64 pack_payload.exe, stamping lic_v21.dll, and packing LZMS payload.pak...
cl /nologo /O2 /std:c++20 /utf-8 /EHsc /MT /W3 /Fo"%TEMP%\pack_payload.obj" pack_payload.cpp /link /OUT:"%TEMP%\pack_payload.exe" cabinet.lib || exit /b 1
"%TEMP%\pack_payload.exe" --stamp-cert "%ROOT%\payload\bin\lic_v21.dll" || exit /b 1
"%TEMP%\pack_payload.exe" "%ROOT%\payload" "%ROOT%\payload.pak" || exit /b 1

echo [5/5] Building x64 Setup.exe (standalone LZMS single-file)...
cd /d "%ROOT%"
rc /nologo /fo "%TEMP%\Setup.res" Setup.rc || exit /b 1
cl /nologo /O2 /std:c++20 /utf-8 /EHsc /MT /W3 /Fo"%TEMP%\Setup.obj" Setup.cpp "%TEMP%\Setup.res" /link /SUBSYSTEM:WINDOWS /OUT:"%ROOT%\Setup.exe" comctl32.lib shell32.lib ole32.lib oleaut32.lib advapi32.lib user32.lib gdi32.lib cabinet.lib || exit /b 1
endlocal

del /q "%TEMP%\lic_v21.obj" "%TEMP%\lic_v21.lib" "%TEMP%\lic_v21.exp" "%TEMP%\helperL.obj" "%TEMP%\helperL.lib" "%TEMP%\helperL.exp" "%TEMP%\CutRite12.res" "%TEMP%\CutRite12.obj" "%TEMP%\pack_payload.obj" "%TEMP%\pack_payload.exe" "%TEMP%\Setup.res" "%TEMP%\Setup.obj" "%ROOT%\payload.pak" 2>nul
echo [OK] Build complete!
exit /b 0
