"""Prüft und lädt signierte Windows-Updates aus GitHub Releases."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from release_config import EXPECTED_PUBLISHER, REPOSITORY

API_ROOT = "https://api.github.com/repos"
MAX_INSTALLER_SIZE = 1024 * 1024 * 1024


@dataclass(frozen=True)
class ReleaseUpdate:
    version: str
    download_url: str
    sha256: str


def _version_key(version: str) -> tuple[int, ...]:
    normalized = version.removeprefix("v")
    if not re.fullmatch(r"\d+(?:\.\d+)*", normalized):
        raise ValueError(f"Ungültige Release-Version: {version}")
    return tuple(int(part) for part in normalized.split("."))


def is_newer_version(candidate: str, current: str) -> bool:
    candidate_key = _version_key(candidate)
    current_key = _version_key(current)
    width = max(len(candidate_key), len(current_key))
    return candidate_key + (0,) * (width - len(candidate_key)) > current_key + (0,) * (width - len(current_key))


def check_for_update(current_version: str, repository: str = REPOSITORY) -> ReleaseUpdate | None:
    if not repository or "/" not in repository:
        return None

    request = urllib.request.Request(
        f"{API_ROOT}/{repository}/releases/latest",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "TET-Updater"},
    )
    with urllib.request.urlopen(request, timeout=12) as response:
        release = json.load(response)

    version = str(release.get("tag_name", "")).removeprefix("v")
    if not version or not is_newer_version(version, current_version):
        return None

    for asset in release.get("assets", []):
        asset_name = str(asset.get("name", "")).lower()
        if not asset_name.startswith("tet-setup-") or not asset_name.endswith(".exe"):
            continue
        digest = str(asset.get("digest", ""))
        if not digest.startswith("sha256:"):
            continue
        return ReleaseUpdate(version, str(asset["browser_download_url"]), digest.removeprefix("sha256:"))
    return None


def download_verified_update(update: ReleaseUpdate) -> Path:
    if sys.platform != "win32":
        raise RuntimeError("Windows-Updates können nur unter Windows installiert werden.")
    if not EXPECTED_PUBLISHER:
        raise RuntimeError("Für diesen Build ist kein vertrauenswürdiger Herausgeber konfiguriert.")

    request = urllib.request.Request(update.download_url, headers={"User-Agent": "TET-Updater"})
    digest = hashlib.sha256()
    temp_file = tempfile.NamedTemporaryFile(prefix="tet-update-", suffix="-setup.exe", delete=False)
    installer_path = Path(temp_file.name)
    size = 0
    try:
        with temp_file, urllib.request.urlopen(request, timeout=30) as response:
            while block := response.read(1024 * 1024):
                size += len(block)
                if size > MAX_INSTALLER_SIZE:
                    raise ValueError("Das Installationspaket überschreitet die erlaubte Größe.")
                digest.update(block)
                temp_file.write(block)

        if digest.hexdigest().lower() != update.sha256.lower():
            raise ValueError("Die SHA-256-Prüfung des Updates ist fehlgeschlagen.")

        environment = os.environ.copy()
        environment["TET_EXPECTED_PUBLISHER"] = EXPECTED_PUBLISHER
        verification = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "$s = Get-AuthenticodeSignature -LiteralPath $args[0]; "
                "if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -ne $env:TET_EXPECTED_PUBLISHER) { exit 1 }",
                str(installer_path),
            ],
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )
        if verification.returncode != 0:
            raise ValueError("Die Windows-Signatur des Updates ist ungültig oder stammt vom falschen Herausgeber.")
        return installer_path
    except Exception:
        installer_path.unlink(missing_ok=True)
        raise