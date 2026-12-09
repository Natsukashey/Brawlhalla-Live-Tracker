@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Brawlhalla Live-Tracker v0.93 - EXE Builder

set "ROOT_DIR=%~dp0"
if "%ROOT_DIR:~-1%"=="\" set "ROOT_DIR=%ROOT_DIR:~0,-1%"

if not exist "%ROOT_DIR%\app\build_helper.py" goto :err_missing_helper

set "PY_CMD="
python -c "import sys; sys.exit(0 if sys.version_info[0] == 3 and sys.version_info[1] >= 8 else 1)" >nul 2>&1
if not errorlevel 1 set "PY_CMD=python"
if defined PY_CMD goto :run_builder

py -3 -c "import sys; sys.exit(0 if sys.version_info[0] == 3 and sys.version_info[1] >= 8 else 1)" >nul 2>&1
if not errorlevel 1 set "PY_CMD=py -3"
if defined PY_CMD goto :run_builder

echo [FEHLER] Zum einmaligen Erstellen der .exe wird Python 3.8+ benoetigt.
echo Danach laeuft die fertige .exe auf jedem Windows-PC ganz ohne Python!
echo Download: https://www.python.org/downloads/ - Option "Add Python to PATH" anhaken.
echo.
pause
exit /b 1

:err_missing_helper
echo [FEHLER] Datei "app\build_helper.py" wurde nicht gefunden!
echo Bitte entpacke die komplette ZIP-Datei inklusive des Ordners "app" vor dem Starten.
echo.
pause
exit /b 1

:run_builder
%PY_CMD% -u "%ROOT_DIR%\app\build_helper.py"
echo.
pause
endlocal
