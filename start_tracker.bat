@echo off
setlocal
cd /d "%~dp0"
title Brawlhalla Live-Tracker v0.89

set "PY_CMD="
set "PYW_CMD="

python -c "import sys; assert sys.version_info >= (3, 8)" >nul 2>&1
if not errorlevel 1 set "PY_CMD=python"

if not defined PY_CMD (
    py -3 -c "import sys; assert sys.version_info >= (3, 8)" >nul 2>&1
    if not errorlevel 1 set "PY_CMD=py -3"
)

if not defined PY_CMD (
    echo [FEHLER] Kein gueltiges Python 3.8+ auf diesem PC gefunden!
    echo Bitte installiere Python von https://www.python.org/downloads/
    echo und aktiviere beim Setup die Option "Add Python to PATH".
    pause
    exit /b 1
)

if not exist "cache" mkdir "cache" >nul 2>&1
if exist ".deps_v*_ok" del /Q ".deps_v*_ok" >nul 2>&1

if not exist "cache\.deps_ok" (
    %PY_CMD% -c "import webview, PIL" >nul 2>&1
    if errorlevel 1 (
        echo Installiere einmalig benoetigte Komponenten...
        %PY_CMD% -m pip install pywebview pillow
    )
    %PY_CMD% -c "import webview, PIL" >nul 2>&1
    if not errorlevel 1 echo ok> "cache\.deps_ok"
)

pythonw -c "import sys" >nul 2>&1
if not errorlevel 1 set "PYW_CMD=pythonw"
if not defined PYW_CMD (
    pyw -3 -c "import sys" >nul 2>&1
    if not errorlevel 1 set "PYW_CMD=pyw -3"
)

if defined PYW_CMD (
    start "" %PYW_CMD% "app\brawlhalla_live_tracker.py"
) else (
    %PY_CMD% "app\brawlhalla_live_tracker.py"
)
endlocal
