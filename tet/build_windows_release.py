from __future__ import annotations

import argparse
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_VENV = ROOT / ".venv-release"
INSTALLER_SCRIPT = ROOT / "windows_installer.iss"


def cleanup_old_build_artifacts() -> None:
    """Löscht veraltete PyInstaller-Ausgaben, damit ein neuer Release-Build nicht an gesperrten DLLs oder Pyd-Dateien scheitert."""

    def _remove_readonly(func, path, _excinfo):
        os.chmod(path, os.stat(path).st_mode | stat.S_IWRITE)
        func(path)

    for candidate in (ROOT / "dist", ROOT / "build"):
        if not candidate.exists():
            continue

        try:
            shutil.rmtree(candidate, onerror=_remove_readonly)
            continue
        except PermissionError:
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/F", "/IM", "TET.exe"], check=False, capture_output=True)
                subprocess.run(["taskkill", "/F", "/IM", "python.exe"], check=False, capture_output=True)
                try:
                    shutil.rmtree(candidate, onerror=_remove_readonly)
                    continue
                except PermissionError as exc:
                    raise RuntimeError(
                        f"Build-Verzeichnis {candidate} konnte nicht gelöscht werden. "
                        "Bitte schließen Sie alle laufenden TET-Prozesse und löschen Sie das dist/- oder build/-Verzeichnis manuell."
                    ) from exc
            raise RuntimeError(
                f"Build-Verzeichnis {candidate} konnte nicht gelöscht werden. "
                "Bitte schließen Sie alle laufenden TET-Prozesse und löschen Sie das dist/- oder build/-Verzeichnis manuell."
            )


def choose_python(candidate: str | None = None) -> str:
    if candidate:
        return candidate
    if sys.platform == "win32":
        return sys.executable
    for candidate_path in (
        "/usr/bin/python3.12",
        "/usr/local/bin/python3.12",
        "/opt/conda/bin/python3.12",
        "/usr/bin/python3",
        "/usr/local/bin/python3",
        sys.executable,
    ):
        path = Path(candidate_path)
        if path.exists():
            return str(path)
    raise RuntimeError("Kein kompatibler Python-Interpreter für den Release-Build gefunden.")


def run(cmd: list[str], cwd: Path | None = None, env: dict[str, str] | None = None) -> None:
    print(f"$ {' '.join(cmd)}")
    subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=env, check=True)


def prepare_release_env(python_cmd: str, venv_dir: Path) -> Path:
    if venv_dir.exists() and not (venv_dir / ("Scripts" if sys.platform == "win32" else "bin") / ("pip.exe" if sys.platform == "win32" else "pip")).exists():
        shutil.rmtree(venv_dir)

    if not venv_dir.exists():
        run([python_cmd, "-m", "venv", str(venv_dir)])

    if sys.platform == "win32":
        pip_exe = venv_dir / "Scripts" / "pip.exe"
        python_exe = venv_dir / "Scripts" / "python.exe"
    else:
        pip_exe = venv_dir / "bin" / "pip"
        python_exe = venv_dir / "bin" / "python"

    if not pip_exe.exists():
        raise FileNotFoundError(f"pip nicht gefunden in {venv_dir}")

    run([str(pip_exe), "install", "--upgrade", "pip", "setuptools", "wheel"])
    run([str(pip_exe), "install", "-r", str(ROOT / "requirements-build.txt")])
    run([str(pip_exe), "install", "-r", str(ROOT / "requirements.txt")])
    run([str(pip_exe), "install", "-e", str(ROOT)])
    return python_exe


def create_launcher_bundle(output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    bundle_dir = output_dir / "TET"
    bundle_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "README.md", bundle_dir / "README.md")
    if (ROOT / "assets").exists():
        shutil.copytree(ROOT / "assets", bundle_dir / "assets", dirs_exist_ok=True)
    (bundle_dir / "release_notes.txt").write_text(
        "TET Windows Release\n\n" "Lokaler Offline-Desktop-Assistent\n" "Erstellt mit PyInstaller\n",
        encoding="utf-8",
    )


def find_inno_compiler() -> str | None:
    compiler = shutil.which("ISCC.exe") or shutil.which("ISCC")
    if compiler:
        return compiler
    for root in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if root:
            for setup_dir in ("Inno Setup 6", "Inno Setup 7"):
                candidate = Path(root) / setup_dir / "ISCC.exe"
                if candidate.exists():
                    return str(candidate)
    return None


def build_windows_release(output_dir: str | Path = "dist/windows_release", python_cmd: str | None = None, venv_dir: str | Path = DEFAULT_VENV, skip_venv: bool = False) -> Path:
    target = Path(output_dir).resolve()
    py_cmd = choose_python(python_cmd)
    venv_path = Path(venv_dir)

    if not skip_venv:
        py_exe = prepare_release_env(py_cmd, venv_path)
    else:
        if sys.platform == "win32":
            py_exe = venv_path / "Scripts" / "python.exe"
        else:
            py_exe = venv_path / "bin" / "python"

    if not py_exe.exists():
        raise FileNotFoundError(f"Python-Interpreter für Release-Builder fehlt: {py_exe}")

    cleanup_old_build_artifacts()
    run([str(py_exe), "-m", "PyInstaller", "--clean", "--noconfirm", "tet_gui.spec"], cwd=ROOT)

    dist_dir = ROOT / "dist" / "TET"
    if not dist_dir.exists():
        dist_dir = ROOT / "dist" / "tet"
    if not dist_dir.exists():
        raise FileNotFoundError("PyInstaller-Build wurde nicht in dist/ erzeugt.")

    target.mkdir(parents=True, exist_ok=True)
    shutil.copytree(dist_dir, target / "TET", dirs_exist_ok=True)
    shutil.copy2(ROOT / "README.md", target / "README.md")
    # App-Icon für den Inno-Setup-Installer mitliefern
    icon_src = ROOT / "assets" / "tet_icon.ico"
    if not icon_src.exists():
        icon_src = ROOT / "assets" / "tet_logo.ico"
    if icon_src.exists():
        shutil.copy2(icon_src, target / "TET" / icon_src.name)
    (target / "release_notes.txt").write_text(
        "TET Windows Release\n\n" "Build erfolgreich erstellt.\n" "Starten Sie die Anwendung via TET.exe oder start_tet.py.\n",
        encoding="utf-8",
    )

    version = "1.0.0"
    version_file = ROOT / "start_tet.py"
    for line in version_file.read_text(encoding="utf-8").splitlines():
        if line.startswith("__version__ = "):
            version = line.split("=", 1)[1].strip().strip('"')
            break

    inno_compiler = find_inno_compiler()
    if inno_compiler:
        run(
            [
                inno_compiler,
                f"/DAppVersion={version}",
                f"/DSourceDir={target / 'TET'}",
                f"/DOutputDir={target}",
                str(INSTALLER_SCRIPT),
            ],
            cwd=ROOT,
        )
        print(f"Windows Installer erstellt: {target}")
    else:
        print("Hinweis: Inno Setup (ISCC) nicht gefunden. Nur portable TET.exe erstellt (kein Setup-Installer).")

    return target


def main() -> int:
    parser = argparse.ArgumentParser(description="Erzeugt einen Windows-Release-Workflow für TET mit PyInstaller.")
    parser.add_argument("--output", default="dist/windows_release", help="Zielverzeichnis für das Release-Paket.")
    parser.add_argument("--python", default=None, help="Pfad zu Python 3.12/3.13, falls kein Standard-Interpreter verwendet werden soll.")
    parser.add_argument("--venv", default=str(DEFAULT_VENV), help="Pfad zur Release-Umgebung.")
    parser.add_argument("--skip-venv", action="store_true", help="Überspringt die Erstellung der Release-Umgebung.")
    args = parser.parse_args()

    path = build_windows_release(args.output, args.python, args.venv, args.skip_venv)
    print(f"Windows release built at: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
