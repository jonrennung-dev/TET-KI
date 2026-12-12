@echo off
chcp 65001 >nul
setlocal

set ISCC="%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
set SOURCE="%~dp0dist\windows_release\TET"
set OUTPUT="%~dp0dist\windows_release"

echo Baue Windows Installer mit Inno Setup...
%ISCC% /DAppVersion=1.0.0 /DSourceDir=%SOURCE% /DOutputDir=%OUTPUT% windows_installer.iss

if errorlevel 1 (
    echo FEHLER: Installer-Erstellung fehlgeschlagen.
    pause
    exit /b 1
)

echo [OK] Installer erstellt: dist\windows_release\TET-Setup-1.0.0.exe
pause
