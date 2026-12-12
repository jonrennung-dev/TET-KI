@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo ========================================
echo  TET - Windows Release Build
echo ========================================
echo.

REM Pruefen ob Python verfuegbar ist
python --version >nul 2>&1
if errorlevel 1 (
    echo FEHLER: Python wurde nicht gefunden. Bitte Python installieren und in PATH aufnehmen.
    pause
    exit /b 1
)
echo [OK] Python gefunden

REM Altes Build aufraeumen
if exist "dist\TET" rmdir /s /q "dist\TET" >nul 2>&1

REM PyInstaller Build ausfuehren
echo.
echo Starte PyInstaller Build...
python -m PyInstaller --clean --noconfirm tet_gui.spec
if errorlevel 1 (
    echo FEHLER: PyInstaller Build ist fehlgeschlagen.
    pause
    exit /b 1
)
echo [OK] PyInstaller Build abgeschlossen

REM Pruefen ob TET.exe erstellt wurde
if exist "dist\TET\TET.exe" (
    echo [OK] TET.exe erstellt: dist\TET\TET.exe
) else (
    echo FEHLER: TET.exe wurde nicht erstellt.
    pause
    exit /b 1
)

REM Inno Setup Installer bauen (falls verfuegbar)
echo.
where ISCC.exe >nul 2>&1
if errorlevel 1 (
    echo Hinweis: Inno Setup (ISCC.exe) nicht gefunden.
    echo          Nur portable TET.exe erstellt (per Doppelklick startbar).
    echo          Fuer einen echten Setup.exe Installer Inno Setup 6/7 installieren:
    echo          https://jrsoftware.org
    echo          Dann dieses Skript erneut ausfuehren.
) else (
    echo [OK] Inno Setup gefunden. Baue Windows Installer...

    REM Versionsnummer aus start_tet.py lesen
    for /f "tokens=1,2 delims= " %%a in ('findstr /r /c:"^__version__ = " start_tet.py') do set VERSION=%%b
    set VERSION=%VERSION:"=%
    set VERSION=%VERSION:'=%

    echo    Version: %VERSION%

    ISCC.exe /DAppVersion=%VERSION% /DSourceDir="%CD%\dist\windows_release\TET" /DOutputDir="%CD%\dist\windows_release" windows_installer.iss
    if errorlevel 1 (
        echo FEHLER: Inno Setup Installer-Erstellung ist fehlgeschlagen.
    ) else (
        echo [OK] Installer erstellt: dist\windows_release\TET-Setup-%VERSION%.exe
    )
)

echo.
echo ========================================
echo  BUILD FERTIG
echo ========================================
echo.
echo Portable App: dist\TET\TET.exe
echo               (per Doppelklick startbar, keine Installation erforderlich)
echo.
if exist "dist\windows_release\TET-Setup-*.exe" (
    echo Installer:  dist\windows_release\TET-Setup-*.exe
    echo               (echter Windows-Installer mit Startmenü-Eintrag und Deinstallation)
)
echo.
pause