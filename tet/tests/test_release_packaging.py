from pathlib import Path

from build_release import build_release_bundle


def test_build_release_bundle_creates_desktop_and_readme(tmp_path):
    out_dir = tmp_path / "release"

    result = build_release_bundle(out_dir)

    assert result == out_dir
    assert (out_dir / "TET.desktop").exists()
    assert (out_dir / "README.txt").exists()
    desktop = (out_dir / "TET.desktop").read_text(encoding="utf-8")
    assert "Name=TET" in desktop
    assert "Exec=tet" in desktop
    assert "TET 1.0.0" in (out_dir / "README.txt").read_text(encoding="utf-8")
