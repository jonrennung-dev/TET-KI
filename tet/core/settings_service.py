"""Zentrale Einstellungs- und Migrationslogik für TET.

Die zentrale Konfigurationsdatei `config/settings.json` hat Vorrang vor der
Legacy-Datei `einstellungen.json`. Dadurch werden lokale Benutzereinstellungen
konsistent und die Wertpriorität ist an einem Ort klar definiert.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from runtime_paths import user_data_path

APP_SETTINGS_FILE = user_data_path("config", "settings.json")
LEGACY_SETTINGS_FILE = user_data_path("einstellungen.json")


def _read_json_file(path: Path | str) -> dict[str, Any]:
    path = Path(path)
    if not path.is_file():
        return {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, TypeError, ValueError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def read_settings(
    app_settings_path: Path | str | None = None,
    legacy_settings_path: Path | str | None = None,
) -> dict[str, Any]:
    """Liest Einstellungen mit zentraler Priorität und Legacy-Fallback."""
    app_path = Path(app_settings_path) if app_settings_path is not None else APP_SETTINGS_FILE
    legacy_path = Path(legacy_settings_path) if legacy_settings_path is not None else LEGACY_SETTINGS_FILE
    legacy = _read_json_file(legacy_path)
    central = _read_json_file(app_path)
    if not central and not legacy:
        return {}
    return {**legacy, **central}


def ensure_central_settings() -> Path | None:
    """Migriert Legacy-Einstellungen in die zentrale Datei, wenn nötig."""
    if APP_SETTINGS_FILE.exists():
        return APP_SETTINGS_FILE
    if not LEGACY_SETTINGS_FILE.exists():
        return None
    APP_SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    APP_SETTINGS_FILE.write_text(
        LEGACY_SETTINGS_FILE.read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    return APP_SETTINGS_FILE


def save_settings(data: dict[str, Any], app_settings_path: Path | str | None = None) -> Path:
    """Speichert Settings atomar in der zentralen Datei."""
    target = Path(app_settings_path) if app_settings_path is not None else APP_SETTINGS_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    temp_file = target.with_name(f".{target.name}.tmp")
    temp_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temp_file.replace(target)
    return target


def reset_settings_files(
    app_settings_path: Path | str | None = None,
    legacy_settings_path: Path | str | None = None,
) -> tuple[bool, bool]:
    """Entfernt zentrale und Legacy-Settingsdateien, sofern sie existieren."""
    app_path = Path(app_settings_path) if app_settings_path is not None else APP_SETTINGS_FILE
    legacy_path = Path(legacy_settings_path) if legacy_settings_path is not None else LEGACY_SETTINGS_FILE
    removed_central = False
    removed_legacy = False
    for path, removed_flag in ((app_path, "central"), (legacy_path, "legacy")):
        try:
            if path.exists():
                path.unlink()
                if removed_flag == "central":
                    removed_central = True
                else:
                    removed_legacy = True
        except OSError:
            pass
    return removed_central, removed_legacy
