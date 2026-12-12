@echo off
setlocal

py -3.12 build_windows_release.py
if errorlevel 1 exit /b %errorlevel%

echo.
echo TET Windows Installer wurde gebaut.
echo Ausgabe: dist\windows_release
endlocal
