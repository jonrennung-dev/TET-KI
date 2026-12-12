"""HOLO-Gesten-Engine (reiner Python, keine Qt/OpenCV-Abhängigkeiten).

Portiert die Schwellwerte aus ``holo.html?probe=1`` (Arbeit M5, docs/plan.md §7.1):

- PINCH_IN = 0.30, PINCH_OUT = 0.42, PINCH_EARN = 2 (Frames)
- AMP = 1.45      (zentraler Greifradius für den gesamten Bildschirm)
- SPAN_MIN = 0.025 (Ausblenden von Hintergrund-Phantomen)

Schnittstelle
-------------
* ``OneEuroFilter`` - Rauschunterdrückung (Casiez et al. portiert).
* ``HandData`` - Ein Hand-Frame: id + 21 Landmark-Punkte (x, y, z, t) + Zeitstempel.
* ``Engine.process_frame(hands)`` - Wird von ``tracker.py`` (Kamera/MediaPipe) und
  ``deck.py`` (Simulationsmodus) aufgerufen. Liefert pro Frame die erkannten
  Primitive (``Event``-Listen) und die gefilterten Hand-Daten.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

# ------------------------------------------------------------- Schwellwerte
# Exakt aus holo.html?probe=1 (docs/plan.md §7.1). Keine Annahmen, daher
# Module-Globale statt einer Config-Klasse.
PINCH_IN = 0.30      # Pinch-Abstand (normiert) -> Finger in Greiftiefe
PINCH_OUT = 0.42     # Pinch-Abstand -> Finger vollständig getrennt
PINCH_EARN = 2       # Frames, die ein Pinch anhalten muss (Sustain)
AMP = 1.45           # Zentraler Greifradius (relationelle Geschwindigkeit)
SPAN_MIN = 0.025     # Mindest-Span zum Ausblenden von Hintergrund-Phantomen

THUMB = 4            # Thumb-Tip (MediaPipe-Hand-Landmark-Index)
INDEX = 8            # Index-Fingertip

PALM_SWAP_THRESH = 0.25   # Palm-Distanz (normiert 3D) -> gleiche Hand-Slot
SPIN_RATE = 2.0           # rad/s -> "spin" auslösen
SCROLL_SPEED = 0.30       # rel. Geschwindigkeit für Wisch-Scroll
FLICK_SPEED = AMP         # rel. Geschwindigkeit -> "flick"
Flick_SPEED = FLICK_SPEED  # Kompatibilitaetsname (alte Schreibweise)

# Zusaetzliche Schwellwerte fuer die Deck-Primitives (M5).
PEACE_SPREAD = 0.45       # Abstand Index-/Mittelfingerspitze relativ zur Handspanne
FINGER_CURL = 0.55        # Finger gilt als gestreckt, wenn Spitze-PIP > Faktor * Span
TIDY_DOWN_SPEED = 0.35    # Handflaechen muessen deutlich nach unten wischen
SQUEEZE_SPEED = 0.40      # rel. Aenderungsrate der Palm-Distanz


# ------------------------------------------------------------ datenmodelle
@dataclass(frozen=True)
class Landmark:
    """Einen 3D-Punkt einer Hand (normalisiert, Camera-Koordinaten)."""

    x: float
    y: float
    z: float
    t: float = 0.0


@dataclass(frozen=True)
class HandData:
    """Alle Daten einer erkannten Hand für einen Frame."""

    id: str
    landmarks: tuple[Landmark, ...]
    t: float = 0.0

    def __post_init__(self) -> None:
        if len(self.landmarks) != 21:
            raise ValueError(
                f"HandData erwartet 21 Landmarker, hat {len(self.landmarks)}"
            )


@dataclass(frozen=True)
class Event:
    """Ein einziges Gestenerkennungs-Ergebnis."""

    kind: str
    hand: str
    frame: int
    value: float = 0.0


@dataclass
class HandState:
    """Interner Zustand einer Hand-Slot (nach ``assign_hands``)."""

    hand: HandData
    id: str
    pinch_hold_fired: bool = False
    hold_frames: int = 0
    prev_palm: tuple[float, float, float] = field(default_factory=lambda: (0.0, 0.0, 0.0))
    prev_dir: tuple[float, float] = (0.0, 0.0)
    pinch_prev: float = 1.0
    active: bool = True
    landmarks: tuple[Landmark, ...] | None = None


@dataclass
class EngineResult:
    """Ermittlungsergebnis eines einzelnen Frames."""

    events: list[Event]
    hands: list[HandData]
# --------------------------------------------------------------- Engine
class Engine:
    """HOLO-Gesten-Engine für einen Frame-Stream (reiner Python).

    Verarbeitungspipeline pro Frame: Nutzdaten aufräumen -> Hand-IDs
    stabil halten (Palm-Distanz) -> One-Euro-Filter -> Primitive.
    """

    def __init__(self) -> None:
        self._hand_states: dict[str, HandState] = {}
        self._filters: dict[str, list[OneEuroFilter]] = {}
        self._prev_pdist: dict[tuple[str, str], float] = {}
        self._frame = 0
        self._dt = 1.0 / 60.0

    def reset(self) -> None:
        self._hand_states.clear()
        self._filters.clear()
        self._prev_pdist.clear()
        self._frame = 0

    @property
    def frame(self) -> int:
        return self._frame

    def process_frame(self, hands: list[HandData],
                      dt: float = 1.0 / 60.0) -> EngineResult:
        """Ein Frame verarbeiten. Liefert ``EngineResult`` mit Events + aktuellen
        Hand-Daten (gefiltert, stabilen IDs)."""
        self._dt = dt
        events: list[Event] = []
        cleaned: list[HandData] = []
        for h in hands:
            clean_lm = tuple(
                Landmark(_finite(l.x), _finite(l.y), _finite(l.z), _finite(l.t))
                for l in h.landmarks
            )
            cleaned.append(HandData(h.id, clean_lm, _finite(h.t)))
        if not cleaned:
            self._frame += 1
            return EngineResult(events, [])

        previous = [self._hand_states[i] for i in list(self._hand_states.keys())]
        assigned = assign_hands(cleaned, previous, dt)
        for st in assigned:
            if st.prev_palm == (0.0, 0.0, 0.0):
                # Erster Frame: keine Geschwindigkeit (keine vorherige Position)
                st.prev_palm = (st.hand.landmarks[0].x,
                                st.hand.landmarks[0].y,
                                st.hand.landmarks[0].z)
            if st.id not in self._filters:
                self._filters[st.id] = [OneEuroFilter() for _ in range(3)]
            self._hand_states[st.id] = st

        # Paarbasierte Primitive (Zoom, Scroll) über die Slots
        for i in range(len(assigned)):
            for j in range(i + 1, len(assigned)):
                a, b = assigned[i], assigned[j]
                va = hand_velocity(a.hand, a.prev_palm, dt)
                vb = hand_velocity(b.hand, b.prev_palm, dt)
                if va > SCROLL_SPEED and vb > SCROLL_SPEED and (va > 0.0) == (vb > 0.0):
                    events.append(Event("scroll", "pair", self._frame, va + vb))
                pdist = palm_dist_3d(_palm(a.hand.landmarks), _palm(b.hand.landmarks))
                key = tuple(sorted((a.id, b.id)))
                if key in self._prev_pdist:
                    prev = self._prev_pdist[key]
                    if pdist < prev * 0.99:
                        events.append(Event("zoom_in", "pair", self._frame, pdist))
                    elif pdist > prev * 1.01:
                        events.append(Event("zoom_out", "pair", self._frame, pdist))
                prev_dist = self._prev_pdist.get(key)
                self._prev_pdist[key] = pdist
                # Clap: beide Haende gleichzeitig gePincht (Daumen+Index beruehren)
                pa = pinch_distance(a.hand.landmarks)
                pb = pinch_distance(b.hand.landmarks)
                if pa <= PINCH_IN and pb <= PINCH_IN:
                    events.append(Event("clap", "pair", self._frame, 0.0))
                # Squeeze: beide Haende greifen und ziehen sich zusammen.
                # Explode wurde entfernt - stattdessen nur noch squeeze erkannen.
                if (pa <= PINCH_IN and pb <= PINCH_IN
                        and prev_dist is not None and prev_dist > 1e-6):
                    ratio = pdist / prev_dist
                    if ratio <= 0.92:
                        events.append(Event("squeeze", "pair", self._frame, pdist))
                    # explode wurde entfernt - kein explode mehr
                # Tidy: beide Handflaechen wischen deutlich nach unten.
                down_a = (a.hand.landmarks[0].y - a.prev_palm[1]) / max(dt, 1e-9)
                down_b = (b.hand.landmarks[0].y - b.prev_palm[1]) / max(dt, 1e-9)
                if down_a > TIDY_DOWN_SPEED and down_b > TIDY_DOWN_SPEED:
                    events.append(Event("tidy", "pair", self._frame, min(down_a, down_b)))

        for st in assigned:
            lm = st.hand.landmarks
            span = hand_span(lm)
            pdist = pinch_distance(lm)
            vel = hand_velocity(st.hand, st.prev_palm, dt)
            rot = hand_rotation_speed(st.hand, st.prev_dir, dt)
            st.prev_palm = (st.hand.landmarks[0].x, st.hand.landmarks[0].y,
                            st.hand.landmarks[0].z)
            # Richtung des Zeigefingers für Spin-Detektion im nächsten Frame merken
            _p = lm[INDEX - 3]
            _t = lm[INDEX]
            st.prev_dir = (0.0, math.atan2(_t.y - _p.y, _t.x - _p.x))
            f = self._filters[st.id]
            st.landmarks = tuple(
                Landmark(f[0](_finite(l.x, dt)), f[1](_finite(l.y, dt)),
                         f[2](_finite(l.z, dt)), _finite(l.t))
                for l in lm
            )
            events.extend(classify_hand(st.hand, st, dt, span, pdist, vel, rot))
            if st.landmarks is not None:
                st.hand = HandData(st.hand.id, st.landmarks, st.hand.t)
        for st in assigned:
            if not st.active:
                events.append(Event("ghost_phase", st.id, self._frame, 0.0))
        self._frame += 1
        return EngineResult(events, [st.hand for st in assigned])

# ------------------------------------------------------------- Klassifikation
def classify_hand(hand: HandData, st: HandState, dt: float,
                  span: float, pinch_dist: float, vel: float,
                  rot: float) -> list[Event]:
    """Einzelne Hand pro Frame -> primitive Events (rein, keine Mutation).

    Zählt Pinch-Sustain, feuert Pinch-In/Out, Flick, Spin, Push und Dock.
    """
    events: list[Event] = []
    if span < SPAN_MIN:
        if st.active:
            st.active = False
            events.append(Event("phantom_phase", st.id, 0, span))
        return events
    if not st.active:
        st.active = True
    # Cross transitions (only on change, not every position).
    # Hysterese: zu <= PINCH_IN, offen > PINCH_OUT.
    if st.pinch_prev <= PINCH_IN and pinch_dist > PINCH_OUT:
        events.append(Event("pinch_out", st.id, 0, pinch_dist))
    elif st.pinch_prev > PINCH_OUT and pinch_dist <= PINCH_IN:
        events.append(Event("pinch_in", st.id, 0, pinch_dist))

    # Pinch-Sustain (Sustain-Z�hlung)
    if pinch_dist <= PINCH_IN:
        st.hold_frames += 1
        if not st.pinch_hold_fired and st.hold_frames >= PINCH_EARN:
            st.pinch_hold_fired = True
            events.append(Event("pinch_hold", st.id, 0, pinch_dist))
    else:
        st.hold_frames = 0
        st.pinch_hold_fired = False
    st.pinch_prev = pinch_dist
    rel = vel / max(span, 1e-9)
    if rel > FLICK_SPEED and st.hold_frames == 0 and pinch_dist >= PINCH_OUT:
        events.append(Event("flick", st.id, 0, rel))
    if abs(rot) > SPIN_RATE:
        events.append(Event("spin", st.id, 0, rot))
    if st.hold_frames >= PINCH_EARN and rel > AMP * 0.8:
        events.append(Event("push", st.id, 0, rel))
    if st.hold_frames >= PINCH_EARN and hand.landmarks[0].x > 0.90:
        events.append(Event("dock", st.id, 0, hand.landmarks[0].x))
    # Fingerposen: peace (Index+Middle gestreckt, Ring+Pinky eingerollt),
    # ink (nur Zeigefinger gestreckt).
    lm = hand.landmarks
    index_ext = finger_extension(lm, INDEX)
    middle_ext = finger_extension(lm, 12)
    ring_ext = finger_extension(lm, 16)
    pinky_ext = finger_extension(lm, 20)
    if (index_ext > FINGER_CURL and middle_ext > FINGER_CURL
            and ring_ext < FINGER_CURL and pinky_ext < FINGER_CURL):
        events.append(Event("peace", st.id, 0, finger_spread(lm, INDEX, 12)))
    if (index_ext > FINGER_CURL and middle_ext < FINGER_CURL
            and ring_ext < FINGER_CURL and pinky_ext < FINGER_CURL):
        events.append(Event("ink", st.id, 0, index_ext))
    return events


# ------------------------------------------------------------- Zuweisung
def assign_hands(hands: list[HandData], states: list[HandState],
                 dt: float = 1.0 / 60.0) -> list[HandState]:
    """Persistente Hand-Identitäten über minimale Palm-Distanz (3D).

    Lässt sich eine neue Detektion einer bekannten Hand zuordnen (Palm
    nicht weiter als ``PALM_SWAP_THRESH`` entfernt), um Slot-Swapping zu
    vermeiden. Neue Hands erhalten neuen Slots.
    """
    assigned: list[HandState] = []
    used: set[int] = set()
    for hand in hands:
        best: Optional[HandState] = None
        best_idx: Optional[int] = None
        best_dist = PALM_SWAP_THRESH
        for i, st in enumerate(states):
            if i in used:
                continue
            d = palm_dist_3d(_palm(st.hand.landmarks), _palm(hand.landmarks))
            if d < best_dist:
                best = st
                best_idx = i
                best_dist = d
        if best is None:
            best = HandState(hand=hand, id=f"hand_{len(states) + len(assigned)}")
            states.append(best)
            used.add(len(states) - 1)  # Neuer Slot sofort als belegt markieren
        else:
            best.hand = hand
            used.add(best_idx)  # Richtigen Slot-Index merken, nicht Loop-Variable i
        assigned.append(best)
    return assigned

# ------------------------------------------------------------- Hilfen
def _finite(x: float, fallback: float = 0.0) -> float:
    """Nur endliche Werte; alle anderen (NaN/Inf) durch ``fallback`` ersetzen."""
    try:
        return x if math.isfinite(x) else fallback
    except TypeError:  # pragma: no cover - nicht numerische Artefakte
        return fallback


def hand_span(landmarks: tuple[Landmark, ...]) -> float:
    """Tankradius = halber größter Abstand zweier Landmarker.

    Phantome (blinzelnde Tracker) haben einen minimalen Tankradius und werden
    von der Engine als ungültig markiert (SPAN_MIN).
    """
    best = 0.0
    n = len(landmarks)
    for i in range(n):
        li = landmarks[i]
        for j in range(i + 1, n):
            lj = landmarks[j]
            dx = li.x - lj.x
            dy = li.y - lj.y
            dz = li.z - lj.z
            d = math.sqrt(dx * dx + dy * dy + dz * dz)
            if d > best:
                best = d
    return best / 2.0


def palm_dist_3d(a: Landmark, b: Landmark) -> float:
    """Euclidean Distance der Palm-Positionen (Landmark 0)."""
    dx = a.x - b.x
    dy = a.y - b.y
    dz = a.z - b.z
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def _palm(landmarks: tuple[Landmark, ...]) -> Landmark:
    """Palm-Position = Wrist (Landmark 0) - robustester Referenz-Kennwert."""
    if not landmarks:
        return Landmark(0.0, 0.0, 0.0, 0.0)
    return landmarks[0]


def _nth(landmarks: tuple[Landmark, ...], idx: int) -> Landmark:
    if idx < 0 or idx >= len(landmarks):
        return Landmark(0.0, 0.0, 0.0, 0.0)
    return landmarks[idx]


FINGER_TIPS = (8, 12, 16, 20)


def finger_extension(landmarks: tuple[Landmark, ...], tip: int) -> float:
    """Wie gestreckt ist ein Finger? 1.0 = so gestreckt wie der laengste.

    Vergleicht die Strecke PIP->TIP mit der laengsten Fingerspitze der Hand.
    Ein eingerollter Finger liegt deutlich unter dem laengsten Finger, ein
    gestreckter liegt nahe daran. Das ist unabhaengig von der Handgroesse.
    """
    laenge = _finger_length(landmarks, tip)
    if laenge <= 0.0:
        return 0.0
    laengster = max((_finger_length(landmarks, t) for t in FINGER_TIPS), default=0.0)
    if laengster <= 0.0:
        return 0.0
    return laenge / laengster


def _finger_length(landmarks: tuple[Landmark, ...], tip: int) -> float:
    """Laenge eines Fingers (PIP -> TIP) in normalisierten Bildkoordinaten."""
    if len(landmarks) <= tip:
        return 0.0
    pip = _nth(landmarks, tip - 3)
    tipp = _nth(landmarks, tip)
    return math.sqrt((pip.x - tipp.x) ** 2 + (pip.y - tipp.y) ** 2 + (pip.z - tipp.z) ** 2)


def finger_spread(landmarks: tuple[Landmark, ...], a: int, b: int) -> float:
    """Abstand zweier Fingerspitzen relativ zur Handspanne."""
    if len(landmarks) <= max(a, b):
        return 0.0
    pa = _nth(landmarks, a)
    pb = _nth(landmarks, b)
    span = max(hand_span(landmarks), 1e-9)
    dist = math.sqrt((pa.x - pb.x) ** 2 + (pa.y - pb.y) ** 2 + (pa.z - pb.z) ** 2)
    return dist / span


def pinch_distance(landmarks: tuple[Landmark, ...]) -> float:
    """Abstand Daumen-Spitzen (THUMB) und Zeigefingertipps (INDEX) normiert
    auf den Tankradius der Hand.

    0.0 = vollständig berührt, >0.4 = gestreckt.
    """
    if len(landmarks) <= max(THUMB, INDEX):
        return 1.0
    a = landmarks[THUMB]
    b = landmarks[INDEX]
    d = math.sqrt((a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2)
    span = hand_span(landmarks)
    return d / max(span, 1e-9)


def hand_velocity(hand: HandData, prev_palm: tuple[float, float, float],
                  dt: float) -> float:
    """Geschwindigkeit der Wrist-Position pro Sekunde."""
    if dt <= 0.0:
        dt = 1.0 / 60.0
    dx = _finite(hand.landmarks[0].x) - prev_palm[0]
    dy = _finite(hand.landmarks[0].y) - prev_palm[1]
    dz = _finite(hand.landmarks[0].z) - prev_palm[2]
    return math.sqrt(dx * dx + dy * dy + dz * dz) / dt


def hand_rotation_speed(hand: HandData, prev_dir: Optional[tuple[float, float]],
                        dt: float) -> float:
    """Rotationsgeschwindigkeit des Zeigefingers (Zeigertipp->Fingergelenk)
    in Radian/Bogenmaß pro Sekunde (normiert, nicht-besondere).
    """
    if dt <= 0.0:
        dt = 1.0 / 60.0
    if len(hand.landmarks) <= INDEX:
        return 0.0
    p = _nth(hand.landmarks, INDEX - 3)   # Fingergelenk (PIP)
    t = _nth(hand.landmarks, INDEX)       # Fingertipp
    if p.x == 0.0 and p.y == 0.0 and t.x == 0.0 and t.y == 0.0:
        return 0.0
    cur = math.atan2(t.y - p.y, t.x - p.x)
    if prev_dir is None or prev_dir == (0.0, 0.0):
        return 0.0
    d = (cur - prev_dir[1])
    d = (d + math.pi) % (2 * math.pi) - math.pi
    return d / dt


class OneEuroFilter:
    """One-Euro-Filter (Casiez et al., 2012) - portiert aus dem Android-Beispiel.

    Lässt langsame Bewegungen nah am Original, unterdrückt Rauschen bei
    langsamen Wackeln und reagiert bei schnellen Bewegungen sofort.
    Anwendbar pro Kanal (x, y, z) je Hand.
    """

    def __init__(self, freq: float = 60.0, min_cutoff: float = 0.01,
                 beta: float = 0.0001, d_cutoff: float = 0.01) -> None:
        self.freq = freq
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.d_cutoff = d_cutoff
        self.ph: Optional[float] = None      # letzter gefilterter Wert
        self.lo: float = 0.0                 # letzte "Geschwindigkeits-Ansatz"

    def __call__(self, x: float, dt: float = 1.0 / 60.0) -> float:
        x = float(x)
        if self.ph is None:
            self.ph = x
            self.lo = 0.0
            return x
        if dt <= 0.0:
            dt = 1.0 / self.freq
        # Geschwindigkeits-Ansatz (unten begrenzt)
        d = abs(x - self.ph) / dt
        # Adaptiv Gitterfrequenz: bei schnellen Bewegungen größer -> weniger Glättung
        cutoff = self.min_cutoff + self.beta * max(0.0, d - self.d_cutoff)
        alpha = cutoff / (cutoff + self.freq)
        current = self.ph + alpha * (x - self.ph)
        self.ph = current
        self.lo = max(self.lo, d)
        return current

