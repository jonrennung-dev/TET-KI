"""Erzeugt Screenshots der TET Oberflaeche (offscreen) fuer die Walkthroughs.

Aufruf:  python tools/make_screenshots.py
Die Bilder landen in docs/screenshots/.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication  # noqa: E402

from ui.main_window import MainWindow  # noqa: E402

ZIEL = Path("docs/screenshots")


def main() -> None:
    ZIEL.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    fenster = MainWindow()
    fenster.resize(1440, 900)
    fenster.show()
    app.processEvents()
    fenster.grab().save(str(ZIEL / "hauptfenster.png"))
    print(f"Gespeichert: {ZIEL / 'hauptfenster.png'}")

    # Schnellbefehl-Menue mit der Gruppe "Daten" separat aufnehmen.
    menue = fenster.command_button.menu()
    if menue is not None:
        gruppen = [aktion.text() for aktion in menue.actions() if aktion.menu() is not None]
        print("Menuegruppen:", ", ".join(gruppen))
        daten_menue = None
        for aktion in menue.actions():
            if aktion.text() == "Daten" and aktion.menu() is not None:
                daten_menue = aktion.menu()
                break
        if daten_menue is not None:
            daten_menue.adjustSize()
            daten_menue.grab().save(str(ZIEL / "menue_daten.png"))
            print(f"Gespeichert: {ZIEL / 'menue_daten.png'}")
            print("Datenbefehle:", ", ".join(a.text() for a in daten_menue.actions()))
    fenster.close()


if __name__ == "__main__":
    main()
