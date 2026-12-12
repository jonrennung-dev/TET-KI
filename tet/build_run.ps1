python -m PyInstaller --clean --noconfirm tet_gui.spec > build_pyinstaller.log 2>&1
if ($LASTEXITCODE -eq 0) {
    Write-Output "PYINSTALLER_OK"
} else {
    Write-Output "PYINSTALLER_FAILED"
}