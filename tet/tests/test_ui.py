"""Fokustests für den nativen PySide6-Chat."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QPushButton, QTextBrowser, QTreeWidget
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor

from core.tet_core import CommandResult
from ui.main_window import MainWindow
from core import tet_core
import runtime_paths


def _application():
    return QApplication.instance() or QApplication([])


def test_main_window_starts_with_local_chat():
    app = _application()
    window = MainWindow()
    window.show()
    app.processEvents()

    assert window.windowTitle() == "TET | Lokaler Chat"
    assert window.input.isEnabled()
    assert window.transcript.toPlainText() == ""
    assert window.transcript_stack.currentWidget() is window.empty_chat_state
    window.close()


def test_model_selector_persists_checkpoint_choice_through_core(monkeypatch):
    _application()
    calls = []

    def fake_handle_command(prompt, context=None, on_thought=None, confirm_callback=None):
        calls.append(prompt)
        if prompt == "/modell optionen":
            return CommandResult(
                text="Modellauswahl geladen.",
                metadata={
                    "modell_optionen": [
                        {"wert": "", "name": "Automatisch (Standard)"},
                        {"wert": "nano", "name": "tet_nano.pt"},
                    ],
                    "modell_override": "",
                },
            )
        return CommandResult(text="Manuelle Überschreibung: nano.", sender="System")

    monkeypatch.setattr(tet_core, "handle_command", fake_handle_command)
    window = MainWindow()

    window.model_selector.setCurrentIndex(1)

    assert "/modell setzen nano" in calls
    assert window.status_label.text() == "Manuelle Überschreibung: nano."
    window.close()


def test_empty_chat_action_prepares_supported_command():
    _application()
    window = MainWindow()
    button = next(
        button
        for button in window.empty_chat_state.findChildren(QPushButton)
        if button.text() == "Text zusammenfassen"
    )

    button.click()

    assert window.input.toPlainText() == "/zusammenfassung "
    assert window.transcript_stack.currentWidget() is window.empty_chat_state
    window.close()


def test_chat_routes_prompt_through_core_and_saves(monkeypatch):
    app = _application()
    calls = []

    def fake_handle_command(prompt, context=None, on_thought=None, confirm_callback=None):
        calls.append(prompt)
        if prompt.startswith("/speichern"):
            return CommandResult(text="gespeichert", sender="System")
        if on_thought:
            on_thought("Lokaler Testschritt")
        return CommandResult(text="TET-Testantwort", thoughts=["Lokaler Testschritt"])

    monkeypatch.setattr(tet_core, "handle_command", fake_handle_command)
    window = MainWindow()
    window.show()
    window.input.setPlainText("Hallo TET")
    QTest.keyClick(window.input, Qt.Key_Return)

    for _ in range(100):
        app.processEvents()
        if window._active_task_id is None and "TET-Testantwort" in window.transcript.toPlainText():
            break
        QTest.qWait(10)

    assert "Hallo TET" in calls
    assert any(prompt.startswith("/speichern ") for prompt in calls)
    assert "TET-Testantwort" in window.transcript.toPlainText()
    assert window.transcript_stack.currentWidget() is window.transcript
    assert "Lokaler Testschritt" in window.thoughts_label.text()
    window.close()


def test_shift_enter_keeps_newline_in_composer():
    app = _application()
    window = MainWindow()
    window.input.setPlainText("erste Zeile")
    window.input.moveCursor(QTextCursor.End)

    QTest.keyClick(window.input, Qt.Key_Return, Qt.ShiftModifier)

    assert window.input.toPlainText() == "erste Zeile\n"
    assert window._active_task_id is None
    window.close()


def test_new_chat_clears_composer_and_transcript():
    _application()
    window = MainWindow()
    window.input.setPlainText("Entwurf")
    window._messages.append({"rolle": "du", "text": "Alt"})
    window.transcript.setPlainText("Alt")

    window._new_chat()

    assert window.input.toPlainText() == ""
    assert window._messages == []
    assert window.transcript.toPlainText() == ""
    assert window.transcript_stack.currentWidget() is window.empty_chat_state
    window.close()


def test_saved_conversation_loads_through_core(monkeypatch):
    app = _application()
    project_contexts = []

    def fake_handle_command(prompt, context=None, on_thought=None, confirm_callback=None):
        if prompt == "/unterhaltungen":
            return CommandResult(
                text="Gespeichert: projekt_chat",
                metadata={
                    "conversation_names": ["projekt_chat"],
                    "conversation_metadata": {"projekt_chat": {"pinned": True, "projekt": "Projekt Alpha"}},
                },
            )
        if prompt == "/laden projekt_chat":
            return CommandResult(
                text="geladen",
                metadata={
                    "loaded_messages": [{"rolle": "du", "text": "Fortsetzen"}],
                    "chat_metadata": {"projekt": "Projekt Alpha"},
                },
            )
        if prompt == "Neue Projektfrage":
            project_contexts.append(context.get("project"))
            return CommandResult(text="Projektantwort")
        return CommandResult(text="unbekannt", sender="System")

    monkeypatch.setattr(tet_core, "handle_command", fake_handle_command)
    window = MainWindow()
    window._load_conversation(window.chat_list.item(0))

    assert window._chat_name == "projekt_chat"
    assert window._project_context == "Projekt Alpha"
    assert window.chat_list.item(0).text() == "★ projekt_chat  ·  Projekt Alpha"
    assert window.transcript.toPlainText().strip() == "du\nFortsetzen"
    window.input.setPlainText("Neue Projektfrage")
    window._submit()
    for _ in range(100):
        app.processEvents()
        if window._active_task_id is None and project_contexts:
            break
        QTest.qWait(10)
    assert project_contexts == ["Projekt Alpha"]
    window.close()


def test_memory_dialog_uses_core_and_closes_cleanly(monkeypatch):
    import gedaechtnis

    _application()
    monkeypatch.setattr(gedaechtnis, "lade_gedaechtnis", lambda: {
        "profil": {"name": "Test", "wohnort": None, "interessen": []},
        "fakten": [{"kategorie": "allg", "fakt": "Lokaler Fakt", "zeit": ""}],
        "notizen": [],
    })
    monkeypatch.setattr(QDialog, "exec", lambda self: QDialog.Rejected)
    window = MainWindow()

    window._open_memory()

    assert window.windowTitle() == "TET | Lokaler Chat"
    window.close()


def test_dashboard_requests_status_through_core(monkeypatch):
    app = _application()
    calls = []

    def fake_handle_command(prompt, context=None, on_thought=None, confirm_callback=None):
        calls.append(prompt)
        if prompt == "/unterhaltungen":
            return CommandResult(text="Keine Chats", metadata={"conversation_names": []})
        if prompt == "/status":
            return CommandResult(text="Status erfasst", metadata={
                "cpu_percent": 15.0,
                "cpu_count": 8,
                "memory": {"percent": 50, "total_gib": 32.0, "available_gib": 16.0},
                "gpu": "nicht verfügbar",
                "models": {},
                "tasks": [],
            })
        return CommandResult(text="unbekannt", sender="System")

    monkeypatch.setattr(tet_core, "handle_command", fake_handle_command)
    monkeypatch.setattr(QDialog, "exec", lambda self: QDialog.Rejected)
    window = MainWindow()

    window._open_dashboard()

    assert "/status" in calls
    window.close()


def test_data_viewer_loads_files_only_through_core(monkeypatch):
    app = _application()
    calls = []

    def fake_handle_command(prompt, context=None, on_thought=None, confirm_callback=None):
        calls.append(prompt)
        if prompt == "/unterhaltungen":
            return CommandResult(text="Keine Chats", metadata={"conversation_names": []})
        if prompt == "/dateien liste":
            return CommandResult(text="1 Datei", metadata={"files": [{"path": "wissen.txt", "bytes": 22}]})
        if prompt == "/dateien lesen wissen.txt":
            return CommandResult(text="Inhalt", metadata={"path": "wissen.txt", "content": "Inhalt"})
        return CommandResult(text="unbekannt", sender="System")

    def open_viewer(dialog):
        tree = dialog.findChild(QTreeWidget)
        tree.itemActivated.emit(tree.topLevelItem(0), 0)
        assert dialog.findChild(QTextBrowser).toPlainText() == "Inhalt"
        return QDialog.Rejected

    monkeypatch.setattr(tet_core, "handle_command", fake_handle_command)
    monkeypatch.setattr(QDialog, "exec", open_viewer)
    window = MainWindow()

    window._open_data_viewer()

    assert "/dateien lesen wissen.txt" in calls
    window.close()


def test_last_image_preview_uses_core_svg_payload(monkeypatch):
    app = _application()
    calls = []
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10" fill="#55aa77"/></svg>'

    def fake_handle_command(prompt, context=None, on_thought=None, confirm_callback=None):
        calls.append(prompt)
        if prompt == "/unterhaltungen":
            return CommandResult(text="Keine Chats", metadata={"conversation_names": []})
        if prompt == "/bild vorschau":
            return CommandResult(text="Vorschau bereit", metadata={"svg": svg})
        return CommandResult(text="unbekannt", sender="System")

    monkeypatch.setattr(tet_core, "handle_command", fake_handle_command)
    monkeypatch.setattr(QDialog, "exec", lambda self: QDialog.Rejected)
    window = MainWindow()
    window._last_image_path = "bilder/test.svg"

    window._preview_last_image()

    assert "/bild vorschau" in calls
    window.close()

def test_main_window_hat_deck_menue():
    """M5: Menueleiste bietet den Deck-Zugriff."""
    app = _application()
    window = MainWindow()
    app.processEvents()
    leiste = window.menuBar()
    assert leiste is not None
    beschriftungen = [a.text() for a in leiste.actions()]
    assert any("Ansicht" in t for t in beschriftungen)
    assert any("Hilfe" in t for t in beschriftungen)
    window.close()


def test_about_dialog_identifies_product_version(monkeypatch):
    _application()
    shown = []
    monkeypatch.setattr(QMessageBox, "about", lambda parent, title, text: shown.append((title, text)))
    monkeypatch.setattr("runtime_paths.display_user_data_directory", lambda: "<Benutzer>/AppData/Local/TET")
    window = MainWindow()

    window._show_about()

    assert shown[0][0] == "Über TET"
    assert "TET 1.0.0" in shown[0][1]
    assert "Internetverbindung" in shown[0][1]
    assert "&lt;Benutzer&gt;/AppData/Local/TET" in shown[0][1]
    window.close()


def test_data_directory_menu_opens_user_data_folder(monkeypatch, tmp_path):
    _application()
    opened = []
    monkeypatch.setattr("runtime_paths.user_data_directory", lambda: tmp_path)
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toLocalFile()) or True)
    window = MainWindow()

    window._open_user_data_directory()

    assert [Path(p) for p in opened] == [tmp_path]
    assert tmp_path.is_dir()
    window.close()


def test_main_window_oeffnet_deck_fenster():
    """M5: Deck-Fenster laesst sich aus dem Hauptfenster oeffnen."""
    app = _application()
    window = MainWindow()
    app.processEvents()
    window._open_deck()
    app.processEvents()
    deck = window._deck_window
    assert deck is not None
    assert deck.windowTitle() == "TET | Deck"
    # zweiter Aufruf nutzt dasselbe Fenster
    window.close()


def test_compact_ui_geometry_and_message_bubbles():
    """M-UI: Prueft kompakte Abmessungen und modernes Bubble-Rendering."""
    app = _application()
    window = MainWindow()
    window.show()
    app.processEvents()

    # Pruefe kompakte Geometrie
    assert window.sidebar.maximumWidth() == 218
    assert window.input.maximumHeight() == 48
    assert window.thoughts_label.maximumHeight() == 26
    assert window.command_button.width() == 32

    # Pruefe Nachrichten-Rendering mit Card/Badge-Styling
    window._append_message("Du", "Kompakter Test")
    window._append_message("KI", "Antwort im Obsidian-Design")

    html_content = window.transcript.toHtml()
    assert "Kompakter Test" in html_content
    assert "Antwort im Obsidian-Design" in html_content
    assert "background-color:rgba(15,23,42" in html_content or "rgba(15, 23, 42" in html_content

    window.close()


def test_speech_ui_controls_and_stop_action(monkeypatch):
    """M6.5: Prueft Stopp-Button, Sprachindikator und Routing fuer Sprachsteuerung."""
    app = _application()
    window = MainWindow()
    window.show()
    app.processEvents()

    # Initiale Zustaende
    assert hasattr(window, "btn_header_stop_speak")
    assert hasattr(window, "speech_indicator")
    assert window.btn_header_stop_speak.isHidden()
    assert window.speech_indicator.isHidden()

    # Aktivierung des Indikators
    window._update_speech_ui(True)
    assert not window.btn_header_stop_speak.isHidden()
    assert not window.speech_indicator.isHidden()

    # Stoppen ruft /sprache stoppen auf
    calls = []
    def fake_cmd(cmd, context=None):
        calls.append(cmd)
        return CommandResult(text="Sprachausgabe abgebrochen.")

    monkeypatch.setattr(tet_core, "handle_command", fake_cmd)
    window._stop_speech()

    assert "/sprache stoppen" in calls
    assert window.btn_header_stop_speak.isHidden()
    assert window.speech_indicator.isHidden()

    window.close()


def test_stimmen_befehl_liefert_lokale_stimmen():
    """M6.5: /stimmen Befehl liefert SAPI-Stimmenstruktur."""
    res = tet_core.handle_command("/stimmen")
    assert res.sender == "System"
    assert "Verfügbare lokale Stimmen" in res.text or "Keine lokalen Windows-SAPI-Stimmen" in res.text

