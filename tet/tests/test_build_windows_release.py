from pathlib import Path

import build_windows_release


def test_cleanup_old_build_artifacts_removes_stale_dist(tmp_path, monkeypatch):
    root = tmp_path / "proj"
    root.mkdir()
    dist_dir = root / "dist" / "TET"
    dist_dir.mkdir(parents=True)
    (dist_dir / "cv2.pyd").write_text("x", encoding="utf-8")

    monkeypatch.setattr(build_windows_release, "ROOT", root)

    build_windows_release.cleanup_old_build_artifacts()

    assert not (root / "dist").exists()
