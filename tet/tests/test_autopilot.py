"""Unit-Tests fÃ¼r den Auto-Dispatcher in tet_core.handle_command (core.tet_core)."""

from pathlib import Path

import pytest
from core.tet_core import handle_command, CommandResult
import core.tet_core as tet_core
import ki


class TestAutoPilot:
    def test_smalltalk_wird_automatisch_beantwortet(self):
        res = handle_command(
            "Hallo",
            context={"settings": {"auto_tools": False}},
            confirm_callback=lambda action, command: True,
        )
        assert res.sender == "KI"
        assert "Hallo!" in res.text or "helfen" in res.text

    def test_wie_heiÃŸt_du_ist_smalltalk_keine_frage(self):
        res = handle_command(
            "Wie heiÃŸt du?",
            context={"settings": {"auto_tools": False}},
            confirm_callback=lambda action, command: True,
        )
        assert "TET" in res.text

    def test_text_generiere_wird_automatisch_ausgefuehrt(self, monkeypatch):
        monkeypatch.setattr(tet_core, "sprach_generate", lambda text, length=120: f"Generierter Text zu: {text}")
        res = handle_command(
            "schreibe einen Text Ã¼ber KI",
            context={"settings": {"auto_tools": False}},
            confirm_callback=lambda action, command: True,
        )
        assert res.sender == "System"
        assert res.tag == "system"
        assert "lÃ¤uft im Hintergrund" in res.text
        assert "Task:" in res.text
        assert res.metadata.get("task_id") is not None

    def test_bild_erstelle_wird_automatisch_ausgefuehrt(self, monkeypatch):
        monkeypatch.setattr(tet_core, "create_image", lambda prompt: "erstellt: <Projektverzeichnis>/bilder/test.svg")
        res = handle_command(
            "zeichne einen Hund",
            context={"settings": {"auto_tools": False}},
            confirm_callback=lambda action, command: True,
        )
        assert res.sender == "System"
        assert "lÃ¤uft im Hintergrund" in res.text
        assert "Task:" in res.text
        assert res.metadata.get("task_id") is not None

    def test_frage_ohne_lokale_antwort_gibt_hinweis(self, monkeypatch):
        monkeypatch.setattr(tet_core, "learned_answer", lambda frage: None)
        res = handle_command(
            "Was ist Quantenphysik?",
            context={"settings": {"auto_tools": False, "auto_memory": False}},
            confirm_callback=lambda action, command: True,
        )
        assert "Frage erkannt" in res.text or "generieren" in res.text

    def test_pc_aktion_benoetigt_bestÃ¤tigung_ohne_callback(self):
        # Ohne confirm_callback darf keine PC-Aktion automatisch ausgefÃ¼hrt werden
        res = handle_command(
            "Ã¶ffne Notepad",
            context={"settings": {"auto_tools": False}},
            confirm_callback=None,
        )
        assert "BestÃ¤tigungsmÃ¶glichkeit" in res.text or "Befehl direkt ein" in res.text

    def test_leere_eingabe_gibt_warnung(self):
        res = handle_command("   ")
        assert "Bitte gib einen Text oder Befehl ein" in res.text

    def test_slash_befehl_geht_durch_auto_pilot_durch(self):
        # /-Befehle sollen nicht vom Auto-Pilot abgefangen werden
        res = handle_command(
            "/hilfe",
            context={"settings": {"auto_tools": False}},
            confirm_callback=lambda action, command: True,
        )
        # /hilfe sollte weiterverarbeitet werden, nicht als Auto-Pilot-Intent
        assert res.text != ""

    def test_autopilot_thoughts_werden_erfasst(self):
        thoughts = []
        res = handle_command(
            "hallo",
            context={"settings": {"auto_tools": False}},
            on_thought=thoughts.append,
            confirm_callback=lambda action, command: True,
        )
        assert len(thoughts) > 0
        # Auto-Pilot-Gedanken landen in res.thoughts (denken via think() reicht fÃ¼r UI)
        assert any("Auto-Pilot" in t for t in res.thoughts)

    def test_niedrige_konfidenz_fÃ¼hrt_keine_auto_aktion_aus(self):
        # Unklarer Text mit niedriger Konfidenz sollte nicht automatisch ausgefÃ¼hrt werden
        res = handle_command(
            "asdfghjkl qwertyuiop",
            context={"settings": {"auto_tools": False}},
            confirm_callback=lambda action, command: True,
        )
        # Sollte nicht als Auto-Pilot-Intent mit hoher Konfidenz behandelt werden
        assert res.text != ""

    def test_niedrige_konfidenz_liest_keinen_grossen_wissen_korpus(self, monkeypatch, tmp_path):
        big_file = tmp_path / "wissen.txt"
        big_file.write_text("\n".join(["python" for _ in range(5000)]), encoding="utf-8")
        monkeypatch.setattr(ki, "DATA_FILE", big_file)
        monkeypatch.setattr(ki, "LEARNED_FILE", tmp_path / "gelernt.txt")

        original_read_text = Path.read_text

        def guarded_read_text(self, *args, **kwargs):
            if self == big_file:
                raise AssertionError("UnnÃ¶tiges Lesen von wissen.txt bei niedriger Konfidenz.")
            return original_read_text(self, *args, **kwargs)

        monkeypatch.setattr(Path, "read_text", guarded_read_text)

        res = handle_command(
            "asdfghjkl qwertyuiop",
            context={"settings": {"auto_tools": False}},
            confirm_callback=lambda action, command: True,
        )

        assert res.text != ""
        assert "keine passende Antwort" in res.text or "Bitte genauer formulieren" in res.text or "Dazu habe ich momentan kein geprÃ¼ftes Wissen" in res.text

