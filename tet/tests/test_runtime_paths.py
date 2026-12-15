from pathlib import Path

import runtime_paths


def test_frozen_install_uses_local_app_data_and_migrates_user_files(tmp_path, monkeypatch):
    install = tmp_path / "install"
    install.mkdir()
    (install / "gedaechtnis.json").write_text("legacy", encoding="utf-8")
    (install / "unterhaltungen").mkdir()
    (install / "unterhaltungen" / "chat.json").write_text("chat", encoding="utf-8")
    local = tmp_path / "local"

    monkeypatch.setattr(runtime_paths.sys, "frozen", True, raising=False)
    monkeypatch.setattr(runtime_paths.sys, "executable", str(install / "TET.exe"))
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    runtime_paths._migration_roots.clear()

    data_directory = runtime_paths.user_data_directory()

    assert data_directory == local / "TET"
    assert (data_directory / "gedaechtnis.json").read_text(encoding="utf-8") == "legacy"
    assert (data_directory / "unterhaltungen" / "chat.json").read_text(encoding="utf-8") == "chat"


def test_migration_never_overwrites_existing_user_data(tmp_path, monkeypatch):
    install = tmp_path / "install"
    install.mkdir()
    (install / "gedaechtnis.json").write_text("legacy", encoding="utf-8")
    local = tmp_path / "local"
    destination = local / "TET"
    destination.mkdir(parents=True)
    (destination / "gedaechtnis.json").write_text("new", encoding="utf-8")

    monkeypatch.setattr(runtime_paths.sys, "frozen", True, raising=False)
    monkeypatch.setattr(runtime_paths.sys, "executable", str(install / "TET.exe"))
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    runtime_paths._migration_roots.clear()

    assert runtime_paths.user_data_path("gedaechtnis.json").read_text(encoding="utf-8") == "new"


def test_source_mode_keeps_current_working_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime_paths.sys, "frozen", False, raising=False)
    monkeypatch.chdir(tmp_path)

    assert runtime_paths.user_data_path("unterhaltungen") == Path("unterhaltungen")
    assert runtime_paths.user_data_path("unterhaltungen").resolve() == Path.cwd() / "unterhaltungen"


def test_display_user_data_directory_masks_home_name(tmp_path, monkeypatch):
    home = tmp_path / "Users" / "MeinName"
    data_directory = home / "AppData" / "Local" / "TET"
    monkeypatch.setattr(runtime_paths.Path, "home", classmethod(lambda cls: home))

    displayed = runtime_paths.display_user_data_directory(data_directory)

    assert displayed == "<Benutzer>/AppData/Local/TET"
    assert "MeinName" not in displayed