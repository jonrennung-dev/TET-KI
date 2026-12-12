"""Unit-Tests für den Auto-Pilot Intent-Erkenner (core.intent)."""

import pytest
from core.intent import recognize_intent


class TestRecognizeIntent:
    @pytest.mark.parametrize(
        "text,expected",
        [
            ("hallo", "smalltalk"),
            ("hi", "smalltalk"),
            ("danke", "smalltalk"),
            ("tschüss", "smalltalk"),
            ("Wie heißt du?", "smalltalk"),
            ("Wie heisst du?", "smalltalk"),
            ("Wer bist du?", "smalltalk"),
        ],
    )
    def test_smalltalk_erkannt(self, text, expected):
        intent = recognize_intent(text)
        assert intent.name == expected
        assert intent.confidence >= 0.60

    @pytest.mark.parametrize(
        "text",
        [
            "Was ist Python?",
            "Wer hat TET entwickelt?",
            "Wie funktioniert ein Neuronales Netz?",
        ],
    )
    def test_frage_wissen_erkannt(self, text):
        intent = recognize_intent(text)
        assert intent.name == "frage_wissen"
        assert intent.confidence >= 0.60

    @pytest.mark.parametrize(
        "text",
        [
            "öffne Notepad",
            "starte Rechner",
            "öffne den Editor",
        ],
    )
    def test_pc_starte_app_erkannt(self, text):
        intent = recognize_intent(text)
        assert intent.name == "pc_starte_app"
        assert "app" in intent.entities

    def test_bekannte_webseite_als_web_oeffne(self):
        intent = recognize_intent("öffne YouTube")
        assert intent.name == "web_oeffne"
        assert intent.entities.get("site") == "youtube"

        intent = recognize_intent("öffne github.com")
        assert intent.name == "web_oeffne"

    def test_unbekannte_app_als_pc_starte_app(self):
        intent = recognize_intent("öffne MeinEigenesProgramm")
        assert intent.name == "pc_starte_app"
        assert intent.entities.get("app") == "meineigenesprogramm"

    @pytest.mark.parametrize(
        "text",
        [
            "suche nach Wetter",
            "google TET KI",
            "such nach Python Tutorial",
        ],
    )
    def test_pc_suche_erkannt(self, text):
        intent = recognize_intent(text)
        assert intent.name == "pc_suche"
        assert "query" in intent.entities

    @pytest.mark.parametrize(
        "text",
        [
            "zeichne einen Hund",
            "erstelle ein Bild von einer Katze",
            "bild erstellen von einem Haus",
        ],
    )
    def test_bild_erstelle_erkannt(self, text):
        intent = recognize_intent(text)
        assert intent.name == "bild_erstelle"
        assert "prompt" in intent.entities

    def test_text_generiere_erkannt(self):
        intent = recognize_intent("schreibe einen Text über KI")
        assert intent.name == "text_generiere"
        assert "thema" in intent.entities

    def test_modell_trainiere_erkannt(self):
        intent = recognize_intent("trainiere RNN")
        assert intent.name == "modell_trainiere"
        assert "modell" in intent.entities

        intent = recognize_intent("training starten")
        assert intent.name == "modell_trainiere"

    def test_code_generiere_erkannt(self):
        intent = recognize_intent("schreibe Code für eine Fibonacci-Funktion")
        assert intent.name == "code_generiere"
        assert "prompt" in intent.entities

    def test_leer_bei_leerer_eingabe(self):
        intent = recognize_intent("")
        assert intent.name == "leer"
        assert intent.confidence == 1.0

    def test_aussage_bei_unbekanntem_text(self):
        intent = recognize_intent("blabla xyz abcdef qwertz")
        assert intent.name == "aussage"
        assert intent.confidence < 0.60

    def test_entspricht_keinem_befehl_mit_slash(self):
        # Eingaben mit / werden vom Auto-Pilot ignoriert (ruft None zurück)
        # recognize_intent selbst erkennt sie aber trotzdem
        intent = recognize_intent("/hilfe")
        assert intent.name == "befehl" or intent.name == "aussage"


class TestIntentConfidence:
    def test_smalltalk_hohe_konfidenz(self):
        intent = recognize_intent("hallo")
        assert intent.confidence >= 0.90

    def test_unbekannt_niedrige_konfidenz(self):
        intent = recognize_intent("asdfghjkl qwertyuiop")
        assert intent.confidence < 0.60

    def test_entities_sind_dict(self):
        intent = recognize_intent("öffne Notepad")
        assert isinstance(intent.entities, dict)
