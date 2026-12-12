@echo off
python -m PyInstaller --clean --noconfirm tet_gui.spec > build_pyinstaller.log 2>&1
