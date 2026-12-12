"""Tests fuer die Deck-Szenenlogik (M5).

Rein deterministisch: keine Kamera, kein Qt, keine Zufallswerte.
"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from gesten.deck import (DOCK_X, SHELF_Y, Deck, DeckEvent)


def deck_mit_karten(anzahl: int = 3) -> Deck:
    d = Deck()
    for i in range(anzahl):
        d.add_card(f"Karte {i}", "Inhalt", x=0.3 + 0.1 * i, y=0.4)
    return d


class TestAufbau:
    def test_karte_wird_angelegt(self):
        d = Deck()
        karte = d.add_card("Titel", "Text", x=0.2, y=0.3)
        assert karte.title == "Titel"
        assert d.top_card() is karte
        assert len(d.state.cards) == 1

    def test_orb_wird_angelegt(self):
        d = Deck()
        orb = d.add_orb(0.5, 0.5)
        assert d.orb_at(0.5, 0.5) is orb
        assert d.orb_at(0.05, 0.05) is None

    def test_karte_bei_position(self):
        d = deck_mit_karten(1)
        assert d.card_at(0.3, 0.4) is not None
        assert d.card_at(0.9, 0.9) is None


class TestGreifen:
    def test_grab_und_drag(self):
        d = deck_mit_karten(1)
        assert d.apply_event(DeckEvent("grab", 0.3, 0.4)).casefold() == "karte gegriffen"
        d.apply_event(DeckEvent("drag", 0.6, 0.5))
        karte = d.top_card()
        assert karte.x == pytest.approx(0.6)
        assert karte.y == pytest.approx(0.5)
        assert karte.grabbed

    def test_drop_bricht_grab(self):
        d = deck_mit_karten(1)
        d.apply_event(DeckEvent("grab", 0.3, 0.4))
        d.apply_event(DeckEvent("drop", 0.5, 0.5))
        assert not d.top_card().grabbed

    def test_drop_rechts_dockt(self):
        d = deck_mit_karten(1)
        d.apply_event(DeckEvent("grab", 0.3, 0.4))
        meldung = d.apply_event(DeckEvent("drop", 0.95, 0.5))
        assert "Angedockt" in meldung
        assert d.top_card().docked
        assert d.top_card().x == pytest.approx(DOCK_X)

    def test_grab_ohne_karte(self):
        d = Deck()
        assert d.apply_event(DeckEvent("grab", 0.5, 0.5)) == ""


class TestReader:
    def test_open_oeffnet_reader(self):
        d = deck_mit_karten(1)
        d.apply_event(DeckEvent("open", 0.3, 0.4))
        assert d.state.reader_open
        assert "Karte 0" in d.reader_content()

    def test_close_schliesst_reader(self):
        d = deck_mit_karten(1)
        d.apply_event(DeckEvent("open", 0.3, 0.4))
        d.apply_event(DeckEvent("close", 0.5, 0.5))
        assert not d.state.reader_open
        assert d.reader_content() == ""

    def test_orb_open_statt_reader(self):
        d = Deck()
        d.add_orb(0.5, 0.5)
        d.add_card("Karte", "x", x=0.5, y=0.5)
        meldung = d.apply_event(DeckEvent("open", 0.5, 0.5))
        assert "Orb" in meldung
        assert not d.state.reader_open



class TestSzenenGesten:
    def test_peace_setzt_szene_zurueck(self):
        d = deck_mit_karten(2)
        d.apply_event(DeckEvent("peace", 0.5, 0.5))
        assert len(d.state.cards) == 2
        assert d.state.scene_reset_count == 1

    def test_peace_setzt_karten_zurueck_aber_behaelt_bestand(self):
        d = deck_mit_karten(2)
        d.state.cards[0].x = 0.99
        d.state.cards[0].scale = 1.5
        d.apply_event(DeckEvent("peace", 0.5, 0.5))
        karte = d.state.cards[0]
        assert karte.x == pytest.approx(karte.home_x)
        assert karte.scale == pytest.approx(1.0)

    def test_squeeze_grifft_alle(self):
        d = deck_mit_karten(3)
        d.apply_event(DeckEvent("squeeze", 0.5, 0.5))
        assert all(k.grabbed for k in d.state.cards)

    def test_tidy_legt_ins_shelf(self):
        d = deck_mit_karten(3)
        d.apply_event(DeckEvent("tidy", 0.5, 0.5))
        for karte in d.state.cards:
            assert karte.y == pytest.approx(SHELF_Y - 0.02)
            assert karte.angle == 0.0

    def test_push_vergrößert_und_editor(self):
        """push vergrößert die Karte und aktiviert den Inline-Editor."""
        d = deck_mit_karten(1)
        original_scale = d.top_card().scale
        d.apply_event(DeckEvent("push", 0.3, 0.4))
        karte = d.top_card()
        assert karte.scale > original_scale
        assert d.state.editing_card == karte.id
        assert d.state.reader_open is False

    def test_ink_erzeugt_stroke(self):
        d = Deck()
        for x in (0.1, 0.2, 0.3):
            d.apply_event(DeckEvent("ink", x, 0.5))
        assert len(d.state.strokes) >= 1

    def test_unbekanntes_event_ist_noop(self):
        d = Deck()
        assert d.apply_event(DeckEvent("gibtsnicht", 0.5, 0.5)) == ""


class TestPhysik:
    def test_deck_hat_keine_schwerkraft(self):
        d = deck_mit_karten(1)
        karte = d.top_card()
        y0 = karte.y
        for _ in range(10):
            d.step(0.016)
        assert karte.y == y0

    def test_gegriffene_karte_bewegt_sich_nicht(self):
        d = deck_mit_karten(1)
        d.apply_event(DeckEvent("grab", 0.3, 0.4))
        karte = d.top_card()
        y0 = karte.y
        d.step(0.05)
        assert karte.y == y0

    def test_karte_verschwindet_unten(self):
        d = Deck()
        karte = d.add_card("Weg", "x", x=0.5, y=1.0)
        karte.vy = 10.0
        for _ in range(40):
            d.step(0.05)
        assert not karte.alive

    def test_partikel_altern_aus(self):
        d = Deck()
        d.spawn_particles(0.5, 0.5, 10)
        assert len(d.state.particles) == 10
        for _ in range(60):
            d.step(0.05)
        assert d.state.particles == []

    def test_shelf_sortiert(self):
        d = deck_mit_karten(2)
        d.state.cards[0].y = 0.9
        d.state.cards[1].y = 0.2
        assert d.shelf_cards()[0] is d.state.cards[0]
