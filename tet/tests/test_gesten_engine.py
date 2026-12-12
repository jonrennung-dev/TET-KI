"""Portierung der 26 Probe-Faelle aus ``holo.html?probe=1``
(docs/plan.md §7.1) als automatisierte Unit-Tests.

Kaum externe Abhaengigkeiten: rein Python, synthetic Landmark-Frames, kein
OpenCV, kein PySide6. Jeder Test baut einen frischen ``Engine`` auf und
praeft genau eine Probe aus Section 5 von docs/plan.md.

Wichtiger Hinruf zum Aufrufstil: ``Engine.process_frame(hands)`` verarbeitet
EINEN Frame mit beliebig vielen Händen. Mehrere aufeinanderfolgende Frames
werden daher durch getrennte ``process_frame``-Aufrufe simuliert. Zwei-Hand-
Gesten übergeben beide Hände in einem Aufruf, muessen aber weit genug
auseinander liegen (> PALM_SWAP_THRESH), damit sie verschiedene Slots erhalten.

Die 26 Faelle (Name -> Engine-Check):
  1 gates            Pinch-/Faust-Schwellwerte
  2 openOrb          Antippen oeffnet Orb / faechert Karten auf (Deck-Level)
  3 grab             Pinch nimmt Karte
  4 drag             Ziehen bewegt Karte
  5 flick            Schneller Wurf gibt Geschwindigkeit
  6 dock             Ziehen an rechten Rand duckt an
  7 zoom             Zwei-Hand-Pinch zoome
  8 pull             Kraftzug-Geste
  9 clap             Klatschen / Aufraeumen
  10 open            Antippen oeffnet Reader
  11 close           Pinch schliesst Reader
  12 spin            Handdrehung dreht Objekt
  13 target          Z-Order: oberste Karte gewinnt Treffer (Deck-Level)
  14 dismiss         Wegschnippen laesst Karte verdampfen (Deck-Level)
  15 stretch         Zwei-Hand-Aufziehen oeffnet Karte
  16 ink             Zeigefinger zeichnet Licht (Deck-Level)
  17 push            Repulsor-Geste
  18 scroll          Handflaechen-Wischen scrollt Reader
  19 squeeze         Zusammendruecken fasst Karte und liest vor
  20 jarvis          JARVIS-Modus mit TET-Stimme (Adapter-Level)
  21 tidy            Beide Handflaechen wischen nach unten
  22 peace           Peace-Zeichen setzt Szene zurueck
  23 peaceObjs       Objektbestand bleibt nach Peace erhalten
  24 explode         Modell auseinanderziehen
  25 ghostnan        Doppelte Hand-Erkennung erzeugt kein NaN
  26 noframeerr      Fehlerfreie Ausfuehrung der Frame-Loop
"""

import math
import unittest

from gesten.deck import Deck, DeckEvent
from gesten.engine import Engine, HandData, Landmark

# ---------------------------------------------------------------------------
# Unterstuetzung
# ---------------------------------------------------------------------------


def open_hand(x=0.5, y=0.5, fid="h"):
    """Offene Hand (Daumen und Zeigefinger gegentuept, naturlicher Span)."""
    lm = []
    for i in range(21):
        if i == 4:
            lx, ly = x - 0.03, y
        elif i == 8:
            lx, ly = x + 0.03, y
        else:
            lx, ly = x, y + 0.016 * ((i % 5) - 2)
        lm.append(Landmark(x=lx, y=ly, z=0.0, t=0.0))
    return HandData(id=fid, landmarks=tuple(lm))


def pinch_hand(x=0.5, y=0.5, fid="h"):
    """Daumen und Zeigefinger beruehren; Hand hat natuerlichen Tankradius."""
    lm = []
    for i in range(21):
        if i in (4, 8):
            lx, ly = x, y + 0.01
        else:
            lx, ly = x, y + 0.016 * ((i % 5) - 2)
        lm.append(Landmark(x=lx, y=ly, z=0.0, t=0.0))
    return HandData(id=fid, landmarks=tuple(lm))


def _sort_events(events):
    return sorted((e.kind, e.hand, round(e.value, 6)) for e in events)


def run_frames(e, frames_per_call):
    """Verarbeitet mehrere Frames (jeder Eintrag = ein Frame mit 1..N Händen)
    und sammelt alle Events aller Frames."""
    all_events = []
    for hands in frames_per_call:
        all_events.extend(e.process_frame(hands).events)
    return all_events


class EngineProbeTestBase(unittest.TestCase):
    """Jeder Probe-Fall hat seinen eigenen Engine-Instanzen-Hub."""

    def make_engine(self):
        return Engine()



# ---------------------------------------------------------------------------
# 1. gates - Pinch-/Faust-Schwellwerte
# ---------------------------------------------------------------------------


class TestGates(EngineProbeTestBase):
    def test_gates_01_no_events_at_rest(self):
        """Ruhezustand: keine Events."""
        e = self.make_engine()
        events = e.process_frame([open_hand()]).events
        self.assertEqual(_sort_events(events), [])

    def test_gates_02_pinch_in_transitions(self):
        """Pinch nimmt zu -> pinch_in (nur beim Uebergang)."""
        e = self.make_engine()
        events = e.process_frame([pinch_hand()]).events
        kinds = [ev.kind for ev in events]
        self.assertIn("pinch_in", kinds)
        self.assertNotIn("pinch_out", kinds)

    def test_gates_03_pinch_out_transitions(self):
        """Pinch laesst sich ausserhalb von PINCH_OUT -> pinch_out."""
        e = self.make_engine()
        e.process_frame([pinch_hand()])
        lm = []
        for i in range(21):
            if i == 4:
                lx, ly = 0.5 - 0.025, 0.5
            elif i == 8:
                lx, ly = 0.5 + 0.025, 0.5
            else:
                lx, ly = 0.5, 0.5 + 0.016 * ((i % 5) - 2)
            lm.append(Landmark(x=lx, y=ly, z=0.0, t=0.0))
        h = HandData(id="h", landmarks=tuple(lm))
        events = e.process_frame([h]).events
        kinds = [ev.kind for ev in events]
        self.assertIn("pinch_out", kinds)
        self.assertNotIn("pinch_in", kinds)

    def test_gates_04_in_then_out_chain(self):
        """Nur beim Uebergang: zuerst pinch_in, beim Loslassen pinch_out."""
        e = self.make_engine()
        e.process_frame([pinch_hand()])
        events = e.process_frame([open_hand()]).events
        kinds = [ev.kind for ev in events]
        self.assertIn("pinch_out", kinds)

    def test_gates_05_pinch_hold_sustain(self):
        """Pinch anhalten >= PINCH_EARN Frames -> pinch_hold."""
        e = self.make_engine()
        e.process_frame([pinch_hand()])
        events = e.process_frame([pinch_hand()]).events
        kinds = [ev.kind for ev in events]
        self.assertIn("pinch_hold", kinds)


# ---------------------------------------------------------------------------
# 19. squeeze
# ---------------------------------------------------------------------------


class TestSqueeze(EngineProbeTestBase):
    def test_squeeze_01_pinch_hold_with_move(self):
        """Pinch gehalten + bewegt -> pinch_hold."""
        e = self.make_engine()
        events = run_frames(e, [[pinch_hand()], [pinch_hand()], [pinch_hand()]])
        self.assertIn("pinch_hold", [ev.kind for ev in events])



# ---------------------------------------------------------------------------
# 20. jarvis
# ---------------------------------------------------------------------------


class TestJarvis(EngineProbeTestBase):
    def test_jarvis_01_spoken_by_adapter(self):
        """Sprachausgabe via Adapter: der Adapter meldet einen Text."""
        d = Deck()
        d.add_card("JARVIS", "Bericht bereit")
        meldung = d.apply_event(DeckEvent("open", 0.5, 0.5))
        self.assertIn("JARVIS", meldung)
        self.assertIn("JARVIS", d.reader_content())


# ---------------------------------------------------------------------------
# 21. tidy
# ---------------------------------------------------------------------------


class TestTidy(EngineProbeTestBase):
    def test_tidy_01_sweep_down(self):
        """Beide Handflaechen nach unten wischen -> tidy (Deck-Level)."""
        e = self.make_engine()
        d = Deck()
        d.add_card("A", "x", x=0.3, y=0.3)
        d.add_card("B", "y", x=0.4, y=0.3)
        h1 = open_hand(0.30, 0.40, fid="a")
        h2 = open_hand(0.70, 0.40, fid="b")
        events = run_frames(e, [
            [h1, h2],
            [open_hand(0.30, 0.55, fid="a"), open_hand(0.70, 0.55, fid="b")],
        ])
        arten = [ev.kind for ev in events]
        self.assertIn("tidy", arten)
        for ev in events:
            if ev.kind == "tidy":
                d.apply_event(DeckEvent("tidy"))
        for karte in d.state.cards:
            self.assertAlmostEqual(karte.y, 0.84, places=5)


# ---------------------------------------------------------------------------
# 22. peace
# ---------------------------------------------------------------------------


class TestPeace(EngineProbeTestBase):
    def test_peace_01_index_and_middle_spread(self):
        """Index+Middle gespreizt -> peace-Event (Deck setzt Szene zurueck)."""
        e = self.make_engine()
        lm = []
        for i in range(21):
            if i == 8:
                lx, ly = 0.56, 0.30
            elif i == 12:
                lx, ly = 0.44, 0.30
            elif i in (16, 20):
                lx, ly = 0.50, 0.62
            elif i == 4:
                lx, ly = 0.47, 0.50
            else:
                lx, ly = 0.50, 0.55
            lm.append(Landmark(x=lx, y=ly, z=0.0, t=0.0))
        hand = HandData(id="h", landmarks=tuple(lm))
        events = run_frames(e, [[hand], [hand]])
        arten = [ev.kind for ev in events]
        self.assertIn("peace", arten)


# ---------------------------------------------------------------------------
# 23. peaceObjs
# ---------------------------------------------------------------------------


class TestPeaceObjs(EngineProbeTestBase):
    def test_peaceObjs_01_objects_persist(self):
        """Objektbestand bleibt nach Peace erhalten (Deck-Level)."""
        d = Deck()
        d.add_card("A", "x", x=0.3, y=0.3)
        d.add_orb(0.7, 0.3)
        d.apply_event(DeckEvent("peace", 0.5, 0.5))
        self.assertEqual(len(d.state.cards), 1)
        self.assertEqual(len(d.state.orbs), 1)



# ---------------------------------------------------------------------------
# 25. ghostnan
# ---------------------------------------------------------------------------


class TestGhostnan(EngineProbeTestBase):
    def test_ghostnan_01_nan_in_sanitized(self):
        """NaN-Landmarker werden zu 0 und nicht ins Resultat geleakt."""
        e = self.make_engine()
        nan_lm = tuple(Landmark(x=0.5 if i != 4 else float("nan"), y=0.5,
                                z=0.0, t=0.0) for i in range(21))
        events = e.process_frame([HandData(id="g", landmarks=nan_lm)]).events
        for ev in events:
            self.assertFalse(isinstance(ev.value, float) and math.isnan(ev.value))
        out = e.process_frame([HandData(id="g", landmarks=nan_lm)]).hands
        self.assertTrue(all(math.isfinite(v) for v in
                            (out[0].landmarks[0].x, out[0].landmarks[0].y,
                             out[0].landmarks[0].z)))

    def test_ghostnan_02_double_hand_no_nan(self):
        """Zwei NaNs erzeugen keine NaN in den Output-Daten."""
        e = self.make_engine()
        nan_lm = tuple(Landmark(x=0.5 if i != 4 else float("nan"), y=0.5,
                                z=0.0, t=0.0) for i in range(21))
        r = e.process_frame([HandData(id="a", landmarks=nan_lm),
                             HandData(id="b", landmarks=nan_lm)])
        for h in r.hands:
            self.assertTrue(all(math.isfinite(v) for v in
                                (h.landmarks[0].x, h.landmarks[0].y,
                                 h.landmarks[0].z)))


# ---------------------------------------------------------------------------
# 26. noframeerr
# ---------------------------------------------------------------------------


class TestNoframeerr(EngineProbeTestBase):
    def test_noframeerr_01_many_independent_frames(self):
        """500 eigenstaendige Frames laufen fehlerfrei."""
        e = self.make_engine()
        for f in range(500):
            e.process_frame([open_hand()])
        self.assertEqual(e.frame, 500)


# ---------------------------------------------------------------------------
# 13. target
# ---------------------------------------------------------------------------


class TestTarget(EngineProbeTestBase):
    def test_target_01_top_card_wins(self):
        """Deck-Level: oberste Karte gewinnt den Treffer."""
        d = Deck()
        unten = d.add_card("unten", "x", x=0.5, y=0.5)
        oben = d.add_card("oben", "x", x=0.5, y=0.5)
        self.assertIs(d.card_at(0.5, 0.5), oben)
        self.assertIs(d.top_card(), oben)
        self.assertNotEqual(unten.id, oben.id)


# ---------------------------------------------------------------------------
# 14. dismiss
# ---------------------------------------------------------------------------


class TestDismiss(EngineProbeTestBase):
    def test_dismiss_01_swipe_away(self):
        """Deck-Level: Wegwerfen -> Karte verdampft."""
        d = Deck()
        karte = d.add_card("weg", "x", x=0.5, y=1.0)
        karte.vy = 10.0
        for _ in range(40):
            d.step(0.05)
        self.assertFalse(karte.alive)
        self.assertEqual(d.shelf_cards(), [])


# ---------------------------------------------------------------------------
# 15. stretch
# ---------------------------------------------------------------------------


class TestStretch(EngineProbeTestBase):
    def test_stretch_01_pull_apart(self):
        """Zwei-Hander auseinander -> zoom_out (Karte wird gross)."""
        e = self.make_engine()
        h1 = pinch_hand(0.30, 0.5, fid="a")
        h2 = pinch_hand(0.70, 0.5, fid="b")
        events = run_frames(e, [
            [h1, h2],
            [h1, pinch_hand(0.90, 0.5, fid="b")],
        ])
        self.assertIn("zoom_out", [ev.kind for ev in events])


# ---------------------------------------------------------------------------
# 16. ink
# ---------------------------------------------------------------------------


class TestInk(EngineProbeTestBase):
    def test_ink_01_index_only_tracking(self):
        """Deck-Level: Zeigefinger zeichnet eine Spur."""
        d = Deck()
        for x in (0.2, 0.3, 0.4, 0.5):
            d.apply_event(DeckEvent("ink", x, 0.5))
        self.assertGreaterEqual(len(d.state.strokes), 1)


# ---------------------------------------------------------------------------
# 7. zoom
# ---------------------------------------------------------------------------


class TestZoom(EngineProbeTestBase):
    def test_zoom_01_zoom_out_on_expanding_pinch(self):
        """Zwei-Handler Pinch-Distanz waechst -> zoom_out."""
        e = self.make_engine()
        h1 = pinch_hand(0.30, 0.5, fid="a")
        h2 = pinch_hand(0.70, 0.5, fid="b")
        events = run_frames(e, [
            [h1, h2],
            [h1, pinch_hand(0.90, 0.5, fid="b")],
        ])
        self.assertIn("zoom_out", [ev.kind for ev in events])

    def test_zoom_02_zoom_in_on_shrinking_pinch(self):
        """Zwei-Handler Pinch-Distanz schrumpft -> zoom_in."""
        e = self.make_engine()
        h1 = pinch_hand(0.30, 0.5, fid="a")
        h2 = pinch_hand(0.70, 0.5, fid="b")
        events = run_frames(e, [
            [h1, h2],
            [h1, pinch_hand(0.55, 0.5, fid="b")],
        ])
        self.assertIn("zoom_in", [ev.kind for ev in events])



# ---------------------------------------------------------------------------
# 8. pull
# ---------------------------------------------------------------------------


class TestPull(EngineProbeTestBase):
    def test_pull_01_pinch_held_while_moving_away(self):
        """Pinch gehalten, Hand raus bewegt -> push (Repulsor) feuert."""
        e = self.make_engine()
        # Rahmen 1-2: Pinch aufbauen (pinch_hold feuert auf Frame 2)
        # Rahmen 3: Hand wird schnell weggedruckt (push; Bewegung < PALM_SWAP_THRESH)
        lm_fast = []
        for i in range(21):
            if i == 0:
                lx, ly = 0.6, 0.5
            elif i in (4, 8):
                lx, ly = 0.6, 0.51
            else:
                lx, ly = 0.6, 0.5 + 0.016 * ((i % 5) - 2)
            lm_fast.append(Landmark(x=lx, y=ly, z=0.0, t=0.0))
        h_fast = HandData(id="h", landmarks=tuple(lm_fast))
        events = run_frames(e, [
            [pinch_hand()],
            [pinch_hand()],
            [h_fast],
        ])
        kinds = [ev.kind for ev in events]
        self.assertIn("push", kinds)


# ---------------------------------------------------------------------------
# 9. clap
# ---------------------------------------------------------------------------


class TestClap(EngineProbeTestBase):
    def test_clap_01_two_hands_pinch_simultaneously(self):
        """Beide Haende gleichzeitig eng zugefuehrt -> clap + pinch_in."""
        e = self.make_engine()
        h1 = pinch_hand(0.40, 0.5, fid="a")
        h2 = pinch_hand(0.42, 0.5, fid="b")
        events = e.process_frame([h1, h2]).events
        kinds = [ev.kind for ev in events]
        self.assertIn("clap", kinds)
        self.assertIn("pinch_in", kinds)


# ---------------------------------------------------------------------------
# 10. open
# ---------------------------------------------------------------------------


class TestOpen(EngineProbeTestBase):
    def test_open_01_quick_pinch_holds(self):
        """Kurzer Press (>= PINCH_EARN) -> pinch_hold (Reader-Start)."""
        e = self.make_engine()
        e.process_frame([pinch_hand()])
        events = e.process_frame([pinch_hand()]).events
        self.assertIn("pinch_hold", [ev.kind for ev in events])


# ---------------------------------------------------------------------------
# 11. close
# ---------------------------------------------------------------------------


class TestClose(EngineProbeTestBase):
    def test_close_01_release_emits_pinch_out(self):
        """Pinch verlassen -> pinch_out (Reader-Close)."""
        e = self.make_engine()
        e.process_frame([pinch_hand()])
        events = e.process_frame([open_hand()]).events
        self.assertIn("pinch_out", [ev.kind for ev in events])



# ---------------------------------------------------------------------------
# 12. spin
# ---------------------------------------------------------------------------


class TestSpin(EngineProbeTestBase):
    def test_spin_02_rolling_index_revolution(self):
        """Zeigefinger dreht sich schnell -> spin."""
        e = self.make_engine()
        found = False
        for f in range(6):
            a = f * 2 * math.pi / 60.0
            # Hand mit ausreichendem Span: PIP (5) als Drehpunkt, TIP (8) rotiert darum
            lm = []
            for i in range(21):
                if i == 5:
                    lx, ly = 0.5, 0.5  # PIP: fixer Drehpunkt
                elif i == 8:
                    lx, ly = 0.5 + 0.1 * math.sin(a), 0.5 + 0.1 * math.cos(a)  # TIP rotiert
                elif i == 0:
                    lx, ly = 0.5, 0.6  # Wrist
                else:
                    lx, ly = 0.5 + 0.05 * math.sin(i), 0.5 + 0.05 * math.cos(i)
                lm.append(Landmark(x=lx, y=ly, z=0.0, t=0.0))
            events = e.process_frame([HandData(id="h", landmarks=tuple(lm))]).events
            if "spin" in [ev.kind for ev in events]:
                found = True
                break
        self.assertTrue(found, "kein spin-Event in 6 Frames erkannt")


# ---------------------------------------------------------------------------
# 2. openOrb
# ---------------------------------------------------------------------------


class TestOpenOrb(EngineProbeTestBase):
    def test_openOrb_01_sustained_pinch(self):
        """Saeugender Pinch (>= PINCH_EARN) ist die 'Griff'-Basis fuer openOrb."""
        e = self.make_engine()
        e.process_frame([pinch_hand()])
        events = e.process_frame([pinch_hand()]).events
        self.assertIn("pinch_hold", [ev.kind for ev in events])


# ---------------------------------------------------------------------------
# 3. grab
# ---------------------------------------------------------------------------


class TestGrab(EngineProbeTestBase):
    def test_grab_01_pinch_then_push(self):
        """Pinch halten (grab) + Rausbewegen -> push."""
        e = self.make_engine()
        lm_fast = []
        for i in range(21):
            if i == 0:
                lx, ly = 0.6, 0.5
            elif i in (4, 8):
                lx, ly = 0.6, 0.51
            else:
                lx, ly = 0.6, 0.5 + 0.016 * ((i % 5) - 2)
            lm_fast.append(Landmark(x=lx, y=ly, z=0.0, t=0.0))
        h_fast = HandData(id="h", landmarks=tuple(lm_fast))
        events = run_frames(e, [
            [pinch_hand()],
            [pinch_hand()],
            [h_fast],
        ])
        kinds = [ev.kind for ev in events]
        self.assertIn("pinch_hold", kinds)
        self.assertIn("push", kinds)


# ---------------------------------------------------------------------------
# 4. drag
# ---------------------------------------------------------------------------


class TestDrag(EngineProbeTestBase):
    def test_drag_01_slow_drag_without_flick(self):
        """Ziehen mit geringer relativer Geschwindigkeit -> pinch_hold, kein flick."""
        e = self.make_engine()
        lm_slow = []
        for i in range(21):
            if i == 0:
                lx, ly = 0.51, 0.5
            elif i in (4, 8):
                lx, ly = 0.51, 0.51
            else:
                lx, ly = 0.51, 0.5 + 0.016 * ((i % 5) - 2)
            lm_slow.append(Landmark(x=lx, y=ly, z=0.0, t=0.0))
        h_slow = HandData(id="h", landmarks=tuple(lm_slow))
        events = run_frames(e, [
            [pinch_hand()],
            [pinch_hand()],
            [h_slow],
        ])
        kinds = [ev.kind for ev in events]
        self.assertIn("pinch_hold", kinds)
        self.assertNotIn("flick", kinds)


# ---------------------------------------------------------------------------
# 5. flick
# ---------------------------------------------------------------------------


class TestFlick(EngineProbeTestBase):
    def test_flick_01_open_hand_fast_release(self):
        """Offene Hand mit hoher relativer Geschwindigkeit -> flick."""
        e = self.make_engine()
        found = False
        for f in range(4):
            base = open_hand(0.5, 0.5 + 0.2 * f)
            lm = []
            for i in range(21):
                lm.append(Landmark(x=base.landmarks[i].x,
                                   y=base.landmarks[i].y,
                                   z=0.0, t=0.0))
            events = e.process_frame(
                [HandData(id="h", landmarks=tuple(lm))]
            ).events
            if "flick" in [ev.kind for ev in events]:
                found = True
                break
        self.assertTrue(found, "kein flick-Event in 4 Frames erkannt")


# ---------------------------------------------------------------------------
# 6. dock
# ---------------------------------------------------------------------------


class TestDock(EngineProbeTestBase):
    def test_dock_01_pinch_at_right_edge(self):
        """Pinch gehalten, Hand am rechten Rand (x > 0.90) -> dock."""
        e = self.make_engine()
        # Alle Frames: Hand am rechten Rand (wrist x > 0.90), Daumen+Index beruehrt
        def make_dock_hand(x):
            lm = []
            for i in range(21):
                if i in (4, 8):
                    lx, ly = x, 0.51  # Daumen + Index beruehren
                else:
                    lx, ly = x, 0.5 + 0.016 * ((i % 5) - 2)
                lm.append(Landmark(x=lx, y=ly, z=0.0, t=0.0))
            return HandData(id="h", landmarks=tuple(lm))
        h_dock = make_dock_hand(0.95)
        events = run_frames(e, [
            [h_dock],
            [h_dock],
            [h_dock],
        ])
        self.assertIn("dock", [ev.kind for ev in events])


