"""Dynamische Lernregeln, Feedback und Fehlerprotokolle für TET (M4).

Alles lokal und nachvollziehbar in JSON-Dateien. Diese Module verändern
niemals Modellgewichte; sie speichern ausschließlich Nutzerfeedback,
Fehlermeldungen und hinterlegte Anweisungen. Sensible Wörter werden vor
der Protokollierung maskiert.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any
from runtime_paths import user_data_path

REGEL_DATEI = user_data_path("config", "learned_rules.json")
FEEDBACK_DATEI = user_data_path("daten", "feedback.jsonl")
FEHLER_DATEI = user_data_path("daten", "fehlerprotokoll.jsonl")

_FEEDBACK_ARTEN = {"gut", "schlecht"}


def _maskieren(text: Any) -> str:
    """Maskiert Passwörter und API-Schlüssel, bevor etwas gespeichert wird."""
    wert = str(text or "")
    return re.sub(
        r"(?i)(\b(?:passwort|password|kennwort|api[_ -]?key|token|secret)\b[\"']?\s*[:=]\s*[\"']?)([^\"'\s,}]+)",
        r"\1[maskiert]",
        wert,
    )


def _lese_json(datei: Path, ersatz):
    if not datei.is_file():
        return ersatz
    try:
        return json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ersatz


def _schreibe_json(datei: Path, daten) -> None:
    datei.parent.mkdir(parents=True, exist_ok=True)
    temporaer = datei.with_name(f".{datei.name}.tmp")
    temporaer.write_text(json.dumps(daten, ensure_ascii=False, indent=2), encoding="utf-8")
    temporaer.replace(datei)


def lade_regeln() -> list[dict]:
    """Lädt die hinterlegten Lernregeln (immer lokal, nie aus dem Netz)."""
    daten = _lese_json(REGEL_DATEI, [])
    if not isinstance(daten, list):
        return []
    return [
        eintrag for eintrag in daten
        if isinstance(eintrag, dict) and eintrag.get("id") and eintrag.get("text")
    ]


def lerne_regel(text: str) -> dict:
    """Speichert eine neue Lernregel und gibt sie zurück."""
    bereinigt = str(text or "").strip()
    if not bereinigt:
        raise ValueError("Die Lernregel darf nicht leer sein.")
    regeln = lade_regeln()
    eintrag = {
        "id": f"r{time.time_ns()}",
        "text": _maskieren(bereinigt),
        "zeit": time.strftime("%d.%m.%Y %H:%M"),
    }
    regeln.append(eintrag)
    _schreibe_json(REGEL_DATEI, regeln)
    return eintrag


def entferne_regel(regel_id: str) -> dict | None:
    """Entfernt eine Lernregel anhand ihrer ID; gibt den entfernten Eintrag zurück."""
    regeln = lade_regeln()
    verbleibend = [regel for regel in regeln if regel.get("id") != regel_id]
    if len(verbleibend) == len(regeln):
        return None
    entfernt = next(regel for regel in regeln if regel.get("id") == regel_id)
    _schreibe_json(REGEL_DATEI, verbleibend)
    return entfernt


def regeln_als_text() -> str:
    """Ausgabetext für '/regel'."""
    regeln = lade_regeln()
    if not regeln:
        return (
            "Keine Lernregeln hinterlegt. "
            "Verwendung: /regel hinzufügen <text>, /regel liste, /regel entfernen <id>"
        )
    zeilen = [f"{regel['id']}: {regel['text']} ({regel.get('zeit', '')})" for regel in regeln]
    return "Hinterlegte Lernregeln:\n" + "\n".join(zeilen)


def _anhaengen(datei: Path, eintrag: dict) -> None:
    datei.parent.mkdir(parents=True, exist_ok=True)
    with datei.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(eintrag, ensure_ascii=False) + "\n")


def protokolliere_feedback(art: str, ausschnitt: str) -> dict:
    """Speichert eine Feedback-Bewertung der letzten Antwort (maskiert, lokal)."""
    if art not in _FEEDBACK_ARTEN:
        raise ValueError(f"Feedback-Art muss 'gut' oder 'schlecht' sein: {art}")
    eintrag = {
        "art": art,
        "ausschnitt": _maskieren(str(ausschnitt or ""))[:300],
        "zeit": time.strftime("%d.%m.%Y %H:%M:%S"),
    }
    _anhaengen(FEEDBACK_DATEI, eintrag)
    return eintrag


def protokolliere_fehler(quelle: str, meldung: str) -> dict:
    """Speichert eine Fehlermeldung lokal und maskiert (ohne Gewichtsänderung)."""
    eintrag = {
        "quelle": str(quelle or "unbekannt"),
        "meldung": _maskieren(str(meldung or ""))[:1000],
        "zeit": time.strftime("%d.%m.%Y %H:%M:%S"),
    }
    _anhaengen(FEHLER_DATEI, eintrag)
    return eintrag


def _lese_zeilen(datei: Path) -> list[dict]:
    if not datei.is_file():
        return []
    eintraege = []
    for zeile in datei.read_text(encoding="utf-8").splitlines():
        if not zeile.strip():
            continue
        try:
            wert = json.loads(zeile)
        except ValueError:
            continue
        if isinstance(wert, dict):
            eintraege.append(wert)
    return eintraege


def feedback_status() -> dict:
    """Auswertung von Feedback- und Fehlerprotokoll (nur lesend)."""
    feedback = _lese_zeilen(FEEDBACK_DATEI)
    fehler = _lese_zeilen(FEHLER_DATEI)
    return {
        "gut": sum(1 for eintrag in feedback if eintrag.get("art") == "gut"),
        "schlecht": sum(1 for eintrag in feedback if eintrag.get("art") == "schlecht"),
        "fehler": len(fehler),
        "letztes_feedback": feedback[-5:][::-1],
        "letzte_fehler": fehler[-5:][::-1],
    }


def feedback_status_text() -> str:
    """Ausgabetext für '/bewertung status'."""
    status = feedback_status()
    zeilen = [
        f"Feedback: {status['gut']} positiv, {status['schlecht']} negativ "
        f"({status['gut'] + status['schlecht']} gesamt).",
        f"Protokollierte Fehler: {status['fehler']}.",
    ]
    if status["letztes_feedback"]:
        zeilen.append("Letztes Feedback:")
        for eintrag in status["letztes_feedback"]:
            zeilen.append(f"- {eintrag.get('zeit')}: {eintrag.get('art')}")
    if status["letzte_fehler"]:
        zeilen.append("Letzte Fehler:")
        for eintrag in status["letzte_fehler"]:
            zeilen.append(f"- {eintrag.get('zeit')} [{eintrag.get('quelle')}] {eintrag.get('meldung')}")
    zeilen.append("Bewertungen ändern keine Modellgewichte; sie bleiben lokale Protokolle.")
    return "\n".join(zeilen)

