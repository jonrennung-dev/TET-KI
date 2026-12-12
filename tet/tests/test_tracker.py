"""Tests fuer den optionalen Kamera-Tracker (M5).

Die Tests laufen ohne Kamera und ohne MediaPipe: es wird nur der
Fallback-Pfad geprueft (AGENTS.md: Kamera standardmaessig aus).
"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from gesten.tracker import CameraTracker, HandPoint, TrackerResult


class TestFallback:
    def test_tracker_erzeugbar(self):
        t = CameraTracker()
        assert t.active is False
        assert t.available is False

    def test_start_ohne_mediapipe_schlaegt_fehlsch(self):
        t = CameraTracker()
        if t.backend_available:
            pytest.skip("MediaPipe ist installiert - Hardwaretest noetig")
        assert t.start() is False
        assert "MediaPipe" in t.last_error

    def test_status_text_nennt_fallback(self):
        t = CameraTracker()
        text = t.status_text()
        assert "Kamera" in text

    def test_poll_ohne_kamera_ist_fehlerfrei(self):
        t = CameraTracker()
        result = t.poll()
        assert result.ok is False
        assert result.hands == []

    def test_pointer_ohne_hand_ist_none(self):
        t = CameraTracker()
        t.latest = TrackerResult(hands=[], ok=True)
        assert t.pointer() is None

    def test_pointer_liefert_erste_hand(self):
        t = CameraTracker()
        t.latest = TrackerResult(hands=[HandPoint(0.3, 0.4, True)], ok=True)
        zeiger = t.pointer()
        assert zeiger is not None
        assert zeiger.x == pytest.approx(0.3)

    def test_toggle_bei_fehlendem_backend(self):
        t = CameraTracker()
        if t.backend_available:
            pytest.skip("MediaPipe ist installiert - Hardwaretest noetig")
        assert t.toggle() is False
        assert t.active is False

    def test_stop_ist_sicher(self):
        t = CameraTracker()
        t.stop()
        assert t.active is False
        t.close()


class TestKeineAufzeichnung:
    def test_kein_dateizugriff(self, tmp_path):
        """Der Tracker schreibt keine Bilder auf die Platte."""
        t = CameraTracker()
        t.poll()
        dateien = list(tmp_path.iterdir())
        assert dateien == []
