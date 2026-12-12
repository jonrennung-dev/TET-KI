"""Lädt Inno Setup 6 herunter und installiert es still (silent), falls nicht vorhanden."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
INNO_SETUP = ROOT / "inno_setup_installer.exe"
# Direkte Datei-URL für Inno Setup (x64, abwärtskompatibel mit Inno Setup 6 Skripten)
URL = "https://github.com/jrsoftware/issrc/releases/download/is-7_1_1/innosetup-7.1.1-x64.exe"


def find_iscc() -> str | None:
    for cand in (shutil.which("ISCC.exe"), shutil.which("ISCC")):
        if cand:
            return cand
    for root in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if root:
            for setup_dir in ("Inno Setup 6", "Inno Setup 7"):
                p = Path(root) / setup_dir / "ISCC.exe"
                if p.exists():
                    return str(p)
    return None


def main() -> int:
    if find_iscc():
        print("Inno Setup (ISCC) ist bereits installiert.")
        return 0

    print("Lade Inno Setup herunter ...")
    try:
        req = Request(URL, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
        with urlopen(req, timeout=60) as resp, open(INNO_SETUP, "wb") as f:
            f.write(resp.read())
    except Exception as exc:  # noqa: BLE001
        print(f"Download fehlgeschlagen: {exc}")
        return 1

    # Prüfen, ob es wirklich eine EXE ist (nicht HTML)
    header = INNO_SETUP.read_bytes()[:2]
    if header != b"MZ":
        print("Heruntergeladene Datei ist keine gültige EXE (MZ-Header fehlt).")
        INNO_SETUP.unlink(missing_ok=True)
        return 1

    print("Installiere Inno Setup still (silent) ...")
    try:
        subprocess.run(
            [
                str(INNO_SETUP),
                "/SP-",
                "/VERYSILENT",
                "/SUPPRESSMSGBOXES",
                "/NORESTART",
            ],
            check=True,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"Installation fehlgeschlagen: {exc}")
        return 1

    iscc = find_iscc()
    if iscc:
        print(f"Inno Setup installiert: {iscc}")
        return 0
    print("ISCC wurde nach der Installation nicht gefunden.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
