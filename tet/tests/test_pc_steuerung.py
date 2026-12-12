import json

import pytest

import core.security as security
import ki
import pc_steuerung
import start_tet


@pytest.fixture
def pc_environment(monkeypatch, tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    settings_file = tmp_path / "settings.json"

    monkeypatch.setattr(pc_steuerung, "WORKSPACE", workspace)
    monkeypatch.setattr(pc_steuerung, "SETTINGS_FILE", settings_file)
    monkeypatch.setattr(pc_steuerung, "AUDIT_LOG", tmp_path / "pc_actions.log")
    monkeypatch.setattr(pc_steuerung, "GLOBAL_SECURITY", security.SecurityManager())
    monkeypatch.setattr(pc_steuerung, "SECURITY", pc_steuerung.PCSecurity())
    monkeypatch.setattr(pc_steuerung, "DISCOVERED_APPS", {})
    monkeypatch.setattr(security, "APP_SETTINGS_FILE", settings_file)
    monkeypatch.setattr(security, "SETTINGS_FILE", tmp_path / "legacy_settings.json")
    monkeypatch.setattr(security, "AUDIT_LOG_FILE", tmp_path / "security.log")

    return workspace, settings_file


def test_load_controlled_permissions_prefers_central_settings(monkeypatch, tmp_path):
    central = tmp_path / "config" / "settings.json"
    legacy = tmp_path / "einstellungen.json"
    central.parent.mkdir(parents=True, exist_ok=True)
    central.write_text(json.dumps({"pc_allowed_apps": {"test": "cmd.exe"}}), encoding="utf-8")
    legacy.write_text(json.dumps({"pc_allowed_apps": {"test": "notepad.exe"}}), encoding="utf-8")

    monkeypatch.setattr(pc_steuerung, "WORKSPACE", tmp_path)
    monkeypatch.setattr(pc_steuerung, "SETTINGS_FILE", legacy)
    monkeypatch.setattr(pc_steuerung, "APP_SETTINGS_FILE", central)

    _, apps = pc_steuerung._load_controlled_permissions()

    assert apps["test"] == "cmd.exe"


def test_open_oberflaeche_uses_ui_package_entrypoint(monkeypatch):
    seen = {}

    def fake_popen(args, **kwargs):
        seen["args"] = args
        seen["kwargs"] = kwargs
        return object()

    monkeypatch.setattr(ki.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(ki.sys, "executable", "/usr/bin/python")

    ki.open_oberflaeche()

    assert seen["args"][:3] == ["/usr/bin/python", "-m", "ui"]
    assert "oberflaeche.py" not in " ".join(seen["args"])


def test_reset_clears_central_and_legacy_settings(monkeypatch, tmp_path):
    central = tmp_path / "config" / "settings.json"
    legacy = tmp_path / "einstellungen.json"
    central.parent.mkdir(parents=True, exist_ok=True)
    central.write_text('{"allow_all_pc_actions": true}', encoding="utf-8")
    legacy.write_text('{"allow_all_pc_actions": false}', encoding="utf-8")

    monkeypatch.setattr(start_tet, "APP_SETTINGS_FILE", central)
    monkeypatch.setattr(start_tet, "LEGACY_SETTINGS_FILE", legacy)
    monkeypatch.setattr(start_tet.os, "chdir", lambda *args, **kwargs: None)

    result = start_tet.main(["--reset", "--no-gui"])

    assert result == 0
    assert not central.exists()
    assert not legacy.exists()


def test_app_start_without_confirmation_does_not_start_process(pc_environment, monkeypatch):
    started = []
    monkeypatch.setattr(pc_steuerung.subprocess, "Popen", lambda *args, **kwargs: started.append(args))

    response = pc_steuerung.execute("/pc starte notepad")

    assert "ausdrückliche Bestätigung" in response
    assert started == []


def test_rejected_app_start_does_not_start_process(pc_environment, monkeypatch):
    started = []
    monkeypatch.setattr(pc_steuerung.subprocess, "Popen", lambda *args, **kwargs: started.append(args))

    response = pc_steuerung.execute(
        "/pc starte notepad",
        confirm=lambda action, command: False,
    )

    assert "nicht bestätigt" in response
    assert started == []


def test_confirmed_app_start_uses_allowed_executable(pc_environment, monkeypatch):
    started = []
    monkeypatch.setattr(
        pc_steuerung.subprocess,
        "Popen",
        lambda *args, **kwargs: started.append((args, kwargs)),
    )

    response = pc_steuerung.execute(
        "/pc starte notepad",
        confirm=lambda action, command: True,
    )

    assert response == "Gestartet: notepad"
    assert started == [((['notepad.exe'],), {"shell": False})]


def test_emergency_stop_blocks_confirmed_app_start(pc_environment, monkeypatch):
    started = []
    monkeypatch.setattr(pc_steuerung.subprocess, "Popen", lambda *args, **kwargs: started.append(args))
    pc_steuerung.SECURITY.activate_emergency_stop()

    response = pc_steuerung.execute(
        "/pc starte notepad",
        confirm=lambda action, command: True,
    )

    assert "Not-Aus/Widerruf" in response
    assert started == []


def test_allow_all_does_not_bypass_confirmation_for_destructive_command(
    pc_environment,
    monkeypatch,
    tmp_path,
):
    _, settings_file = pc_environment
    executable = tmp_path / "loeschen.exe"
    executable.write_text("test executable", encoding="utf-8")
    settings_file.write_text(
        json.dumps({
            "allow_all_pc_actions": True,
            "pc_allowed_apps": {"loeschen": str(executable)},
        }),
        encoding="utf-8",
    )
    started = []
    monkeypatch.setattr(pc_steuerung.subprocess, "Popen", lambda *args, **kwargs: started.append(args))

    response = pc_steuerung.execute("/pc programm loeschen")

    assert "ausdrückliche Bestätigung" in response
    assert started == []


def test_voice_source_cannot_run_destructive_command(pc_environment, monkeypatch, tmp_path):
    _, settings_file = pc_environment
    executable = tmp_path / "loeschen.exe"
    executable.write_text("test executable", encoding="utf-8")
    settings_file.write_text(
        json.dumps({"pc_allowed_apps": {"loeschen": str(executable)}}),
        encoding="utf-8",
    )
    started = []
    monkeypatch.setattr(pc_steuerung.subprocess, "Popen", lambda *args, **kwargs: started.append(args))

    response = pc_steuerung.execute(
        "/pc programm loeschen",
        confirm=lambda action, command: True,
        source="stimme",
    )

    assert "nicht per stimme ausgeführt" in response
    assert started == []


def test_rejected_workflow_does_not_start_first_step(pc_environment, monkeypatch):
    started = []
    monkeypatch.setattr(pc_steuerung.subprocess, "Popen", lambda *args, **kwargs: started.append(args))

    response = pc_steuerung.execute(
        "/pc workflow /pc starte notepad; /pc starte rechner",
        confirm=lambda action, command: False,
    )

    assert "nicht bestätigt" in response
    assert started == []


def test_workflow_stops_after_a_step_is_rejected(pc_environment, monkeypatch):
    decisions = iter((True, False, True))
    started = []
    monkeypatch.setattr(
        pc_steuerung.subprocess,
        "Popen",
        lambda *args, **kwargs: started.append(args),
    )

    response = pc_steuerung.execute(
        "/pc workflow /pc starte notepad; /pc starte rechner",
        confirm=lambda action, command: next(decisions),
    )

    assert "Aktion wurde nicht bestätigt." in response
    assert "Gestartet: rechner" not in response
    assert started == []
    audit_entries = [
        json.loads(line)
        for line in pc_steuerung.AUDIT_LOG.read_text(encoding="utf-8").splitlines()
    ]
    workflow_statuses = [entry["status"] for entry in audit_entries if entry["aktion"] == "workflow"]
    assert workflow_statuses[-1] == "abgebrochen"


def test_confirmed_workflow_executes_all_steps(pc_environment, monkeypatch):
    decisions = iter((True, True, True))
    started = []
    monkeypatch.setattr(
        pc_steuerung.subprocess,
        "Popen",
        lambda *args, **kwargs: started.append(args[0]),
    )

    response = pc_steuerung.execute(
        "/pc workflow /pc starte notepad; /pc starte rechner",
        confirm=lambda action, command: next(decisions),
    )

    assert "Gestartet: notepad" in response
    assert "Gestartet: rechner" in response
    assert started == [["notepad.exe"], ["calc.exe"]]
    audit_entries = [
        json.loads(line)
        for line in pc_steuerung.AUDIT_LOG.read_text(encoding="utf-8").splitlines()
    ]
    workflow_statuses = [entry["status"] for entry in audit_entries if entry["aktion"] == "workflow"]
    assert workflow_statuses[-1] == "ausgeführt"


def test_invalid_web_url_does_not_open_browser(pc_environment, monkeypatch):
    opened = []
    monkeypatch.setattr(pc_steuerung.webbrowser, "open_new_tab", lambda url: opened.append(url))

    response = pc_steuerung.execute(
        "/pc web file:///c:/private.txt",
        confirm=lambda action, command: True,
    )

    assert "Nur vollständige http://- oder https://" in response
    assert opened == []


def test_file_outside_workspace_is_not_read(pc_environment, tmp_path):
    outside_file = tmp_path / "outside.txt"
    outside_file.write_text("private test content", encoding="utf-8")

    response = pc_steuerung.execute(
        f"/pc zeige {outside_file}",
        confirm=lambda action, command: True,
    )

    assert response == "Nur vorhandene Dateien innerhalb des Workspace dürfen gelesen werden."


def test_symlink_outside_workspace_is_not_read(pc_environment, tmp_path):
    workspace, _ = pc_environment
    outside_file = tmp_path / "outside.txt"
    outside_file.write_text("private test content", encoding="utf-8")
    linked_file = workspace / "linked.txt"
    try:
        linked_file.symlink_to(outside_file)
    except OSError as error:
        pytest.skip(f"Symlink creation is unavailable: {error}")

    response = pc_steuerung.execute(
        f"/pc zeige {linked_file}",
        confirm=lambda action, command: True,
    )

    assert response == "Nur vorhandene Dateien innerhalb des Workspace dürfen gelesen werden."


def test_audit_log_redacts_passwords(pc_environment):
    pc_steuerung.audit_action("test", "abgelehnt", "passwort=example-secret")

    audit_entry = json.loads(pc_steuerung.AUDIT_LOG.read_text(encoding="utf-8"))

    assert "example-secret" not in audit_entry["details"]
    assert audit_entry["details"] == "[möglicher Geheimnisinhalt redigiert]"