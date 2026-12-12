"""Lokale Modellverwaltung für TET (M4b).

Unterscheidet echte Checkpoint-Varianten (vorhandene Modelldateien) von
Rollenprofilen (reine Vorauswahlen ohne eigene Datei), Kandidaten und
Sicherungen. Die Auswahl erfolgt automatisch nach Aufgabe, eine manuelle
Überschreibung schlägt die Automatik immer vor. Installationen neuer
Modelle erfolgen ausschließlich nach ausdrücklicher Bestätigung aus dem
Projektordner; Originalgewichte werden nie überschrieben. Es gibt keinen
automatischen Download.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from runtime_paths import app_directory, user_data_path

MODELL_VERZEICHNIS = user_data_path("engine_modelle")
KANDIDATEN_VERZEICHNIS = MODELL_VERZEICHNIS / "candidates"
QWEN_ID = "qwen2.5-0.5b-instruct"
QWEN_NAME = "Qwen2.5-0.5B-Instruct"
QWEN_MODEL_PATH = MODELL_VERZEICHNIS / QWEN_NAME
SETTINGS_DATEI = user_data_path("config", "settings.json")
EVAL_LAUF_VERZEICHNIS = user_data_path("eval", "laeufe")

GROESSEN = ("nano", "small", "medium", "large")

# Rollenprofile sind reine Vorauswahlen – sie besitzen keine eigene Modelldatei.
ROLLEN = {
    "schnell": {
        "beschreibung": "Schnelle Antworten auf leichten Checkpoints",
        "reihenfolge": ("small", "nano", "medium", "large"),
    },
    "standard": {
        "beschreibung": "Ausgewogen für die meisten Aufgaben",
        "reihenfolge": ("medium", "small", "nano", "large"),
    },
    "stark": {
        "beschreibung": "Komplexe Aufgaben mit dem größten vorhandenen Modell",
        "reihenfolge": ("large", "medium", "small", "nano"),
    },
}

# Aufgaben werden automatisch einem Rollenprofil zugeordnet.
AUFGABENROLLEN = {
    "standard": "standard",
    "antwort": "schnell",
    "schnell": "schnell",
    "smalltalk": "schnell",
    "komplex": "stark",
    "code": "stark",
    "programmieren": "stark",
    "training": "stark",
    "lernen": "stark",
}

DATENDATEIEN = {
    "Sprachtransformer (Daten)": MODELL_VERZEICHNIS / "sprach_transformer.json",
    "Zeichen-RNN (Daten)": user_data_path("modell.json"),
}


@dataclass(frozen=True)
class Modelleintrag:
    name: str
    art: str  # "checkpoint" | "kandidat" | "sicherung" | "rolle" | "daten"
    pfad: str | None
    vorhanden: bool
    bytes: int
    beschreibung: str


def _datei_eintrag(name: str, art: str, pfad: Path, beschreibung: str) -> Modelleintrag:
    vorhanden = pfad.is_file()
    return Modelleintrag(
        name=name,
        art=art,
        pfad=pfad.as_posix(),
        vorhanden=vorhanden,
        bytes=pfad.stat().st_size if vorhanden else 0,
        beschreibung=beschreibung,
    )


def _qwen_vorhanden(pfad: Path | None = None) -> bool:
    pfad = pfad or QWEN_MODEL_PATH
    return (
        pfad.is_dir()
        and (pfad / "config.json").is_file()
        and (any(pfad.glob("*.safetensors")) or any(pfad.glob("*.bin")))
    )


def _qwen_model_pfad() -> Path:
    if _qwen_vorhanden():
        return QWEN_MODEL_PATH
    if getattr(sys, "frozen", False):
        executable_dir = app_directory()
        for root in (
            executable_dir,
            executable_dir.parent,
            executable_dir.parent.parent,
            executable_dir.parent.parent.parent,
        ):
            kandidat = root / "engine_modelle" / QWEN_NAME
            if _qwen_vorhanden(kandidat):
                return kandidat
    return QWEN_MODEL_PATH


def inventar() -> list[Modelleintrag]:
    """Erstellt das Inventar: echte Dateien versus Rollenprofile ohne eigene Datei."""
    eintraege: list[Modelleintrag] = []
    for groesse in GROESSEN:
        eintraege.append(
            _datei_eintrag(
                f"tet_{groesse}.pt",
                "checkpoint",
                MODELL_VERZEICHNIS / f"tet_{groesse}.pt",
                f"Torch-Checkpoint '{groesse}'",
            )
        )
    if KANDIDATEN_VERZEICHNIS.is_dir():
        for pfad in sorted(KANDIDATEN_VERZEICHNIS.glob("*.pt")):
            eintraege.append(_datei_eintrag(pfad.name, "kandidat", pfad, "Trainingskandidat, noch nicht aktiv"))
    if MODELL_VERZEICHNIS.is_dir():
        for pfad in sorted(MODELL_VERZEICHNIS.glob("*.pt.backup*")):
            eintraege.append(_datei_eintrag(pfad.name, "sicherung", pfad, "Sicherungskopie, kein aktiver Checkpoint"))
    qwen_pfad = _qwen_model_pfad()
    eintraege.append(
        Modelleintrag(
            name=QWEN_NAME,
            art="qwen",
            pfad=qwen_pfad.as_posix(),
            vorhanden=_qwen_vorhanden(qwen_pfad),
            bytes=0,
            beschreibung="Lokales Qwen2.5-0.5B-Instruct-Modell",
        )
    )
    for groesse, pfad in DATENDATEIEN.items():
        eintraege.append(_datei_eintrag(pfad.name, "daten", pfad, groesse))
    for rolle, daten in ROLLEN.items():
        vorhanden = any(
            (MODELL_VERZEICHNIS / f"tet_{groesse}.pt").is_file()
            for groesse in daten["reihenfolge"]
        )
        eintraege.append(
            Modelleintrag(
                name=rolle,
                art="rolle",
                pfad=None,
                vorhanden=vorhanden,
                bytes=0,
                beschreibung=f"Rollenprofil: {daten['beschreibung']} (keine eigene Datei)",
            )
        )
    return eintraege


def lese_override() -> str | None:
    """Liest die manuelle Modellüberschreibung aus der zentralen Einstellungsdatei."""
    if not SETTINGS_DATEI.is_file():
        return None
    try:
        daten = json.loads(SETTINGS_DATEI.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(daten, dict):
        return None
    wert = daten.get("modell_override")
    return wert if isinstance(wert, str) and wert else None


def schreibe_override(wert: str | None) -> None:
    """Speichert ausschließlich den Schlüssel 'modell_override' in config/settings.json."""
    if wert is not None:
        if wert not in GROESSEN and wert not in ROLLEN and wert != QWEN_ID:
            raise ValueError(f"Unbekannte Modellüberschreibung: {wert}")
    aktuell: dict = {}
    if SETTINGS_DATEI.is_file():
        gespeichert = json.loads(SETTINGS_DATEI.read_text(encoding="utf-8"))
        if not isinstance(gespeichert, dict):
            raise ValueError("Die zentrale Einstellungsdatei enthält kein JSON-Objekt.")
        aktuell = gespeichert
    if wert is None:
        aktuell.pop("modell_override", None)
    else:
        aktuell["modell_override"] = wert
    SETTINGS_DATEI.parent.mkdir(parents=True, exist_ok=True)
    temporaer = SETTINGS_DATEI.with_name(f".{SETTINGS_DATEI.name}.tmp")
    temporaer.write_text(json.dumps(aktuell, ensure_ascii=False, indent=2), encoding="utf-8")
    temporaer.replace(SETTINGS_DATEI)


def waehle_modell(aufgabe: str = "standard", override: str | None = None) -> dict:
    """Wählt einen Checkpoint: manuelle Überschreibung schlägt die automatische Auswahl."""
    if override is None:
        override = lese_override()
    rolle = AUFGABENROLLEN.get((aufgabe or "standard").casefold(), "standard")
    quelle = "automatisch"
    if override:
        quelle = "überschreibung"
        if override == QWEN_ID:
            qwen_pfad = _qwen_model_pfad()
            vorhanden = _qwen_vorhanden(qwen_pfad)
            return {
                "status": "gewaehlt" if vorhanden else "nicht_vorhanden",
                "quelle": quelle,
                "aufgabe": aufgabe,
                "rolle": rolle,
                "groesse": QWEN_NAME if vorhanden else None,
                "modell_id": QWEN_ID,
                "pfad": qwen_pfad.as_posix() if vorhanden else None,
                "hinweis": "" if vorhanden else f"Qwen-Modellordner fehlt oder ist unvollständig: {qwen_pfad}",
            }
        if override in ROLLEN:
            rolle = override
            reihenfolge = ROLLEN[override]["reihenfolge"]
        elif override in GROESSEN:
            reihenfolge = (override,)
        else:
            return {
                "status": "ungueltig",
                "quelle": quelle,
                "aufgabe": aufgabe,
                "rolle": rolle,
                "groesse": None,
                "pfad": None,
                "hinweis": f"Unbekannte Überschreibung '{override}'.",
            }
    else:
        reihenfolge = ROLLEN[rolle]["reihenfolge"]

    for groesse in reihenfolge:
        pfad = MODELL_VERZEICHNIS / f"tet_{groesse}.pt"
        if pfad.is_file():
            return {
                "status": "gewaehlt",
                "quelle": quelle,
                "aufgabe": aufgabe,
                "rolle": rolle,
                "groesse": groesse,
                "modell_id": f"tet_{groesse}",
                "pfad": pfad.as_posix(),
                "hinweis": "",
            }
    hinweis = (
        f"Kein Checkpoint vorhanden (gesucht: {', '.join(reihenfolge)}). "
        "Die bibliotheksfreien Engine-Wege bleiben aktiv."
    )
    return {
        "status": "nicht_vorhanden",
        "quelle": quelle,
        "aufgabe": aufgabe,
        "rolle": rolle,
        "groesse": None,
        "pfad": None,
        "hinweis": hinweis,
    }


def geraete_status() -> dict:
    """Gerätestatus: GPU-Erkennung, torch-Variante und verständlicher CPU-Fallback."""
    status = {
        "torch": False,
        "torch_version": None,
        "cuda_build": None,
        "cuda_verfuegbar": False,
        "geraet": "cpu",
        "gpu_name": None,
        "hinweis": "",
    }
    try:
        import torch  # lokal, damit Modelle auch ohne torch verwaltet werden können
    except Exception:
        status["hinweis"] = "PyTorch ist nicht installiert; TET nutzt die reinen Python-Engine."
        return status
    status["torch"] = True
    status["torch_version"] = getattr(torch, "__version__", None)
    status["cuda_build"] = getattr(torch.version, "cuda", None)
    try:
        status["cuda_verfuegbar"] = bool(torch.cuda.is_available())
    except Exception:
        status["cuda_verfuegbar"] = False
    if status["cuda_verfuegbar"]:
        try:
            status["gpu_name"] = torch.cuda.get_device_name(0)
        except Exception:
            status["gpu_name"] = None
        status["geraet"] = "cuda"
        status["hinweis"] = "CUDA ist verfügbar; TET bevorzugt die GPU."
        return status

    gpu_name = _gpu_ohne_torch()
    if gpu_name:
        status["gpu_name"] = gpu_name
        status["hinweis"] = (
            f"GPU '{gpu_name}' erkannt, aber diese torch-Installation ist ohne CUDA gebaut: "
            "aktiv läuft TET auf der CPU (bevorzugter Fallback). Vorschlag – nur nach "
            "ausdrücklicher Freigabe installieren und danach erst messen: cuda-fähige "
            "torch-Variante verwenden."
        )
    else:
        status["hinweis"] = "Keine GPU sichtbar; CPU-Betrieb ist der korrekte Zustand."
    return status


def _gpu_ohne_torch() -> str | None:
    """Fragt die GPU nur lesend über nvidia-smi ab (keine Installation, keine Änderung)."""
    if not shutil.which("nvidia-smi"):
        return None
    try:
        aufruf = subprocess.run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if aufruf.returncode != 0:
        return None
    zeilen = (aufruf.stdout or "").strip().splitlines()
    return zeilen[0].strip() if zeilen else None


def letzte_eval_messung() -> dict | None:
    """Liefert die jüngste lokale Eval-Messung aus eval/laeufe (nur Lesen)."""
    if not EVAL_LAUF_VERZEICHNIS.is_dir():
        return None
    laeufe = sorted(EVAL_LAUF_VERZEICHNIS.glob("*_v*.json"))
    if not laeufe:
        return None
    letzter = laeufe[-1]
    try:
        daten = json.loads(letzter.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    metriken = daten.get("metriken", {})
    val = metriken.get("validierungs_verlust") or {}
    return {
        "datei": letzter.as_posix(),
        "zeitstempel": daten.get("zeitstempel"),
        "trefferquote_prozent": metriken.get("trefferquote_prozent"),
        "validierungs_verlust": val.get("validierungs_verlust"),
        "perplexity": val.get("perplexity"),
        "modell_datei": val.get("modell_datei"),
    }


def installiere_modell(quelldatei: str, zielname: str | None = None) -> str:
    """Kopiert ein lokales Modell nach engine_modelle – niemals überschreibend.

    Wird nur nach vorheriger Bestätigung durch die aufrufende Stelle (tet_core)
    erreicht. Es gibt keinen automatischen Download; Quelle und Ziel müssen
    innerhalb des Projektordners liegen.
    """
    quelle = Path(quelldatei)
    try:
        quelle_aufloesung = quelle.resolve(strict=True)
    except OSError:
        return f"Modell-Quelldatei nicht gefunden: {quelldatei}"
    projekt = Path.cwd().resolve()
    try:
        quelle_aufloesung.relative_to(projekt)
    except ValueError:
        return "Nur Modellquellen innerhalb des Projektordners sind zugelassen."
    if not quelle_aufloesung.is_file() or quelle_aufloesung.suffix.casefold() not in {".pt", ".json"}:
        return "Eine Modellquelle muss eine .pt- oder .json-Datei sein."

    name = zielname or quelle_aufloesung.name
    if not re.fullmatch(r"[A-Za-z0-9_.\-]+", name):
        return "Der Zielname darf nur Buchstaben, Ziffern, Punkt, Unterstrich und Bindestrich enthalten."
    ziel = MODELL_VERZEICHNIS / name
    if ziel.exists():
        return f"Originalgewicht '{name}' existiert bereits und wird nicht überschrieben."
    try:
        MODELL_VERZEICHNIS.mkdir(parents=True, exist_ok=True)
        shutil.copy2(quelle_aufloesung, ziel)
    except OSError as error:
        return f"Modell-Installation fehlgeschlagen: {error}"
    groesse = ziel.stat().st_size
    return f"Modell installiert: {name} ({groesse} Bytes) nach {ziel.as_posix()}. Original blieb unverändert."


def inventar_text() -> str:
    """Zeilen für die Modell-Inventarliste."""
    zeilen = []
    for eintrag in inventar():
        status = "vorhanden" if eintrag.vorhanden else "fehlt"
        detail = (
            eintrag.beschreibung
            if eintrag.art == "qwen" or not eintrag.vorhanden
            else f"{eintrag.bytes} Bytes"
        )
        zeilen.append(f"- {eintrag.name} [{eintrag.art}] {status}: {detail}")
    return "\n".join(zeilen)


def status_text(aufgabe: str = "standard") -> str:
    """Ausgabetext für '/modell status'."""
    auswahl = waehle_modell(aufgabe)
    geraete = geraete_status()
    override = lese_override()
    zeilen = []

    if auswahl["status"] == "gewaehlt":
        ziel_text = auswahl["pfad"] if auswahl["quelle"] == "automatisch" else auswahl["groesse"]
        zeilen.append(
            f"Modellauswahl: {auswahl['groesse']} ({auswahl['quelle']}, Aufgabe: {aufgabe})"
        )
        zeilen.append(f"Ziel: {ziel_text}")
    else:
        zeilen.append(f"Modellauswahl: keine ({auswahl['status']}) – {auswahl['hinweis']}")
    zeilen.append(f"Manuelle Überschreibung: {override or 'keine'}")
    zeilen.append(f"Rollenprofil: {auswahl['rolle']} – {ROLLEN[auswahl['rolle']]['beschreibung']}")

    if geraete["torch"]:
        zeilen.append(
            f"Gerät: {geraete['geraet'].upper()} (torch {geraete['torch_version']}, "
            f"CUDA-Build: {geraete['cuda_build'] or 'nein'})"
        )
    else:
        zeilen.append("Gerät: CPU (reine Python-Engine, torch nicht installiert)")
    if geraete["gpu_name"]:
        zeilen.append(f"GPU: {geraete['gpu_name']}")
    if geraete["hinweis"]:
        zeilen.append(f"Hinweis: {geraete['hinweis']}")

    messung = letzte_eval_messung()
    if messung:
        zeilen.append(
            f"Letzter Eval-Lauf: {messung['zeitstempel']} – Trefferquote "
            f"{messung['trefferquote_prozent']}%, Val-Loss {messung['validierungs_verlust']} "
            f"({messung['datei']})"
        )
    else:
        zeilen.append("Letzter Eval-Lauf: keine lokale Messung vorhanden.")

    vorhanden = [g for g in GROESSEN if (MODELL_VERZEICHNIS / f"tet_{g}.pt").is_file()]
    zeilen.append(f"Vorhandene Checkpoints: {', '.join(vorhanden) or 'keine'}")
    if _qwen_vorhanden(_qwen_model_pfad()):
        zeilen.append(f"Vorhandenes lokales Modell: {QWEN_NAME}")
    zeilen.append("Rollenprofile (ohne eigene Datei): " + ", ".join(ROLLEN))
    return "\n".join(zeilen)



