"""Pfade für App-Ressourcen und schreibbare Nutzerdaten."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

_MIGRATION_MARKER = ".migration-v1-complete"
_LEGACY_ITEMS = (
    "config/settings.json",
    "config/learned_rules.json",
    "einstellungen.json",
    "gedaechtnis.json",
    "gelernt.txt",
    "gespraeche.txt",
    "modell.json",
    "pc_aktionen.log",
    "soup_training_corpus.txt",
    "wissen.txt",
    "unterhaltungen",
    "bilder",
    "code_daten",
    "daten",
    "engine_daten",
    "engine_modelle",
    "eval/laeufe",
    "gan_bilder",
    "gan_text_ergebnisse",
    "tmp_path",
)
_migration_roots: set[Path] = set()


def _is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_directory() -> Path:
    if _is_frozen():
        return Path(sys.executable).resolve().parent
    return Path.cwd()


def _env_data_dir() -> Path | None:
    """Gibt ein über die Umgebungsvariable TET_DATA_DIR erzwungenes
    Benutzerdatenverzeichnis zurück (CLI-Override --data-dir)."""
    raw = os.environ.get("TET_DATA_DIR")
    if not raw:
        return None
    return Path(raw)


def _copy_missing(source: Path, destination: Path) -> None:
    if source.is_symlink():
        return
    if source.is_dir():
        destination.mkdir(parents=True, exist_ok=True)
        for child in source.iterdir():
            _copy_missing(child, destination / child.name)
    elif source.is_file() and not destination.exists():
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)


def _migrate_legacy_data(destination: Path) -> None:
    if destination in _migration_roots:
        return
    destination.mkdir(parents=True, exist_ok=True)
    marker = destination / _MIGRATION_MARKER
    if marker.exists():
        _migration_roots.add(destination)
        return

    source_root = app_directory()
    if source_root != destination:
        for relative_path in _LEGACY_ITEMS:
            _copy_missing(source_root / relative_path, destination / relative_path)
    marker.write_text("1\n", encoding="ascii")
    _migration_roots.add(destination)


def user_data_directory() -> Path:
    # 1. Expliziter CLI-Override --data-dir / TET_DATA_DIR
    override = _env_data_dir()
    if override is not None:
        override.mkdir(parents=True, exist_ok=True)
        return override

    # 2. Portabler Modus erzwungen (--portable / TET_PORTABLE=1):
    #    Auch ohne Frozen-Build werden Daten neben der Anwendung gespeichert.
    if os.environ.get("TET_PORTABLE") == "1":
        destination = app_directory() / "daten"
        destination.mkdir(parents=True, exist_ok=True)
        return destination

    if not _is_frozen():
        return Path.cwd()

    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        root = Path(local_app_data)
    elif sys.platform == "win32":
        root = Path.home() / "AppData" / "Local"
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support"
    else:
        root = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))

    destination = root / "TET"
    _migrate_legacy_data(destination)
    return destination


def display_user_data_directory(path: Path | None = None) -> str:
    """Liefert einen Benutzerpfad mit maskiertem Home-Verzeichnis fuer die Anzeige."""
    data_directory = path if path is not None else user_data_directory()
    data_text = str(data_directory)
    home_text = str(Path.home())

    if data_text.casefold() == home_text.casefold():
        return "<Benutzer>"

    if data_text.casefold().startswith(home_text.casefold()):
        suffix = data_text[len(home_text):]
        if suffix.startswith(("/", "\\")):
            return f"<Benutzer>{suffix}"

    return data_text


def user_data_path(*parts: str) -> Path:
    if not _is_frozen():
        return Path(*parts) if parts else Path(".")
    return user_data_directory().joinpath(*parts)


def resource_path(*parts: str) -> Path:
    return app_directory().joinpath(*parts)