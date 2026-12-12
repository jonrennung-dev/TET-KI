"""Optionaler Kamera-Tracker fuer das TET Deck.

MediaPipe ist eine optionale Abhaengigkeit: fehlt sie (oder fehlt OpenCV),
laeuft der Tracker im "nur Maus"-Modus weiter. Kamera-Zugriff ist
standardmaessig AUS und wird nur nach ausdruecklicher Bestaetigung
aktiviert (AGENTS.md: Kamera-Indikator, keine Aufzeichnung).

Aufrufer liest ``tracker.available`` (Kamera nutzbar), ``tracker.active``
(Tracking laeuft) und ``tracker.latest`` (letztes Ergebnis).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

try:  # pragma: no cover - abhaengig von der Umgebung
    import cv2
except Exception:  # pragma: no cover
    cv2 = None

try:  # pragma: no cover - optionale Abhaengigkeit
    import mediapipe as mp
except Exception:  # pragma: no cover
    mp = None

MEDIAPIPE_FINGER_TIPS = (8, 12, 16, 20)
MAX_AGES = 30


@dataclass
class HandPoint:
    """Eine Handposition in normalisierten Bildkoordinaten."""

    x: float = 0.0
    y: float = 0.0
    present: bool = False


@dataclass
class TrackerResult:
    """Ergebnis eines Tracker-Frames."""

    hands: list[HandPoint] = field(default_factory=list)
    frame_no: int = 0
    ok: bool = False


class CameraTracker:
    """Kamera-Tracker auf Basis von MediaPipe Hands (optional).

    Ohne MediaPipe ist ``backend_available`` False und alle Methoden sind
    harmlose No-Ops. Es werden keine Bilder gespeichert oder gesendet.
    """

    def __init__(self, camera_index: int = 0, max_hands: int = 2) -> None:
        self.camera_index = camera_index
        self.max_hands = max_hands
        self._cap = None
        self._hands = None
        self._active = False
        self._frame_no = 0
        self.latest = TrackerResult()
        self.last_error: str = ""

    # ----------------------------------------------------------- Status
    @property
    def backend_available(self) -> bool:
        """Sind MediaPipe und OpenCV installiert?"""
        return mp is not None and cv2 is not None

    @property
    def available(self) -> bool:
        """Ist der Tracker nutzbar?"""
        return self.backend_available and self._active

    @property
    def active(self) -> bool:
        return self._active

    # ---------------------------------------------------------- Steuerung
    def start(self) -> bool:
        """Startet Kamera und Tracker. Gibt Erfolg zurueck."""
        if not self.backend_available:
            self.last_error = "MediaPipe fehlt - nur Maus-Fallback."
            return False
        if self._active:
            return True
        try:
            self._cap = cv2.VideoCapture(self.camera_index)
            if not self._cap.isOpened():
                self.last_error = "Kamera konnte nicht geoeffnet werden."
                self._cap.release()
                self._cap = None
                return False
            self._hands = mp.solutions.hands.Hands(
                static_image_mode=False,
                max_num_hands=self.max_hands,
                min_detection_confidence=0.6,
                min_tracking_confidence=0.5,
            )
            self._active = True
            self.last_error = ""
            return True
        except Exception as exc:  # pragma: no cover - Geraet abhaengig
            self.last_error = f"Tracker-Start fehlgeschlagen: {exc}"
            self.stop()
            return False

    def stop(self) -> None:
        """Stoppt Kamera und Tracker."""
        self._active = False
        if self._hands is not None:
            try:
                self._hands.close()
            except Exception:  # pragma: no cover
                pass
            self._hands = None
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:  # pragma: no cover
                pass
            self._cap = None

    def toggle(self) -> bool:
        """Schaltet die Kamera um. Gibt den neuen Zustand zurueck."""
        if self._active:
            self.stop()
            return False
        return self.start()

    # ------------------------------------------------------------ Frames
    def poll(self) -> TrackerResult:
        """Liest einen Frame und aktualisiert ``latest``.

        Verarbeitet hoechstens einen Frame je Aufruf, damit die
        Oberflaeche nie blockiert. Das Bild wird nicht gespeichert.
        """
        if not self._active or self._cap is None or self._hands is None:
            self.latest = TrackerResult(frame_no=self._frame_no, ok=False)
            return self.latest
        ok, frame = self._cap.read()
        if not ok or frame is None:
            self.last_error = "Kein Bild von der Kamera."
            self.latest = TrackerResult(frame_no=self._frame_no, ok=False)
            return self.latest
        frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        result = self._hands.process(frame)
        haende: list[HandPoint] = []
        for lm in (result.multi_hand_landmarks or [])[:self.max_hands]:
            if not lm:
                continue
            wrist = lm[0]
            haende.append(HandPoint(x=float(wrist.x), y=float(wrist.y),
                                    present=True))
        self._frame_no += 1
        self.latest = TrackerResult(hands=haende, frame_no=self._frame_no,
                                    ok=True)
        return self.latest

    def pointer(self) -> Optional[HandPoint]:
        """Erste erkannte Hand als Zeigerposition."""
        for hand in self.latest.hands:
            if hand.present:
                return hand
        return None

    def close(self) -> None:
        self.stop()


    def status_text(self) -> str:
        """Kurzer Status fuer die Oberflaeche."""
        if not self.backend_available:
            return "Kamera: MediaPipe nicht installiert (nur Maus)"
        if not self._active:
            return "Kamera: aus"
        return "Kamera: aktiv (nur lokal, nichts wird gespeichert)"
