import io
import json

import update_service


def test_version_comparison_normalizes_v_prefix_and_trailing_zeroes():
    assert update_service.is_newer_version("v1.1.0", "1.0.9")
    assert not update_service.is_newer_version("1.0", "1.0.0")


def test_check_for_update_returns_latest_setup_with_api_digest(monkeypatch):
    payload = {
        "tag_name": "v1.2.0",
        "assets": [
            {
                "name": "TET-Setup-1.2.0.exe",
                "browser_download_url": "https://example.invalid/TET-Setup-1.2.0.exe",
                "digest": "sha256:" + "a" * 64,
            }
        ],
    }

    def fake_urlopen(request, timeout):
        return io.BytesIO(json.dumps(payload).encode("utf-8"))

    monkeypatch.setattr(update_service.urllib.request, "urlopen", fake_urlopen)

    update = update_service.check_for_update("1.0.0", "owner/repo")

    assert update.version == "1.2.0"
    assert update.sha256 == "a" * 64


def test_check_for_update_ignores_releases_without_digest(monkeypatch):
    payload = {
        "tag_name": "v1.2.0",
        "assets": [
            {
                "name": "TET-Setup-1.2.0.exe",
                "browser_download_url": "https://example.invalid/TET-Setup-1.2.0.exe",
            }
        ],
    }
    monkeypatch.setattr(
        update_service.urllib.request,
        "urlopen",
        lambda request, timeout: io.BytesIO(json.dumps(payload).encode("utf-8")),
    )

    assert update_service.check_for_update("1.0.0", "owner/repo") is None