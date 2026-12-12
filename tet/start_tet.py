"""Startet TET aus dem Projekt- oder portablen Anwendungsverzeichnis."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from core.settings_service import APP_SETTINGS_FILE, LEGACY_SETTINGS_FILE, reset_settings_files

__version__ = "1.0.0"

LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tet",
        description="TET - lokaler Desktop-Assistent mit lokalem Wissensmodell.",
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="Zeigt die Produktversion an und beendet dann den Start.",
    )
    parser.add_argument(
        "--data-dir",
        metavar="PFAD",
        help="Benutzerdatenverzeichnis überschreiben (Standard: LOCALAPPDATA/TET).",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Einstellungen vor dem Start zurücksetzen.",
    )
    parser.add_argument(
        "--no-gui",
        action="store_true",
        help="Ohne grafische Oberfläche starten (CLI-/Produkt-Modus).",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
        default="INFO",
        help="Log-Level für die Protokolldatei (Standard: INFO).",
    )
    parser.add_argument(
        "--portable",
        action="store_true",
        help="Portablen Modus erzwingen (Daten neben der .exe speichern).",
    )
    return parser


def _setup_logging(log_level: str, log_file: Path | None = None) -> None:
    """Richtet zentrales Logging für TET ein (Datei + Konsole)."""
    level = getattr(logging, log_level, logging.INFO)
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    if log_file is not None:
        try:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
        except OSError:
            pass
    logging.basicConfig(
        level=level,
        format=LOG_FORMAT,
        handlers=handlers,
        force=True,
    )
    logging.getLogger("tet").setLevel(level)
    logging.getLogger("tet.core").setLevel(level)


def _apply_cli_overrides(args: argparse.Namespace) -> None:
    """Wendet CLI-Überschreibungen auf Umgebung und Laufzeitpfade an."""
    if args.data_dir:
        os.environ["TET_DATA_DIR"] = str(args.data_dir)
    if args.portable:
        os.environ["TET_PORTABLE"] = "1"
    if args.reset:
        os.environ["TET_RESET_SETTINGS"] = "1"


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.version:
        print(f"TET {__version__}")
        return 0

    _apply_cli_overrides(args)

    if os.environ.get("TET_RESET_SETTINGS") == "1":
        removed_central, removed_legacy = reset_settings_files(APP_SETTINGS_FILE, LEGACY_SETTINGS_FILE)
        if removed_central:
            logging.getLogger("tet.start").info(
                "Einstellungen zurückgesetzt: %s entfernt", APP_SETTINGS_FILE
            )
        if removed_legacy:
            logging.getLogger("tet.start").info(
                "Legacy-Einstellungen zurückgesetzt: %s entfernt", LEGACY_SETTINGS_FILE
            )

    app_directory = (
        Path(sys.executable).resolve().parent
        if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parent
    )
    os.chdir(app_directory)

    log_file = None
    if not args.no_gui:
        from runtime_paths import user_data_path

        log_file = user_data_path("tet.log")

    _setup_logging(args.log_level, log_file)
    logger = logging.getLogger("tet.start")
    logger.info("TET %s gestartet (PID=%s)", __version__, os.getpid())

    if args.no_gui:
        logger.info("CLI-/Produkt-Modus aktiv – keine GUI gestartet.")
        return 0

    from ui.__main__ import main as start_gui

    return start_gui()


if __name__ == "__main__":
    raise SystemExit(main())