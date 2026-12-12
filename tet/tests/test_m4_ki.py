"""Tests für Meilenstein M4: Quellen-Tags, Modellverwaltung, Langzeitgedächtnis,
Lernregeln, Feedback und Fehleranalyse – vollständig lokal, ohne Netzwerk."""

import hashlib
import json
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

import core.tet_core as tet_core
import core.lernregeln as lernregeln
import core.modelle as modelle
import gedaechtnis
import ki
import tools.vektor_gedaechtnis as vectors
from core.security import SecurityManager
from core.tet_core import handle_command


class TestM4QuellenTags:
    """M4a: Quellenangaben aus Retrieval-Antworten fließen durch tet_core."""

    def test_retrieval_answer_carries_source_tag_via_core(self, tmp_path, monkeypatch):
        wissen = tmp_path / "wissen.txt"
        wissen.write_text(
            "Frage: Was ist TET?\nAntwort: TET ist eine lokale KI.\n", encoding="utf-8"
        )
        monkeypatch.setattr(vectors, "WISSEN_DATEI", wissen)
        monkeypatch.setattr(vectors, "GELERNT_DATEI", tmp_path / "kein_gelernt.txt")
        monkeypatch.setattr(vectors, "GEDAECHTNIS_DATEI", tmp_path / "kein_gedaechtnis.json")
        monkeypatch.setattr(vectors, "GESAMMELT_DATEI", tmp_path / "kein_gesammelt.jsonl")
        monkeypatch.setattr(vectors, "_gedaechtnis_instanz", None)

        result = handle_command(
            "Was ist TET?",
            context={"settings": {"auto_tools": False, "auto_memory": False}},
        )

        assert "TET ist eine lokale KI" in result.text
        assert "[Quelle: wissen.txt]" in result.text

    def test_profile_answer_carries_memory_source(self, tmp_path, monkeypatch):
        monkeypatch.setattr(gedaechtnis, "GEDAECHTNIS_DATEI", tmp_path / "gedaechtnis.json")
        gedaechtnis.speichere_gedaechtnis({
            "profil": {"name": "Mira", "interessen": [], "eigenschaften": []},
            "fakten": [],
            "notizen": [],
        })

        antwort = ki.learned_answer("Wer bin ich?")

        assert "Mira" in antwort
        assert "[Quelle: gedaechtnis.json]" in antwort

    def test_keyword_fallback_carries_source_tag(self, tmp_path, monkeypatch):
        wissen = tmp_path / "wissen.txt"
        wissen.write_text(
            "Der Neralith-Sensor misst Kobaltdaten im Testarchiv.\n", encoding="utf-8"
        )
        monkeypatch.setattr(ki, "DATA_FILE", wissen)
        monkeypatch.setattr(ki, "LEARNED_FILE", tmp_path / "kein_gelernt.txt")
        monkeypatch.setattr("gedaechtnis.beantworte_profil_frage", lambda frage: None)
        monkeypatch.setattr("tools.vektor_gedaechtnis.finde_semantische_antwort", lambda frage: None)

        antwort = ki.learned_answer("Was misst der Neralith-Sensor an Kobaltdaten?")

        assert "Neralith-Sensor" in antwort
        assert "[Quelle: wissen.txt]" in antwort

    def test_hilfe_zaehlt_neue_m4_befehle_auf(self):
        result = handle_command("/hilfe", context={"settings": {"auto_tools": False}})

        assert "Verfügbare Befehle" in result.text
        assert "/modell" in result.text
        assert "/regel" in result.text
        assert "/bewertung" in result.text


class TestM4Modellverwaltung:
    """M4b: Inventar, automatische Auswahl, Überschreibung, Bestätigung, Messungen."""

    def _richtungen(self, tmp_path, monkeypatch):
        modelle_dir = tmp_path / "engine_modelle"
        (modelle_dir / "candidates").mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr(modelle, "MODELL_VERZEICHNIS", modelle_dir)
        monkeypatch.setattr(modelle, "KANDIDATEN_VERZEICHNIS", modelle_dir / "candidates")
        monkeypatch.setattr(modelle, "QWEN_MODEL_PATH", modelle_dir / modelle.QWEN_NAME)
        monkeypatch.setattr(modelle, "DATENDATEIEN", {
            "Sprachtransformer (Daten)": modelle_dir / "sprach_transformer.json",
        })
        config = tmp_path / "config"
        config.mkdir(exist_ok=True)
        monkeypatch.setattr(modelle, "SETTINGS_DATEI", config / "settings.json")
        return modelle_dir

    def test_inventar_unterscheidet_checkpoints_rollen_und_sicherungen(self, tmp_path, monkeypatch):
        modelle_dir = self._richtungen(tmp_path, monkeypatch)
        (modelle_dir / "tet_nano.pt.backup-20261001").write_bytes(b"backup")
        (modelle_dir / "candidates" / "tet_small_1.pt").write_bytes(b"kandidat")

        nach_name = {eintrag.name: eintrag for eintrag in modelle.inventar()}

        assert nach_name["tet_nano.pt"].art == "checkpoint"
        assert not nach_name["tet_nano.pt"].vorhanden
        assert nach_name["tet_nano.pt.backup-20261001"].art == "sicherung"
        assert nach_name["tet_nano.pt.backup-20261001"].vorhanden
        assert nach_name["tet_small_1.pt"].art == "kandidat"
        rolle = nach_name["standard"]
        assert rolle.art == "rolle"
        assert rolle.pfad is None
        assert not rolle.vorhanden

        (modelle_dir / "tet_nano.pt").write_bytes(b"gewichte")
        nach_name = {eintrag.name: eintrag for eintrag in modelle.inventar()}
        assert nach_name["tet_nano.pt"].art == "checkpoint"
        assert nach_name["tet_nano.pt"].vorhanden
        assert nach_name["standard"].art == "rolle"
        assert nach_name["standard"].vorhanden

    def test_automatische_auswahl_und_manuelle_ueberschreibung(self, tmp_path, monkeypatch):
        modelle_dir = self._richtungen(tmp_path, monkeypatch)
        (modelle_dir / "tet_small.pt").write_bytes(b"small")
        (modelle_dir / "tet_large.pt").write_bytes(b"large")
        (modelle.SETTINGS_DATEI).write_text('{"auto_tools": true}', encoding="utf-8")

        schnell = modelle.waehle_modell("schnell")
        assert schnell["status"] == "gewaehlt"
        assert schnell["quelle"] == "automatisch"
        assert schnell["groesse"] == "small"

        komplex = modelle.waehle_modell("komplex")
        assert komplex["groesse"] == "large"
        assert komplex["rolle"] == "stark"

        modelle.schreibe_override("schnell")
        ueberschrieben = modelle.waehle_modell("komplex")
        assert ueberschrieben["quelle"] == "überschreibung"
        assert ueberschrieben["groesse"] == "small"
        assert modelle.lese_override() == "schnell"

        gespeichert = json.loads(modelle.SETTINGS_DATEI.read_text(encoding="utf-8"))
        assert gespeichert["auto_tools"] is True

        modelle.schreibe_override(None)
        assert modelle.lese_override() is None
        assert modelle.waehle_modell("komplex")["groesse"] == "large"

        with pytest.raises(ValueError):
            modelle.schreibe_override("quatsch")
        assert modelle.waehle_modell("standard", override="quatsch")["status"] == "ungueltig"

    def test_qwen_erscheint_nur_mit_lokalen_gewichten_und_ist_auswaehlbar(self, tmp_path, monkeypatch):
        modelle_dir = self._richtungen(tmp_path, monkeypatch)
        qwen_dir = modelle_dir / modelle.QWEN_NAME
        qwen_dir.mkdir()
        (qwen_dir / "config.json").write_text("{}", encoding="utf-8")
        assert not {entry.name: entry for entry in modelle.inventar()}[modelle.QWEN_NAME].vorhanden

        (qwen_dir / "model.safetensors").write_bytes(b"weights")
        qwen_entry = {entry.name: entry for entry in modelle.inventar()}[modelle.QWEN_NAME]
        assert qwen_entry.art == "qwen"
        assert qwen_entry.vorhanden

        modelle.schreibe_override(modelle.QWEN_ID)
        selected = modelle.waehle_modell()
        assert selected["status"] == "gewaehlt"
        assert selected["modell_id"] == modelle.QWEN_ID
        assert Path(selected["pfad"]) == qwen_dir

        options = handle_command("/modell optionen", context={"settings": {"auto_tools": False}})
        assert any(
            option["wert"] == modelle.QWEN_ID
            for option in options.metadata["modell_optionen"]
        )

    def test_frozen_exe_findet_qwen_sidecar_im_projektordner(self, tmp_path, monkeypatch):
        project = tmp_path / "project"
        exe_dir = project / "dist" / "qwen-update" / "TET"
        exe_dir.mkdir(parents=True)
        qwen_dir = project / "engine_modelle" / modelle.QWEN_NAME
        qwen_dir.mkdir(parents=True)
        (qwen_dir / "config.json").write_text("{}", encoding="utf-8")
        (qwen_dir / "model.safetensors").write_bytes(b"weights")
        monkeypatch.setattr(modelle, "QWEN_MODEL_PATH", tmp_path / "appdata" / modelle.QWEN_NAME)
        monkeypatch.setattr(modelle.sys, "frozen", True, raising=False)
        monkeypatch.setattr(modelle.sys, "executable", str(exe_dir / "TET.exe"))

        assert modelle._qwen_model_pfad() == qwen_dir

    def test_ausgewaehltes_qwen_beantwortet_gui_frage_ohne_lokalen_wissenstreffer(
        self, tmp_path, monkeypatch
    ):
        modelle_dir = self._richtungen(tmp_path, monkeypatch)
        qwen_dir = modelle_dir / modelle.QWEN_NAME
        qwen_dir.mkdir()
        (qwen_dir / "config.json").write_text("{}", encoding="utf-8")
        (qwen_dir / "model.safetensors").write_bytes(b"weights")
        modelle.SETTINGS_DATEI.write_text(
            json.dumps({"modell_override": modelle.QWEN_ID}), encoding="utf-8"
        )
        generate = Mock(return_value="Antwort aus Qwen.")
        monkeypatch.setattr(tet_core, "conversational_response", lambda prompt, messages: None)
        monkeypatch.setattr(tet_core, "learned_answer", lambda prompt: None)
        monkeypatch.setattr(tet_core, "ki_qwen_tool_decision", lambda prompt: {
            "type": "answer", "text": "Antwort aus Qwen."
        })

        result = handle_command(
            "Was ist die Quorbatrix?",
            context={"settings": {"auto_tools": False, "auto_memory": False}},
        )

        assert result.text == "Antwort aus Qwen."

    def test_qwen_tool_allowlist_requires_confirmation_and_blocks_privileged_commands(
        self, tmp_path, monkeypatch
    ):
        modelle_dir = self._richtungen(tmp_path, monkeypatch)
        modelle.SETTINGS_DATEI.write_text(
            json.dumps({"modell_override": modelle.QWEN_ID}), encoding="utf-8"
        )
        monkeypatch.setattr(tet_core, "GLOBAL_SECURITY", SecurityManager())
        monkeypatch.setattr(tet_core, "conversational_response", lambda prompt, messages: None)
        monkeypatch.setattr(tet_core, "learned_answer", lambda prompt: None)
        monkeypatch.setattr(tet_core, "ki_qwen_tool_decision", lambda prompt: {
            "type": "tool", "command": "/pc apps"
        })
        confirmations = []

        result = handle_command(
            "Welche Apps sind installiert?",
            context={"settings": {"auto_tools": False, "auto_memory": False}},
            confirm_callback=lambda action, command: confirmations.append((action, command)) or True,
        )

        assert result.text.startswith("Gefundene Apps:")
        assert confirmations == [("Qwen-TET-Werkzeug", "/pc apps")]
        assert tet_core._validate_qwen_tool_command("/pc apps") == "/pc apps"
        assert tet_core._validate_qwen_tool_command("/pc open Notepad") == "/pc starte Notepad"
        assert tet_core._validate_qwen_tool_command("/pc oeffne Notepad") == "/pc starte Notepad"
        assert tet_core._validate_qwen_tool_command("python -c print(1)") is None
        assert tet_core._validate_qwen_tool_command("/pc sicherheit freigeben") is None
        assert tet_core._validate_qwen_tool_command("/pc workflow /pc apps") is None

    def test_qwen_tool_denial_prevents_pc_action(self, tmp_path, monkeypatch):
        self._richtungen(tmp_path, monkeypatch)
        modelle.SETTINGS_DATEI.write_text(
            json.dumps({"modell_override": modelle.QWEN_ID}), encoding="utf-8"
        )
        monkeypatch.setattr(tet_core, "GLOBAL_SECURITY", SecurityManager())
        monkeypatch.setattr(tet_core, "_try_auto_pilot", lambda *args: None)
        monkeypatch.setattr(tet_core, "conversational_response", lambda prompt, messages: None)
        monkeypatch.setattr(tet_core, "learned_answer", lambda prompt: None)
        monkeypatch.setattr(tet_core, "ki_qwen_tool_decision", lambda prompt: {
            "type": "tool", "command": "/pc starte notepad"
        })

        result = handle_command(
            "Welche App kann zum Schreiben von Texten verwendet werden?",
            context={"settings": {"auto_tools": False, "auto_memory": False}},
            confirm_callback=lambda action, command: False,
        )

        assert "nicht bestätigt" in result.text.lower()

    def test_modell_laden_verlangt_bestatigung_und_schont_originale(self, tmp_path, monkeypatch):
        import core.security as security

        projekt = tmp_path / "projekt"
        projekt.mkdir()
        monkeypatch.chdir(projekt)
        monkeypatch.setattr(security, "AUDIT_LOG_FILE", tmp_path / "audit.log")
        monkeypatch.setattr(tet_core, "GLOBAL_SECURITY", SecurityManager())
        (projekt / "neues_modell.pt").write_bytes(b"gewichte")

        abgelehnt = handle_command(
            "/modell laden neues_modell.pt",
            context={"settings": {"auto_tools": False}},
            confirm_callback=lambda action, command: False,
        )
        assert "nicht bestätigt" in abgelehnt.text.lower()
        assert not (projekt / "engine_modelle" / "neues_modell.pt").exists()

        ohne_dialog = handle_command(
            "/modell laden neues_modell.pt",
            context={"settings": {"auto_tools": False}},
        )
        assert "Bestätigung" in ohne_dialog.text
        assert not (projekt / "engine_modelle" / "neues_modell.pt").exists()

        erlaubt = handle_command(
            "/modell laden neues_modell.pt",
            context={"settings": {"auto_tools": False}},
            confirm_callback=lambda action, command: True,
        )
        assert "Modell installiert" in erlaubt.text
        assert (projekt / "engine_modelle" / "neues_modell.pt").read_bytes() == b"gewichte"

        (projekt / "neues_modell.pt").write_bytes(b"geaendert")
        erneut = handle_command(
            "/modell laden neues_modell.pt",
            context={"settings": {"auto_tools": False}},
            confirm_callback=lambda action, command: True,
        )
        assert "nicht überschrieben" in erneut.text
        assert (projekt / "engine_modelle" / "neues_modell.pt").read_bytes() == b"gewichte"

        fremd = tmp_path / "fremd.pt"
        fremd.write_bytes(b"x")
        ausserhalb = handle_command(
            f"/modell laden {fremd.as_posix()}",
            context={"settings": {"auto_tools": False}},
            confirm_callback=lambda action, command: True,
        )
        assert "innerhalb des Projektordners" in ausserhalb.text

    def test_modell_status_zeigt_auswahl_eval_und_geraet(self, tmp_path, monkeypatch):
        modelle_dir = self._richtungen(tmp_path, monkeypatch)
        (modelle_dir / "tet_nano.pt").write_bytes(b"nano")
        (modelle_dir / "tet_large.pt").write_bytes(b"large")
        laeufe = tmp_path / "eval" / "laeufe"
        laeufe.mkdir(parents=True)
        (laeufe / "20261016_131841_873000_v2.json").write_text(json.dumps({
            "zeitstempel": "2026-10-16 13:18:41",
            "metriken": {
                "trefferquote_prozent": 82.0,
                "validierungs_verlust": {"validierungs_verlust": 4.3368},
            },
        }), encoding="utf-8")
        monkeypatch.setattr(modelle, "EVAL_LAUF_VERZEICHNIS", laeufe)
        monkeypatch.setattr(modelle, "_gpu_ohne_torch", lambda: "Quadro T2000")
        monkeypatch.chdir(tmp_path)

        status = handle_command("/modell status", context={"settings": {"auto_tools": False}})

        assert "Modellauswahl: nano" in status.text
        assert "Manuelle Überschreibung: keine" in status.text
        assert "Letzter Eval-Lauf: 2026-10-16 13:18:41" in status.text
        assert "Trefferquote 82.0%" in status.text
        assert "GPU: Quadro T2000" in status.text
        assert status.metadata["modell"]["groesse"] == "nano"

        optionen = handle_command("/modell optionen", context={"settings": {"auto_tools": False}})
        werte = {option["wert"] for option in optionen.metadata["modell_optionen"]}
        assert "" in werte
        assert "nano" in werte
        assert "large" in werte
        assert "schnell" in werte

        auto = handle_command("/modell auto komplex", context={"settings": {"auto_tools": False}})
        assert "Automatische Auswahl für 'komplex': large" in auto.text

        setzt = handle_command("/modell setzen schnell", context={"settings": {"auto_tools": False}})
        assert "Manuelle Überschreibung: schnell. Aktive Wahl: nano." in setzt.text

        zurueck = handle_command("/modell zurücksetzen", context={"settings": {"auto_tools": False}})
        assert "Überschreibung entfernt" in zurueck.text

        liste = handle_command("/modell liste", context={"settings": {"auto_tools": False}})
        assert "[checkpoint]" in liste.text
        assert "[rolle]" in liste.text

    def test_letzte_eval_messung_und_geraete_status(self, tmp_path, monkeypatch):
        laeufe = tmp_path / "laeufe"
        laeufe.mkdir()
        (laeufe / "20261016_131802_242600_v2.json").write_text(json.dumps({
            "zeitstempel": "2026-10-16 13:18:02",
            "metriken": {"trefferquote_prozent": 75.5},
        }), encoding="utf-8")
        monkeypatch.setattr(modelle, "EVAL_LAUF_VERZEICHNIS", laeufe)
        messung = modelle.letzte_eval_messung()
        assert messung["trefferquote_prozent"] == 75.5

        monkeypatch.setattr(modelle, "EVAL_LAUF_VERZEICHNIS", tmp_path / "leer")
        assert modelle.letzte_eval_messung() is None

        status = modelle.geraete_status()
        assert {"torch", "geraet", "hinweis"} <= set(status)
        assert status["geraet"] in {"cpu", "cuda"}

    def test_get_device_bevorzugt_gpu_und_faellt_auf_cpu_zurueck(self):
        import torch
        from ki_engine_torch import get_device

        with patch.object(torch.cuda, "is_available", return_value=True):
            assert get_device().type == "cuda"
        with patch.object(torch.cuda, "is_available", return_value=False):
            assert get_device().type == "cpu"

    def test_gpu_fund_wird_nur_vorgeschlagen(self, monkeypatch):
        import torch

        monkeypatch.setattr(modelle, "_gpu_ohne_torch", lambda: "Quadro T2000 with Max-Q Design")
        with patch.object(torch.cuda, "is_available", return_value=False):
            status = modelle.geraete_status()
        assert status["geraet"] == "cpu"
        assert status["gpu_name"] == "Quadro T2000 with Max-Q Design"
        assert "Freigabe" in status["hinweis"]


class TestM4Langzeitgedaechtnis:
    """M4: automatisches Merken, Abschaltbarkeit und Geheimnisfilter."""

    def test_auto_memory_merkt_fakten_mit_denkschritt(self, tmp_path, monkeypatch):
        ziel = tmp_path / "gedaechtnis.json"
        monkeypatch.setattr(gedaechtnis, "GEDAECHTNIS_DATEI", ziel)
        thoughts = []

        handle_command(
            "Ich heiße Mira.",
            context={"settings": {"auto_tools": False}},
            on_thought=thoughts.append,
        )

        assert any("Name gemerkt: Mira" in gedanke for gedanke in thoughts)
        daten = json.loads(ziel.read_text(encoding="utf-8"))
        assert daten["profil"]["name"] == "Mira"
        assert any("Mira" in eintrag.get("fakt", "") for eintrag in daten["fakten"])

    def test_auto_memory_laesst_sich_abschalten(self, tmp_path, monkeypatch):
        ziel = tmp_path / "gedaechtnis.json"
        monkeypatch.setattr(gedaechtnis, "GEDAECHTNIS_DATEI", ziel)
        thoughts = []

        handle_command(
            "Ich heiße Tim.",
            context={"settings": {"auto_tools": False, "auto_memory": False}},
            on_thought=thoughts.append,
        )

        assert not any("Langzeitgedächtnis" in gedanke for gedanke in thoughts)
        if ziel.exists():
            daten = json.loads(ziel.read_text(encoding="utf-8"))
            assert daten["profil"].get("name") is None

    def test_geheimnisse_landen_nicht_im_langzeitgedaechtnis(self, tmp_path, monkeypatch):
        ziel = tmp_path / "gedaechtnis.json"
        monkeypatch.setattr(gedaechtnis, "GEDAECHTNIS_DATEI", ziel)

        gelernt = gedaechtnis.lerne_aus_nachricht(
            "Ich heiße Tim und mein Passwort: geheim123xyz"
        )

        assert gelernt == []
        assert gedaechtnis.enthaelt_geheimnis("Mein Passwort lautet geheim123")
        assert gedaechtnis.enthaelt_geheimnis("api_key=abc123def")
        assert not gedaechtnis.enthaelt_geheimnis("Ich mag Tokenisierung bei Sprachmodellen")
        if ziel.exists():
            inhalt = ziel.read_text(encoding="utf-8")
            assert "geheim123" not in inhalt
            assert "Tim" not in inhalt


class TestM4RegelnFeedbackUndGewichtsschutz:
    """M4: dynamische Lernregeln, Feedback, Fehleranalyse – ohne Gewichtsänderung."""

    def test_lernregeln_ueber_befehl_und_im_report(self, tmp_path, monkeypatch):
        monkeypatch.setattr(lernregeln, "REGEL_DATEI", tmp_path / "learned_rules.json")

        gespeichert = handle_command(
            "/regel hinzufügen Antworte prägnant",
            context={"settings": {"auto_tools": False}},
        )
        assert "Lernregel gespeichert" in gespeichert.text

        liste = handle_command("/regel", context={"settings": {"auto_tools": False}})
        assert "Antworte prägnant" in liste.text

        report = tet_core.build_automatic_analysis_report("Ein Testtext über lokale KI.")
        assert "Lernregeln: Antworte prägnant" in report

        regel_id = lernregeln.lade_regeln()[0]["id"]
        entfernt = handle_command(
            f"/regel entfernen {regel_id}",
            context={"settings": {"auto_tools": False}},
        )
        assert "entfernt" in entfernt.text.lower()
        assert lernregeln.lade_regeln() == []

    def test_bewertung_protokolliert_maskiert_und_zaehlt(self, tmp_path, monkeypatch):
        monkeypatch.setattr(lernregeln, "FEEDBACK_DATEI", tmp_path / "feedback.jsonl")
        monkeypatch.setattr(lernregeln, "FEHLER_DATEI", tmp_path / "fehler.jsonl")

        ergebnis = handle_command(
            "/bewertung schlecht",
            context={
                "settings": {"auto_tools": False},
                "messages": [{"rolle": "ki", "text": "Antwort mit passwort: supersecret1"}],
            },
        )
        assert "Bewertung gespeichert: schlecht" in ergebnis.text
        feedback_text = (tmp_path / "feedback.jsonl").read_text(encoding="utf-8")
        assert "supersecret1" not in feedback_text
        assert "[maskiert]" in feedback_text

        status = handle_command("/bewertung status", context={"settings": {"auto_tools": False}})
        assert "1 negativ" in status.text
        assert "keine Modellgewichte" in status.text

    def test_pc_fehler_wird_maskiert_lokal_protokolliert(self, tmp_path, monkeypatch):
        import core.security as security

        monkeypatch.setattr(lernregeln, "FEHLER_DATEI", tmp_path / "fehler.jsonl")
        monkeypatch.setattr(security, "AUDIT_LOG_FILE", tmp_path / "audit.log")
        monkeypatch.setattr(tet_core, "GLOBAL_SECURITY", SecurityManager())

        def absichtlicher_fehler(*args, **kwargs):
            raise RuntimeError("Testfehler mit api_key=abc123")

        monkeypatch.setattr(tet_core, "execute_pc_command", absichtlicher_fehler)
        ergebnis = handle_command("/pc status", context={"settings": {"auto_tools": False}})

        assert "PC-Fehler" in ergebnis.text
        fehler_text = (tmp_path / "fehler.jsonl").read_text(encoding="utf-8")
        assert "pc-steuerung" in fehler_text
        assert "abc123" not in fehler_text
        assert "[maskiert]" in fehler_text

    def test_keine_gewichtsveraenderung_durch_m4_funktionen(self, tmp_path, monkeypatch):
        geschuetzte_dateien = [
            Path("bpe_vocab.json"),
            Path("engine_modelle/sprach_transformer.json"),
            *sorted(Path("engine_modelle").glob("*.pt*")),
        ]
        geschuetzte_dateien = [p for p in geschuetzte_dateien if p.is_file()]
        assert geschuetzte_dateien, "Mindestens eine geschützte Modelldatei erwartet"

        def hashes():
            return {
                pfad: hashlib.sha256(pfad.read_bytes()).hexdigest()
                for pfad in geschuetzte_dateien
            }

        vorher = hashes()
        monkeypatch.setattr(lernregeln, "REGEL_DATEI", tmp_path / "learned_rules.json")
        monkeypatch.setattr(lernregeln, "FEEDBACK_DATEI", tmp_path / "feedback.jsonl")
        monkeypatch.setattr(lernregeln, "FEHLER_DATEI", tmp_path / "fehler.jsonl")

        handle_command("/regel hinzufügen Immer Quellen nennen", context={"settings": {"auto_tools": False}})
        handle_command(
            "/bewertung gut",
            context={"settings": {"auto_tools": False}, "messages": [{"rolle": "ki", "text": "Antwort"}]},
        )
        lernregeln.protokolliere_fehler("test", "beliebiger Fehler")
        handle_command("/modell status", context={"settings": {"auto_tools": False}})
        handle_command("/modell auto komplex", context={"settings": {"auto_tools": False}})

        assert hashes() == vorher





