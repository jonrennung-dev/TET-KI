r"""REA (Reverse Engineer Anything) als externes Werkzeug für den TET-TaskManager.

Startet die REA-CLI über das Umgebungsverzeichnis REA_HOME via subprocess.
Erfordert: Node.js 22+ und fertig gestartetes REA (npm ci + build).
"""

from __future__ import annotations

import os
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable, Optional

# Standard: bewusst ohne persönlichen Pfad; REA_HOME muss gesetzt sein.
_DEFAULT_REA_HOME = ""
DEFAULT_REA_HOME = Path(os.environ.get("REA_HOME", ".")).resolve()


def get_rea_home() -> Path:
    """Liefert den REA Projektordner."""
    return Path(os.environ.get("REA_HOME", DEFAULT_REA_HOME)).resolve()


def get_rea_bin() -> Path:
    """Liefert den REA Node-Script-Pfad."""
    return get_rea_home() / "scripts" / "rea.mjs"


def get_node() -> str:
    """Liefert den Node.js-Pfad (kann im Settings überschrieben werden)."""
    # Node.js ist auf dem System im PATH; kein eigenes Binary nötig.
    return "node"


def is_installed() -> bool:
    """Prüft, ob REA-Pfad + Node-Script existieren."""
    return get_rea_bin().exists()


def is_built() -> bool:
    """Prüft, ob REA kompiliert ist (dist/ vorhanden)."""
    dist = get_rea_home() / "dist"
    return (dist / "cli-runtime" / "cli.js").exists() or (
        dist / "mcp" / "main.js"
    ).exists()


def build_hint() -> str:
    """Liefert eine benutzerfreundliche Anleitung zum REA-Build."""
    return (
        "REA ist noch nicht kompiliert. Setzen Sie REA_HOME und führen Sie dort aus:\n"
        "  npm install\n"
        "  npm run build:cached\n"
        "Anschließend ist /rea in TET nutzbar."
    )


def run_rea(
    args: list[str],
    stop_event: threading.Event,
    update_progress: Optional[Callable[[dict[str, Any]], None]] = None,
    cwd: Optional[Path] = None,
) -> None:
    """Führt die REA-CLI aus. Läuft im Hintergrund des TET-TaskManagers.

    Args:
        args: Argumente für `node scripts/rea.mjs`.
        stop_event: Bei Setzen wird die Ausführung angehalten.
        update_progress: Callback zum Fortschrittsbericht.
        cwd: Arbeitsverzeichnis (Standard: REA-Home).
    """
    rea_home = get_rea_home()
    rea_bin = get_rea_bin()
    if not rea_bin.exists():
        msg = f"REA-Script fehlt: {rea_bin}"
        if update_progress:
            update_progress({"error": msg, "state": "error"})
        raise FileNotFoundError(msg)

    if not is_built():
        msg = build_hint()
        if update_progress:
            update_progress({"error": msg, "state": "error"})
        raise FileNotFoundError(msg)

    node = get_node()
    cmd = [node, str(rea_bin)] + args
    cwd = cwd or rea_home

    if update_progress:
        update_progress({"message": f"REA startet: {' '.join(cmd)}", "state": "running"})

    try:
        process = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
            bufsize=1,
        )
    except Exception as exc:
        msg = f"REA Startfehler: {exc}"
        if update_progress:
            update_progress({"error": msg, "state": "error"})
        raise

    tail: list[str] = []
    try:
        for line in process.stdout:
            if stop_event.is_set():
                process.terminate()
                break
            tail.append(line)
            if update_progress:
                update_progress({"output": line.strip()})
    finally:
        process.stdout.close()

    rc = process.wait()
    if update_progress:
        update_progress({"message": f"REA beendet (exit={rc})", "state": "finished", "rc": rc})
    if rc != 0:
        raise subprocess.CalledProcessError(rc, cmd, output="".join(tail))
