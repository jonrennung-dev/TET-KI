# PyInstaller build for the portable TET desktop application.
from pathlib import Path
from importlib.util import find_spec

qwen_runtime_available = find_spec("torch") is not None and find_spec("transformers") is not None
hiddenimports = []
excludes = ["PyQt5", "PyQt6", "PySide2"]
if qwen_runtime_available:
    from PyInstaller.utils.hooks import collect_submodules

    hiddenimports.extend(collect_submodules("transformers.models.qwen2"))
else:
    excludes.extend(["torch", "transformers"])


project_root = Path(SPECPATH)
datas = [
    (str(project_root / "bpe_vocab.json"), "."),
    (str(project_root / "engine_modelle" / "sprach_transformer.json"), "engine_modelle"),
    (str(project_root / "assets" / "tet_logo.ico"), "assets"),
    (str(project_root / "assets" / "tet_icon.ico"), "assets"),
]

a = Analysis(
    [str(project_root / "start_tet.py")],
    pathex=[str(project_root)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="TET",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(project_root / "assets" / "tet_logo.ico"),
    contents_directory=".",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="TET",
)