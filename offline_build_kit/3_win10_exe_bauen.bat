@echo off
REM Siemens-Dashboard-MK1 Offline-Build-Kit v1.0.0 - Schritt 3 von 3 (Windows, ohne Internet)
REM Baut die exe aus dem Projektordner, in dem dieses Kit liegt - wie der GitHub-Workflow.
setlocal
cd /d "%~dp0"
set "APPNAME=Siemens-Dashboard-MK1"
set "PYTHONUTF8=1"
set "VPY=%~dp0venv\Scripts\python.exe"
set "OUT=%~dp0fertige_exe"

if not exist "%VPY%" (
    echo [FEHLER] venv fehlt. Bitte zuerst 2_win10_pakete_installieren.bat ausfuehren.
    pause
    exit /b 1
)
cd ..
if not exist "app.py" (
    echo [FEHLER] app.py nicht gefunden. Der Ordner offline_build_kit muss im Projektordner liegen.
    pause
    exit /b 1
)

echo === Tests ===
"%VPY%" -m unittest discover -s tests
if errorlevel 1 goto fehler

echo === exe bauen ===
"%VPY%" -m PyInstaller --noconfirm --onefile --console --name %APPNAME% --icon "%CD%\icon.ico" ^
  --add-data "%CD%\web;web" --distpath "%OUT%" --workpath "%OUT%\_arbeit" --specpath "%OUT%\_arbeit" app.py
if errorlevel 1 goto fehler

echo === Gebaute exe pruefen ===
"%OUT%\%APPNAME%.exe" --selbsttest
if errorlevel 1 goto fehler

echo.
echo FERTIG: %OUT%\%APPNAME%.exe
pause
exit /b 0

:fehler
echo.
echo [FEHLER] Bau abgebrochen - siehe Meldungen oben.
pause
exit /b 1
