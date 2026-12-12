"""Tests fuer die Deck-Oberflaeche (M5).

Nutzt den Offscreen-Plot, damit kein Fenster sichtbar wird. Getestet
werden Maus-Fallback, Kartenaktionen und die Kamera-Opt-in-Schaltung.
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from gesten.deck import Deck
from ui.deck_window import DeckCanvas, DeckWindow


def _application():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def window():
    app = _application()
    win = DeckWindow(Deck())
    win.show()
    app.processEvents()
    yield win
    win.close()


class TestDeckWindow:
    def test_fenster_startet(self, window):
        assert window.windowTitle() == "TET | Deck"
        assert window.canvas is not None
        assert window.deck is not None

    def test_knopf_legt_karte_an(self, window):
        before = len(window.deck.state.cards)
        window._add_card()
        assert len(window.deck.state.cards) == before + 1

    def test_knopf_legt_orb_an(self, window):
        before = len(window.deck.state.orbs)
        window._add_orb()
        assert len(window.deck.state.orbs) == before + 1

    def test_aufgeraeumt_knopf(self, window):
        window._add_card()
        window._tidy()
        for karte in window.deck.state.cards:
            assert abs(karte.y - 0.84) < 0.01

    def test_reset_knopf(self, window):
        window._add_card()
        window._reset()
        assert window.deck.state.cards == []

    def test_reader_oeffnen_knopf(self, window):
        window._add_card()
        window.canvas.update()
        app = _application()
        app.processEvents()
        window._open_editor()
        assert window.deck.state.editing_card is not None
        assert window._selected_card is not None


class TestMausFallback:
    def test_ziehen_bewegt_karte(self, window):
        window.deck.add_card("Ziehbar", "x", x=0.5, y=0.5)
        app = _application()
        app.processEvents()
        canvas = window.canvas
        canvas.resize(800, 600)
        app.processEvents()
        QTest.mousePress(canvas, Qt.LeftButton, Qt.NoModifier, QPoint(400, 300))
        QTest.mouseMove(canvas, QPoint(600, 200))
        QTest.mouseRelease(canvas, Qt.LeftButton, Qt.NoModifier, QPoint(600, 200))
        app.processEvents()
        karte = window.deck.state.cards[0]
        assert karte.x == pytest.approx(0.75, abs=0.05)
        assert karte.y == pytest.approx(0.333, abs=0.05)
        assert not karte.grabbed

    def test_doppelklick_oeffnet_inline_editor(self, window):
        window.deck.add_card("Lesbar", "Inhalt", x=0.5, y=0.5)
        app = _application()
        app.processEvents()
        canvas = window.canvas
        canvas.resize(800, 600)
        app.processEvents()
        QTest.mouseDClick(canvas, Qt.LeftButton, Qt.NoModifier, QPoint(400, 300))
        app.processEvents()
        assert window.deck.state.editing_card is not None
        assert window.deck.top_card().scale > 1.0

    def test_klick_auf_hintergrund_schliesst_editor(self, window):
        """Klick auf leeren Hintergrund schließt den Inline-Editor."""
        window.deck.add_card("Lesbar", "Inhalt", x=0.5, y=0.5)
        app = _application()
        app.processEvents()
        canvas = window.canvas
        canvas.resize(800, 600)
        app.processEvents()
        # Editor öffnen
        QTest.mouseDClick(canvas, Qt.LeftButton, Qt.NoModifier, QPoint(400, 300))
        app.processEvents()
        assert window.deck.state.editing_card is not None
        # Klick auf Hintergrund (keine Karte)
        QTest.mousePress(canvas, Qt.LeftButton, Qt.NoModifier, QPoint(10, 10))
        app.processEvents()
        assert window.deck.state.editing_card is None


class TestKameraOptIn:
    def test_kamera_ist_zuerst_aus(self, window):
        assert window.tracker.active is False
        assert window.cam_button.isChecked() is False

    def test_kamera_toggle_ohne_backend_meldet_fehler(self, window):
        if window.tracker.backend_available:
            pytest.skip("MediaPipe ist installiert - Hardwaretest noetig")
        window._toggle_camera()
        assert window.tracker.active is False
        assert "MediaPipe" in window.info.text()

    def test_schliessen_gibt_kamera_frei(self, window):
        window.close()
        assert window.tracker.active is False
