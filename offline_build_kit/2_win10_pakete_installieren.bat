@echo off
REM Siemens-Dashboard-MK1 Offline-Build-Kit v2.0.0 - Schritt 2 von 3 (Windows, ohne Internet)
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"

set "PY="
python -c "import struct,sys; sys.exit(0 if sys.version_info[:2]==(3,13) and struct.calcsize('P')==8 else 1)" >nul 2>nul
if not errorlevel 1 set "PY=python"
if defined PY goto gefunden
py -3.13 -c "import struct,sys; sys.exit(0 if struct.calcsize('P')==8 else 1)" >nul 2>nul
if not errorlevel 1 set "PY=py -3.13"
if defined PY goto gefunden
echo [FEHLER] Python 3.13 [64-Bit] wurde nicht gefunden.
echo Bitte den Installer aus dem Ordner offline_pakete ausfuehren und danach erneut starten.
echo Andere Python-Versionen bleiben dabei erhalten.
goto ende_fehler

:gefunden
if not exist "offline_pakete\SHA256SUMS.txt" goto fehlt
%PY% _pruefen.py
if errorlevel 1 goto ende_fehler
if exist "venv" rmdir /s /q "venv"
%PY% -m venv venv
if errorlevel 1 goto ende_fehler
"venv\Scripts\python.exe" -m pip install --no-index --find-links "offline_pakete" -r "paketliste.txt" --disable-pip-version-check
if errorlevel 1 goto ende_fehler
echo.
echo FERTIG. Naechster Schritt: 3_win10_exe_aus_zip_bauen.bat
pause
exit /b 0

:fehlt
echo [FEHLER] Ordner offline_pakete fehlt. Bitte zuerst Schritt 1 auf dem Mac ausfuehren.
:ende_fehler
echo.
echo [FEHLER] Abgebrochen - siehe Meldungen oben.
pause
exit /b 1
