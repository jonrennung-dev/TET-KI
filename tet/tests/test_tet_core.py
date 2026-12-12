"""Automatisierte Tests für Meilenstein 1 (M1): tet_core, TaskManager und Security."""

import json
import shlex
import time
import pytest
from pathlib import Path

from core.tet_core import handle_command, CommandResult
import core.tet_core as tet_core
from core.task_manager import TaskManager, TaskStatus
from core.security import SecurityManager
from core.theme import ThemeTokens, mix_hex_color


class TestTetCore:
    def test_empty_prompt_returns_warning(self):
        res = handle_command("   ")
        assert "Bitte gib einen Text oder Befehl ein" in res.text
        assert res.sender == "System"

    def test_smalltalk_response_direct(self):
        thoughts = []
        res = handle_command("Hallo", on_thought=thoughts.append)
        assert "Hallo!" in res.text or "helfen" in res.text
        assert res.sender == "KI"
        assert len(thoughts) > 0

    def test_text_analysis_command(self):
        res = handle_command("/analyse Das ist ein Test.")
        assert "Analyse:" in res.text
        assert "Zeichen" in res.text
        assert res.sender == "KI"

    @pytest.mark.parametrize(("prompt", "expected"), [
        ("/hilfe", "/analyse"),
        ("/zusammenfassung Satz eins. Satz zwei.", "Zusammenfassung:"),
        ("/sprache This is a local test sentence.", "Englisch"),
        ("/zusammenhang TET bleibt lokal. TET antwortet lokal.", "Zusammenhänge:"),
        ("/generiere lokaler Anfang", "RNN-Testfortsetzung"),
    ])
    def test_legacy_text_commands_route_through_core(self, prompt, expected, monkeypatch):
        monkeypatch.setattr("ki.generate_text", lambda text: "RNN-Testfortsetzung")
        result = handle_command(prompt, context={"settings": {"auto_tools": False}})
        assert expected in result.text

    def test_transformer_command_routes_to_local_generator(self, monkeypatch):
        monkeypatch.setattr(tet_core, "sprach_generate", lambda text: f"TET-Fortsetzung: {text}")
        result = handle_command("/transformer eigener prompt", context={"settings": {"auto_tools": False}})
        assert result.text == "TET-Fortsetzung: eigener prompt"

    def test_conversation_commands_use_core_adapters(self, monkeypatch):
        monkeypatch.setattr(tet_core, "save_conversation", lambda name, messages: f"gespeichert {name}")
        monkeypatch.setattr(tet_core, "load_conversation", lambda name: [{"rolle": "du", "text": name}])
        monkeypatch.setattr(tet_core, "list_conversations", lambda: "Unterhaltungen: Test")
        saved = handle_command("/speichern test", context={"messages": []})
        loaded = handle_command("/laden test")
        listed = handle_command("/unterhaltungen")
        assert saved.text == "gespeichert test"
        assert loaded.metadata["loaded_messages"] == [{"rolle": "du", "text": "test"}]
        assert listed.text == "Unterhaltungen: Test"

    def test_conversation_list_returns_structured_names(self, monkeypatch, tmp_path):
        (tmp_path / "test_chat.json").write_text("[]", encoding="utf-8")
        monkeypatch.setattr(tet_core, "CONVERSATIONS_DIR", tmp_path)
        monkeypatch.setattr(tet_core, "list_conversations", lambda: "Gespeichert: test_chat")

        result = handle_command("/unterhaltungen", context={"settings": {"auto_tools": False}})

        assert result.text == "Gespeichert: test_chat"
        assert result.metadata["conversation_names"] == ["test_chat"]

    def test_conversation_search_returns_local_message_matches(self, monkeypatch, tmp_path):
        (tmp_path / "test_chat.json").write_text("[]", encoding="utf-8")
        monkeypatch.setattr(tet_core, "CONVERSATIONS_DIR", tmp_path)
        monkeypatch.setattr(
            tet_core,
            "load_conversation",
            lambda name: [{"rolle": "du", "text": "TET arbeitet vollständig lokal."}],
        )

        result = handle_command("/chat suche vollständig lokal", context={"settings": {"auto_tools": False}})

        assert result.metadata["search_results"] == [
            {"name": "test_chat", "preview": "TET arbeitet vollständig lokal."}
        ]

    def test_delete_conversation_requires_confirmation_and_supports_undo(self, monkeypatch, tmp_path):
        import core.security as security

        chats_dir = tmp_path / "chats"
        chats_dir.mkdir()
        chat_path = chats_dir / "test_chat.json"
        chat_path.write_text("[]", encoding="utf-8")
        monkeypatch.setattr(tet_core, "CONVERSATIONS_DIR", chats_dir)
        monkeypatch.setattr(tet_core, "conversation_path", lambda name: chats_dir / f"{name}.json")
        monkeypatch.setattr(tet_core, "GLOBAL_SECURITY", SecurityManager())
        monkeypatch.setattr(tet_core, "CHAT_UNDO_SECURITY", SecurityManager())
        monkeypatch.setattr(security, "AUDIT_LOG_FILE", tmp_path / "audit.log")

        denied = handle_command("/chat löschen test_chat", confirm_callback=lambda action, command: False)
        assert "nicht bestätigt" in denied.text.lower()
        assert chat_path.is_file()

        deleted = handle_command("/chat löschen test_chat", confirm_callback=lambda action, command: True)
        assert "gelöscht" in deleted.text.lower()
        assert not chat_path.exists()

        undone = handle_command("/chat undo")
        assert "rückgängig" in undone.text.lower()
        assert chat_path.is_file()

    def test_rename_conversation_requires_confirmation_and_supports_undo(self, monkeypatch, tmp_path):
        import core.security as security

        chats_dir = tmp_path / "chats"
        chats_dir.mkdir()
        old_path = chats_dir / "alt.json"
        new_path = chats_dir / "neu.json"
        old_path.write_text("[]", encoding="utf-8")
        monkeypatch.setattr(tet_core, "CONVERSATIONS_DIR", chats_dir)
        monkeypatch.setattr(tet_core, "conversation_path", lambda name: chats_dir / f"{name}.json")
        monkeypatch.setattr(tet_core, "GLOBAL_SECURITY", SecurityManager())
        monkeypatch.setattr(tet_core, "CHAT_UNDO_SECURITY", SecurityManager())
        monkeypatch.setattr(security, "AUDIT_LOG_FILE", tmp_path / "audit.log")

        renamed = handle_command("/chat umbenennen alt neu", confirm_callback=lambda action, command: True)
        assert "alt -> neu" in renamed.text
        assert new_path.is_file()

        undone = handle_command("/chat undo")
        assert "rückgängig" in undone.text.lower()
        assert old_path.is_file()

    def test_conversation_export_and_import_validate_and_preserve_data(self, monkeypatch, tmp_path):
        chats_dir = tmp_path / "chats"
        chats_dir.mkdir()
        messages = [{"rolle": "du", "text": "Lokaler Test"}, {"rolle": "ki", "text": "TET-Antwort"}]
        monkeypatch.setattr(tet_core, "CONVERSATIONS_DIR", chats_dir)
        monkeypatch.setattr(tet_core, "conversation_path", lambda name: chats_dir / f"{name}.json")
        monkeypatch.setattr(tet_core, "load_conversation", lambda name: messages if name == "test_chat" else None)
        exported_path = tmp_path / "exportierter chat.json"

        exported = handle_command(
            f"/chat export test_chat {shlex.quote(str(exported_path))}",
            context={"settings": {"auto_tools": False}},
        )
        assert "exportiert" in exported.text.lower()
        assert json.loads(exported_path.read_text(encoding="utf-8")) == messages

        overwritten = handle_command(
            f"/chat export test_chat {shlex.quote(str(exported_path))}",
            context={"settings": {"auto_tools": False}},
        )
        assert "existiert bereits" in overwritten.text

        imported = handle_command(
            f"/chat import {shlex.quote(str(exported_path))} imported_chat",
            context={"settings": {"auto_tools": False}},
        )
        assert imported.metadata["loaded_messages"] == messages
        assert json.loads((chats_dir / "imported_chat.json").read_text(encoding="utf-8")) == messages

    def test_chat_pins_and_project_assignment_are_persistent_and_undoable(self, monkeypatch, tmp_path):
        chats_dir = tmp_path / "chats"
        chats_dir.mkdir()
        (chats_dir / "chat_a.json").write_text("[]", encoding="utf-8")
        (chats_dir / "chat_z.json").write_text("[]", encoding="utf-8")
        monkeypatch.setattr(tet_core, "CONVERSATIONS_DIR", chats_dir)
        monkeypatch.setattr(tet_core, "conversation_path", lambda name: chats_dir / f"{name}.json")
        monkeypatch.setattr(tet_core, "load_conversation", lambda name: [])
        monkeypatch.setattr(tet_core, "CHAT_UNDO_SECURITY", SecurityManager())

        project = handle_command('/chat projekt chat_a "Projekt Alpha"')
        pinned = handle_command("/chat pin chat_z")
        listed = handle_command("/unterhaltungen")
        loaded = handle_command("/laden chat_a")

        assert "Projekt Alpha" in project.text
        assert "angeheftet" in pinned.text
        assert listed.metadata["conversation_names"] == ["chat_z", "chat_a"]
        assert listed.metadata["conversation_metadata"]["chat_a"]["projekt"] == "Projekt Alpha"
        assert loaded.metadata["chat_metadata"]["projekt"] == "Projekt Alpha"

        handle_command("/chat undo")
        assert handle_command("/unterhaltungen").metadata["conversation_names"] == ["chat_a", "chat_z"]

    def test_ui_settings_use_central_file_and_preserve_other_values(self, monkeypatch, tmp_path):
        settings_file = tmp_path / "config" / "settings.json"
        settings_file.parent.mkdir()
        settings_file.write_text(
            json.dumps({"sammler_kontakt": "private@example.invalid", "auto_tools": True}),
            encoding="utf-8",
        )
        monkeypatch.setattr(tet_core, "APP_SETTINGS_FILE", settings_file)

        tet_core.save_ui_settings({"auto_tools": False, "font_size": 14, "theme_mode": "hell"})
        loaded = tet_core.load_settings()
        saved = json.loads(settings_file.read_text(encoding="utf-8"))

        assert loaded["auto_tools"] is False
        assert loaded["font_size"] == 14
        assert saved["sammler_kontakt"] == "private@example.invalid"
        with pytest.raises(ValueError, match="Unbekannte Einstellungsschlüssel"):
            tet_core.save_ui_settings({"unbekannt": 1})

    def test_memory_view_masks_secrets_and_edits_require_confirmation_and_undo(self, monkeypatch, tmp_path):
        import core.security as security
        import gedaechtnis

        memory_file = tmp_path / "gedaechtnis.json"
        monkeypatch.setattr(gedaechtnis, "GEDAECHTNIS_DATEI", memory_file)
        monkeypatch.setattr(tet_core, "GLOBAL_SECURITY", SecurityManager())
        monkeypatch.setattr(tet_core, "MEMORY_UNDO_SECURITY", SecurityManager())
        monkeypatch.setattr(security, "AUDIT_LOG_FILE", tmp_path / "audit.log")
        gedaechtnis.speichere_gedaechtnis({
            "profil": {"name": "Test", "interessen": [], "eigenschaften": []},
            "fakten": [{"kategorie": "allg", "fakt": "api_key=secret-value", "zeit": "heute"}],
            "notizen": [],
        })

        view = handle_command("/gedaechtnis liste", context={"settings": {"auto_tools": False}})
        assert view.metadata["facts"][0]["text"] == "api_key=[maskiert]"
        assert "secret-value" not in view.text

        denied = handle_command(
            "/gedaechtnis fakt bearbeiten 0 korrigierter Wert",
            confirm_callback=lambda action, command: False,
        )
        assert "nicht bestätigt" in denied.text.lower()
        assert gedaechtnis.lade_gedaechtnis()["fakten"][0]["fakt"] == "api_key=secret-value"

        changed = handle_command(
            "/gedaechtnis fakt bearbeiten 0 korrigierter Wert",
            confirm_callback=lambda action, command: True,
        )
        assert "aktualisiert" in changed.text
        assert gedaechtnis.lade_gedaechtnis()["fakten"][0]["fakt"] == "korrigierter Wert"
        handle_command("/gedaechtnis undo")
        assert gedaechtnis.lade_gedaechtnis()["fakten"][0]["fakt"] == "api_key=secret-value"

        reset = handle_command(
            "/gedaechtnis zurücksetzen",
            confirm_callback=lambda action, command: True,
        )
        assert "zurückgesetzt" in reset.text.lower()
        assert gedaechtnis.lade_gedaechtnis()["fakten"] == []
        handle_command("/gedaechtnis undo")
        assert gedaechtnis.lade_gedaechtnis()["fakten"][0]["fakt"] == "api_key=secret-value"

    def test_training_command_registers_candidate_job_and_requires_stop_confirmation(self, monkeypatch, tmp_path):
        import core.security as security
        import train_torch

        class FakeTaskManager:
            def __init__(self):
                self.tasks = []
                self.stopped = []

            def register_task(self, task_id, name, target_fn):
                self.tasks.append({"id": task_id, "name": name, "target_fn": target_fn})

            def start_task(self, task_id):
                return True

            def list_tasks(self):
                return [
                    type("FakeTask", (), {
                        "id": task["id"],
                        "name": task["name"],
                        "status": TaskStatus.RUNNING,
                        "progress": {"epoch": 1},
                        "error": None,
                    })()
                    for task in self.tasks
                ]

            def stop_task(self, task_id, timeout=5.0):
                self.stopped.append(task_id)
                return True

        manager = FakeTaskManager()
        candidate = tmp_path / "candidates" / "tet_nano_test.pt"
        monkeypatch.setattr(tet_core, "GLOBAL_TASK_MANAGER", manager)
        monkeypatch.setattr(train_torch, "resolve_training_paths", lambda size, output: (None, candidate))
        monkeypatch.setattr(tet_core, "GLOBAL_SECURITY", SecurityManager())
        monkeypatch.setattr(security, "AUDIT_LOG_FILE", tmp_path / "audit.log")

        started = handle_command("/training starten nano 2", context={"settings": {"auto_tools": False}})
        assert "gestartet" in started.text
        assert started.metadata["candidate_path"] == str(candidate)
        assert len(manager.tasks) == 1
        assert manager.tasks[0]["id"] == started.metadata["task_id"]

        status = handle_command("/training status")
        assert status.metadata["tasks"][0]["progress"] == {"epoch": 1}

        denied = handle_command(f"/training stoppen {started.metadata['task_id']}")
        assert "Bestätigung" in denied.text
        assert manager.stopped == []
        stopped = handle_command(
            f"/training stoppen {started.metadata['task_id']}",
            confirm_callback=lambda action, command: True,
        )
        assert "gestoppt" in stopped.text
        assert manager.stopped == [started.metadata["task_id"]]
    def test_sammler_command_status_and_start_requires_task_manager(self, monkeypatch, tmp_path):
        import sammler.pipeline as pipeline

        class FakeTaskManager:
            def __init__(self):
                self.tasks = []
                self.stopped = []

            def register_task(self, task_id, name, target_fn):
                self.tasks.append({"id": task_id, "name": name, "target_fn": target_fn})

            def start_task(self, task_id):
                return True

            def stop_task(self, task_id, timeout=5.0):
                self.stopped.append(task_id)
                return True

            def list_tasks(self):
                return [
                    type(
                        "FakeTask",
                        (),
                        {
                            "id": task["id"],
                            "name": task["name"],
                            "status": TaskStatus.RUNNING,
                            "progress": {"nachricht": "läuft"},
                            "error": None,
                        },
                    )()
                    for task in self.tasks
                ]

        manager = FakeTaskManager()
        monkeypatch.setattr(tet_core, "GLOBAL_TASK_MANAGER", manager)
        monkeypatch.setattr(pipeline, "run_collection_cycle", lambda **kwargs: {
            "status": "erfolgreich",
            "gesammelte_absätze": 42,
            "quellen_statistik": [],
        })
        monkeypatch.setattr(tet_core, "load_configured_sources", lambda: [{"id": "wiki_ki", "name": "Wikipedia"}])

        status = handle_command("/sammler status", context={"settings": {"auto_tools": False}})
        assert "0 Sammelläufe aktiv" in status.text

        started = handle_command("/sammler starten wiki_ki", context={"settings": {"auto_tools": False}})
        assert "gestartet" in started.text
        assert started.metadata["task_id"].startswith("sammler_")
        assert len(manager.tasks) == 1
        assert manager.tasks[0]["id"] == started.metadata["task_id"]

        finished = handle_command("/sammler status", context={"settings": {"auto_tools": False}})
        assert "1 Sammelläufe aktiv" in finished.text

        stopped = handle_command(
            f"/sammler stoppen {manager.tasks[0]['id']}", context={"settings": {"auto_tools": False}}
        )
        assert "gestoppt" in stopped.text


    def test_dashboard_status_returns_local_metrics_and_tasks(self, monkeypatch):
        monkeypatch.setattr(tet_core, "_collect_system_status", lambda: {
            "cpu_percent": 12.5,
            "cpu_count": 8,
            "memory": {"percent": 40, "total_gib": 32.0, "available_gib": 19.2},
            "gpu": "nicht verfügbar",
            "models": {"Torch nano": {"vorhanden": True, "bytes": 1024}},
        })
        task = {"id": "chat_1", "name": "Chat", "status": "running", "progress": {}}

        result = handle_command("/status", context={"tasks": [task], "settings": {"auto_tools": False}})

        assert result.metadata["cpu_percent"] == 12.5
        assert result.metadata["memory"]["percent"] == 40
        assert result.metadata["models"]["Torch nano"]["vorhanden"] is True
        assert task in result.metadata["tasks"]

    def test_data_view_is_allowlisted_and_masks_secret_values(self, monkeypatch, tmp_path):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "wissen.txt").write_text("api_key=private-value\nFakt: lokal", encoding="utf-8")
        (tmp_path / "code_daten").mkdir()
        (tmp_path / "code_daten" / "beispiel.py").write_text("print('lokal')", encoding="utf-8")
        (tmp_path / "einstellungen.json").write_text('{"sammler_kontakt":"private"}', encoding="utf-8")

        listing = handle_command("/dateien liste", context={"settings": {"auto_tools": False}})
        viewed = handle_command("/dateien lesen wissen.txt", context={"settings": {"auto_tools": False}})
        denied = handle_command("/dateien lesen einstellungen.json", context={"settings": {"auto_tools": False}})

        listed_paths = {entry["path"] for entry in listing.metadata["files"]}
        assert listed_paths == {"wissen.txt", "code_daten/beispiel.py"}
        assert "private-value" not in viewed.text
        assert "[maskiert]" in viewed.text
        assert "nicht für die Ansicht freigegeben" in denied.text

    def test_data_view_supports_pages(self, monkeypatch, tmp_path):
        monkeypatch.chdir(tmp_path)
        content = "A" * 10_000 + "B" * 500
        (tmp_path / "wissen.txt").write_text(content, encoding="utf-8")

        first = handle_command("/dateien lesen wissen.txt", context={"settings": {"auto_tools": False}})
        second = handle_command("/dateien lesen wissen.txt 10000", context={"settings": {"auto_tools": False}})

        assert len(first.text) == 10_000
        assert first.metadata["next_offset"] == 10_000
        assert second.text == "B" * 500
        assert second.metadata["next_offset"] is None
        assert second.metadata["total_chars"] == len(content)

    def test_code_status_command(self):
        res = handle_command("/code status")
        assert "Code-Datenbestand" in res.text
        assert res.tag == "code"

    def test_code_generate_returns_local_hybrid_example(self, monkeypatch, tmp_path):
        (tmp_path / "beispiel.py").write_text("def neralith_probe():\n    return 'fixture'\n", encoding="utf-8")
        monkeypatch.setattr(tet_core, "CODE_DIR", tmp_path)
        result = handle_command("/code generiere neralith_probe", context={"settings": {"auto_tools": False}})
        assert "beispiel.py" in result.text
        assert "neralith_probe" in result.text

    def test_code_search_finds_content_match(self, monkeypatch, tmp_path):
        (tmp_path / "beispiel.py").write_text("# neralith fixture\n", encoding="utf-8")
        monkeypatch.setattr(tet_core, "CODE_DIR", tmp_path)
        result = handle_command("/code suche neralith", context={"settings": {"auto_tools": False}})
        assert "beispiel.py" in result.text

    def test_engine_synth_generates_and_saves_data(self, monkeypatch, tmp_path):
        monkeypatch.setattr(tet_core, "DATA_STORAGE", tmp_path)
        result = handle_command("/engine synth 2", context={"settings": {"auto_tools": False}})
        saved = __import__("json").loads((tmp_path / "synthetische_daten_gui.json").read_text(encoding="utf-8"))
        assert "gespeichert" in result.text.lower()
        assert len(saved["arithmetic"]["inputs"]) == 2
        assert len(saved["logic"]) == 2
        assert len(saved["grammar"]) == 2

    def test_engine_rl_trains_agent(self):
        result = handle_command("/engine rl 2", context={"settings": {"auto_tools": False}})
        assert "RL abgeschlossen: 2 Episoden" in result.text
        assert "Q-Werte" in result.text

    def test_engine_train_runs_pipeline(self, monkeypatch, tmp_path):
        monkeypatch.setattr(tet_core, "DATA_STORAGE", tmp_path)
        result = handle_command("/engine train 1", context={"settings": {"auto_tools": False}})
        assert "Engine-Training gestartet" in result.text
        assert "Verlust " in result.text
        assert (tmp_path / "gui_engine_checkpoint.json").is_file()
        assert (tmp_path / "gui_engine_checkpoint.state.json").is_file()

    def test_engine_web_is_explicit_bounded_and_does_not_save(self, monkeypatch, tmp_path):
        calls = []

        def fake_fetch(url, timeout):
            calls.append((url, timeout))
            return "Lokaler Mock-Inhalt"

        monkeypatch.setattr(tet_core.LiveInput, "fetch_web_text", staticmethod(fake_fetch))
        monkeypatch.setattr(tet_core, "DATA_STORAGE", tmp_path)
        result = handle_command("/engine web https://example.invalid/page", context={"settings": {"auto_tools": False}})
        assert result.text == "Lokaler Mock-Inhalt"
        assert calls == [("https://example.invalid/page", 10)]
        assert list(tmp_path.iterdir()) == []
        assert "Verwendung" in handle_command("/engine web", context={"settings": {"auto_tools": False}}).text

    def test_profile_returns_summary_not_only_count(self, monkeypatch):
        monkeypatch.setattr("gedaechtnis.profil_zusammenfassung_text", lambda: "Name: Testprofil\nInteressen: TET")
        result = handle_command("/profil", context={"settings": {"auto_tools": False}})
        assert "Name: Testprofil" in result.text
        assert "persönliche Fakten gespeichert" not in result.text

    def test_speak_command_invokes_local_speech(self, monkeypatch):
        calls = []
        monkeypatch.setattr(tet_core.sys, "platform", "win32")
        monkeypatch.setattr(
            tet_core,
            "vorlesen",
            lambda text, asynchron, **kwargs: calls.append((text, asynchron)),
        )
        result = handle_command("/sprich TET spricht lokal.", context={"settings": {"auto_tools": False}})
        assert calls == [("TET spricht lokal.", True)]
        assert "gestartet" in result.text.lower()

    @pytest.mark.parametrize("prompt", ["Wie heißt du", "Wie heisst du", "Wie heißt du?", "Wie heisst du?"])
    def test_name_variants_are_smalltalk_and_answer_tet(self, prompt):
        from ki import classify_intent

        assert classify_intent(prompt) == "smalltalk"
        result = handle_command(prompt, context={"settings": {"auto_tools": False}})
        assert "TET" in result.text

    def test_engine_help_command(self):
        res = handle_command("/engine hilfe")
        assert "/engine synth" in res.text
        assert res.sender == "Engine"

    def test_image_command_returns_structured_path_without_crash(self, monkeypatch):
        # Testet Behebung des alten btn_open_image AttributeError Bugs
        monkeypatch.setattr("core.tet_core.create_image", lambda prompt: "Bild erstellt: fixture.svg")
        res = handle_command("/bild Ein sonniger Berg")
        assert res.is_image is True
        assert res.image_path is not None
        assert Path(res.image_path).suffix in [".png", ".svg"]

    def test_last_image_open_is_limited_to_generated_image_directory(self, monkeypatch, tmp_path):
        image_dir = tmp_path / "bilder"
        image_dir.mkdir()
        image_path = image_dir / "test.svg"
        image_path.write_text("<svg/>", encoding="utf-8")
        opened = []
        monkeypatch.setattr(tet_core, "IMAGE_DIR", image_dir)
        monkeypatch.setattr(tet_core.sys, "platform", "win32")
        monkeypatch.setattr(tet_core, "open_image", lambda path: opened.append(path) or True)

        result = handle_command(
            "/bild öffnen",
            context={"image_path": str(image_path), "settings": {"auto_tools": False}},
        )
        preview = handle_command(
            "/bild vorschau",
            context={"image_path": str(image_path), "settings": {"auto_tools": False}},
        )
        denied = handle_command(
            "/bild öffnen",
            context={"image_path": str(tmp_path / "außerhalb.svg"), "settings": {"auto_tools": False}},
        )
        denied_preview = handle_command(
            "/bild vorschau",
            context={"image_path": str(tmp_path / "außerhalb.svg"), "settings": {"auto_tools": False}},
        )

        assert result.text == "Bild im Standardprogramm geöffnet."
        assert opened == [image_path.resolve()]
        assert preview.metadata["svg"] == "<svg/>"
        assert "freigegebenen Bilderordner" in denied.text
        assert "freigegebenen Bilderordner" in denied_preview.text

    def test_automatic_report_attached_when_enabled(self):
        res = handle_command("Ein Algorithmus löst Probleme systematisch.", context={"settings": {"auto_tools": True}})
        assert res.report != ""
        assert "Analyse:" in res.report
        assert "Zusammenfassung:" in res.report

    def test_conversational_follow_up(self):
        messages = [
            {"rolle": "du", "text": "Was ist künstliche Intelligenz?"},
            {"rolle": "ki", "text": "Künstliche Intelligenz bezeichnet Systeme..."},
        ]
        res = handle_command("mehr dazu", context={"messages": messages})
        assert res.text != ""


class TestTaskManager:
    def test_task_registration_and_execution(self):
        tm = TaskManager()
        executed = []

        def sample_job(stop_event, update_progress):
            executed.append("started")
            update_progress({"schritt": 1})
            while not stop_event.is_set():
                time.sleep(0.01)
                break
            executed.append("done")

        tm.register_task("job1", "Test Job", sample_job)
        info = tm.get_info("job1")
        assert info.status == TaskStatus.IDLE

        started = tm.start_task("job1")
        assert started is True
        time.sleep(0.05)

        info_after = tm.get_info("job1")
        assert info_after.status in [TaskStatus.RUNNING, TaskStatus.FINISHED]
        assert "schritt" in info_after.progress

    def test_task_stopping_via_individual_event(self):
        tm = TaskManager()
        stopped_cleanly = []

        def long_job(stop_event, update_progress):
            while not stop_event.is_set():
                time.sleep(0.01)
            stopped_cleanly.append(True)

        tm.register_task("long", "Langer Job", long_job)
        tm.start_task("long")
        assert tm.is_running("long")

        tm.stop_task("long", timeout=1.0)
        assert not tm.is_running("long")
        assert len(stopped_cleanly) == 1
        assert tm.get_info("long").status == TaskStatus.STOPPED

    def test_cannot_start_already_running_task(self):
        tm = TaskManager()

        def hanging_job(stop_event, update_progress):
            stop_event.wait(0.5)

        tm.register_task("hang", "Hanging", hanging_job)
        assert tm.start_task("hang") is True
        assert tm.start_task("hang") is False  # Bereits aktiv
        tm.stop_task("hang")


class TestSecurityManager:
    def test_allow_all_setting_prefers_central_configuration(self, monkeypatch, tmp_path):
        import core.security as security

        central = tmp_path / "settings.json"
        legacy = tmp_path / "einstellungen.json"
        central.write_text('{"allow_all_pc_actions": false}', encoding="utf-8")
        legacy.write_text('{"allow_all_pc_actions": true}', encoding="utf-8")
        monkeypatch.setattr(security, "APP_SETTINGS_FILE", central)
        monkeypatch.setattr(security, "SETTINGS_FILE", legacy)

        assert SecurityManager().is_allow_all_enabled() is False
        central.write_text('{"allow_all_pc_actions": true}', encoding="utf-8")
        assert SecurityManager().is_allow_all_enabled() is True

    def test_destructive_action_detection(self):
        sec = SecurityManager()
        assert sec.is_destructive("löschen", "datei.txt")
        assert sec.is_destructive("pc_befehl", "/pc loeschen datei.txt")
        assert sec.is_destructive("prozess beenden", "notepad.exe")
        assert not sec.is_destructive("status", "/pc systeminfo")
        assert not sec.is_destructive("lese", "wissen.txt")

    def test_allow_all_pc_actions_does_not_bypass_destructive(self):
        # Kernregel: allow_all darf Löschen/Verschieben/Beenden NIE umgehen
        sec = SecurityManager()
        # Mock allow_all_pc_actions = True
        sec.is_allow_all_enabled = lambda: True

        # Nicht-destruktiv -> darf automatisch bestätigt werden
        allowed_safe, _ = sec.confirm_action("lese", "/pc systeminfo", confirm_callback=None)
        assert allowed_safe is True

        # Destruktiv -> MUSS trotz allow_all abgelehnt werden, wenn kein Bestätigungs-Callback existiert
        allowed_destr, err = sec.confirm_action("löschen", "datei.txt", confirm_callback=None)
        assert allowed_destr is False
        assert "ausdrückliche Bestätigung" in err

    def test_source_geste_blocks_destructive_actions(self):
        # Gesten dürfen riskante PC-Aktionen nie direkt ausführen
        sec = SecurityManager()
        allowed, err = sec.confirm_action("löschen", "datei.txt", confirm_callback=lambda a, c: True, source="geste")
        assert allowed is False
        assert "Geste" in err or "geste" in err

    def test_emergency_stop_blocks_all(self):
        sec = SecurityManager()
        sec.set_emergency_stop()
        assert sec.is_emergency_blocked() is True

        allowed, err = sec.confirm_action("lese", "/pc systeminfo", confirm_callback=lambda a, c: True)
        assert allowed is False
        assert "Not-Aus" in err

        sec.release_emergency_stop()
        assert sec.is_emergency_blocked() is False

    def test_undo_stack_record_and_execute(self):
        sec = SecurityManager()
        state = {"file_exists": False}

        def rollback():
            state["file_exists"] = True
            return True

        sec.record_undo("Datei wiederherstellen", rollback)
        success, msg = sec.execute_undo()
        assert success is True
        assert state["file_exists"] is True
        assert "Rückgängig gemacht" in msg


class TestThemeTokens:
    def test_mix_hex_color(self):
        white = "#ffffff"
        darker = mix_hex_color(white, 0.5)
        assert darker == "#7f7f7f"

    def test_theme_tokens_generation(self):
        tokens = ThemeTokens.from_settings({"background_color": "#102030", "accent_color": "#ff5500"})
        assert tokens.bg_primary == "#102030"
        assert tokens.accent == "#ff5500"
        qss = tokens.to_qss()
        assert "#102030" in qss
        assert "#ff5500" in qss
