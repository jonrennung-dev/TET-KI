# TET Web-Version starten
Write-Host "=== TET Web-Version ===" -ForegroundColor Cyan
Write-Host "Starte Flask-Server auf http://localhost:5000" -ForegroundColor Green
Write-Host ""
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $scriptDir/..
python web/run_web.py
