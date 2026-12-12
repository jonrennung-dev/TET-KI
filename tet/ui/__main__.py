"""Startet die native TET-Oberfläche."""

from __future__ import annotations

import logging
import sys
import traceback
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from start_tet import __version__
from ui.main_window import MainWindow

logger = logging.getLogger("tet.ui")


def _show_fatal_error(title: str, message: str) -> None:
    """Zeigt einen fatale-Fehler-Dialog, falls eine QApplication existiert."""
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    QMessageBox.critical(None, title, message)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("TET")
    app.setApplicationDisplayName("TET")
    app.setOrganizationName("TET")
    app.setApplicationVersion(__version__)

    assets_dir = Path(__file__).resolve().parent.parent / "assets"
    icon_candidates = [
        assets_dir / "tet_logo.ico",
        assets_dir / "tet_icon.ico",
        assets_dir / "tet_icon.svg",
    ]
    for icon_path in icon_candidates:
        if icon_path.exists():
            app.setWindowIcon(QIcon(str(icon_path)))
            break

    # Zentraler Exception-Hook: fatale Fehler werden im UI-Dialog angezeigt
    # und ins Log geschrieben, statt ein rohes Python-Fenster zu erzeugen.
    def _excepthook(exc_type, exc_value, exc_tb):
        logger.critical(
            "Unbehandelte Ausnahme: %s\\n%s",
            "".join(traceback.format_exception(exc_type, exc_value, exc_tb)),
        )
        _show_fatal_error(
            "TET – interner Fehler",
            f"TET ist auf einen internen Fehler gestoßen:\n\n{exc_value}\n\n"
            "Details siehe Protokolldatei (tet.log).",
        )
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = _excepthook

    try:
        window = MainWindow()
        window.show()
        return app.exec()
    except Exception as error:  # noqa: BLE001 – letzter Zufluchtsort vor Absturz
        logger.critical("Startfehler: %s\\n%s", error, traceback.format_exc())
        _show_fatal_error(
            "TET – Startfehler",
            f"TET konnte nicht gestartet werden:\n\n{error}",
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())