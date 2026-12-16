@echo off
REM Siemens-Dashboard-MK1 Offline-Build-Kit v1.0.0 - Schritt 2 von 3 (Windows, ohne Internet)
setlocal
cd /d "%~dp0"

py -3.13 -c "import struct,sys; sys.exit(0 if struct.calcsize('P')==8 else 1)" >nul 2>nul
if errorlevel 1 (
    echo [FEHLER] Python 3.13 ^(64-Bit^) wurde nicht gefunden.
    echo Bitte den Installer aus dem Ordner offline_pakete ausfuehren und danach erneut starten.
    echo Eine vorhandene Python-3.11-Installation bleibt dabei erhalten.
    pause
    exit /b 1
)
if not exist "offline_pakete\SHA256SUMS.txt" (
    echo [FEHLER] Ordner offline_pakete fehlt. Bitte zuerst Schritt 1 auf dem Mac ausfuehren.
    pause
    exit /b 1
)
py -3.13 _pruefsummen.py
if errorlevel 1 (
    echo [FEHLER] Pruefsummen stimmen nicht - bitte erneut kopieren.
    pause
    exit /b 1
)
if exist "venv" rmdir /s /q "venv"
py -3.13 -m venv venv
if errorlevel 1 (
    echo [FEHLER] Umgebung konnte nicht angelegt werden.
    pause
    exit /b 1
)
"venv\Scripts\python.exe" -m pip install --no-index --find-links "offline_pakete" -r "paketliste.txt" --disable-pip-version-check
if errorlevel 1 (
    echo [FEHLER] Installation fehlgeschlagen - siehe Meldungen oben.
    pause
    exit /b 1
)
echo.
echo FERTIG. Naechster Schritt: 3_win10_exe_bauen.bat
pause
