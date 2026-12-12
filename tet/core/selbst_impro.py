"""
Selbst-Verbesserung: Lokale Analyse von Feedback und Fehlern.

Schließt den Feedback-Loop: Bewertungen (gut/schlecht) und Fehlerprotokolle
werden analysiert, Muster erkannt und konkrete Verbesserungsvorschlaege
(Lernregeln) generiert. Die Vorschlaege werden nicht automatisch angewendet
- der Nutzer entscheidet. Keine Modellgewichte werden veraendert.
"""

from __future__ import annotations

# Stopwoerter fuer die Stichwort-Extraktion (kleingeschrieben)
STOPWOERTER = {
    "der","die","das","den","dem","des","ein","eine","einer","eines","einem","einen",
    "und","oder","aber","denn","doch","sondern","weil","dass","wenn","als","also","damit",
    "in","an","auf","fuer","mit","von","zu","bei","nach","aus","um","durch","gegen","ohne",
    "unter","vor","zwischen","ueber","gegen","nicht","auch","noch","schon","nur","sehr",
    "mal","ja","nein","so","dann","jetzt","hast","habe","habt","haben","hat","war","waren",
    "wird","werden","wurden","sind","ist","sagen","sage","zeigen","zeige","geben","gebe",
    "kann","kannst","konnte","koennen","kennt","soll","sollst","sollen","muss","musst",
    "muessen","will","willst","wollen","ist","sind","wir","ihr","euch","sich",
}

def _lies_zeilen(pfad: Path) -> list[dict[str, Any]]:
    """Liest eine JSONL-Datei und gibt eine Liste von Dictionaries zurueck."""
    if not pfad.is_file():
        return []
    eintraege: list[dict[str, Any]] = []
    try:
        zeilen = pfad.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    for zeile in zeilen:
        if not zeile.strip():
            continue
        try:
            wert = json.loads(zeile)
        except (ValueError, TypeError):
            continue
        if isinstance(wert, dict):
            eintraege.append(wert)
    return eintraege



def analysiere_feedback() -> dict[str, Any]:
    """Analysiert Feedback- und Fehlerstatistiken. Gibt ein Analyse-Dict zurueck."""
    feedback = _lies_zeilen(lernregeln.FEEDBACK_DATEI)
    fehler = _lies_zeilen(lernregeln.FEHLER_DATEI)

    positiv = sum(1 for e in feedback if e.get("art") == "gut")
    negativ = sum(1 for e in feedback if e.get("art") == "schlecht")

    # Stichwoerter aus negativen Eintragen
    negative_keywords: dict[str, int] = {}
    for e in feedback:
        if e.get("art") == "schlecht":
            text = e.get("ausschnitt", "") or ""
            for w in _stichwoerter(text):
                negative_keywords[w] = negative_keywords.get(w, 0) + 1

    # Fehler nach Quelle gruppieren
    fehler_nach_quelle: dict[str, int] = {}
    for e in fehler:
        quelle = str(e.get("quelle", "unbekannt"))
        fehler_nach_quelle[quelle] = fehler_nach_quelle.get(quelle, 0) + 1

    # Trends
    trends: list[str] = []
    if negativ == 0:
        trends.append("Kein negatives Feedback vorhanden - KI antwortet stabil.")
    elif negativ > 0 and negativ >= positiv:
        trends.append(f"Negative Meldungen ({negativ}) ueberwiegen positive ({positiv}).")
    if fehler:
        haeufigste_quelle = max(fehler_nach_quelle, key=fehler_nach_quelle.get)

    return {
        "positiv": positiv,
        "negativ": negativ,
        "gesamt": len(feedback),
        "fehler": len(fehler),
        "negativ_wort_haeltnisse": dict(
            sorted(negative_keywords.items(), key=lambda kv: -kv[1])[:10]
        ),
        "fehler_nach_quelle": fehler_nach_quelle,
        "trends": trends,
    }

def generiere_vorschlaege() -> list[dict[str, Any]]:
    """Generiert Verbesserungsvorschlaege aus der Feedbackanalyse."""
    analysen = analysiere_feedback()
    vorschlaege: list[dict[str, Any]] = []

    # Vorschlag aus wiederkehrenden negativen Stichwoertern
    for wort, anzahl in analysen.get("negativ_wort_haeltnisse", {}).items():
        if anzahl >= MIN_NEGATIVE_FUER_VORSCHLAG:
            vorschlag = {
                "id": f"v{time.time_ns()}",
                "typ": "regel",
                "prioritaet": "mittel",
                "thema": wort,
                "text": f"Wiederholte negative Meldungen zu '{wort}' ({anzahl}x)",
                "vorschlag": f"Beachte '{wort}' genauer - {anzahl} Nutzer waren unzufrieden. Pruefe Fakten bevor geantwortet.",
                "status": "offen",
                "zeit": time.strftime("%Y-%m-%d %H:%M:%S"),
                "analyse": analysen,
            }
            vorschlaege.append(vorschlag)

    # Vorschlag aus wiederkehrenden Faellen
    for quelle, anzahl in analysen.get("fehler_nach_quelle", {}).items():
        if anzahl >= MIN_NEGATIVE_FUER_VORSCHLAG:
            vorschlag = {
                "id": f"v{time.time_ns()}_{quelle}",
                "typ": "regel",
                "prioritaet": "hoch",
                "thema": quelle,
                "text": f"Wiederkehrender Fehler in '{quelle}' ({anzahl}x protokolliert)",
                "vorschlag": f"Pruefe {quelle}-Operationen vor Ausfuehrung und handle defensiver.",
                "status": "offen",
                "zeit": time.strftime("%Y-%m-%d %H:%M:%S"),
                "analyse": analysen,
            }
            vorschlaege.append(vorschlag)

    return vorschlaege
def vorschlaege_laden() -> list[dict[str, Any]]:
    """Laedt alle gespeicherten Vorschlaege aus der Datei."""
    return _lies_zeilen(VORSCHLAG_DATEI)


def vorschlag_speichern(vorschlag: dict[str, Any]) -> None:
    """Speichert einen Vorschlag als JSON-Log-Eintrag."""
    VORSCHLAG_DATEI.parent.mkdir(parents=True, exist_ok=True)
    with VORSCHLAG_DATEI.open("a", encoding="utf-8") as f:
        f.write(json.dumps(vorschlag, ensure_ascii=False) + "\n")


def vorschlaege_persistieren(vorschlaege: list[dict[str, Any]]) -> None:
    """Ersetzt alle Vorschlaege in der Datei durch die neue Liste."""
    VORSCHLAG_DATEI.parent.mkdir(parents=True, exist_ok=True)
    with VORSCHLAG_DATEI.open("w", encoding="utf-8") as f:
        for v in vorschlaege:
            f.write(json.dumps(v, ensure_ascii=False) + "\n")


def vorschlag_anwenden(vorschlag_id: str) -> str:
    """Wendet einen Vorschlag an - konvertiert Regelvorschlaege zu Lernregeln."""
    vorschlaege = vorschlaege_laden()
    for v in vorschlaege:
        if v.get("id") == vorschlag_id:
            if v.get("status") != "offen":
                return f"Vorschlag '{vorschlag_id}' ist bereits '{v.get('status')}'."
            
            if v.get("typ") == "regel":
                import lernregeln as _lr
                eintrag = _lr.lerne_regel(v["vorschlag"])
                v["status"] = "uebernommen"
                v["regel_id"] = eintrag["id"]
                vorschlaege_persistieren(vorschlaege)
                return f"Lernregel uebernommen: {eintrag['id']} - {eintrag['text']}"
            
            return f"Vorschlag-Typ '{v.get('typ')}' wird nicht unterstuetzt."
    
    return f"Kein Vorschlag mit ID '{vorschlag_id}' gefunden."


def vorschlag_verwerfen(vorschlag_id: str) -> str:
    """Markiert einen Vorschlag als verworfen."""
    vorschlaege = vorschlaege_laden()
    for v in vorschlaege:
        if v.get("id") == vorschlag_id:
            v["status"] = "verworfen"
            vorschlaege_persistieren(vorschlaege)
            return f"Vorschlag '{vorschlag_id}' verworfen."
    return f"Kein Vorschlag mit ID '{vorschlag_id}' gefunden."

def _stichwoerter(text: str) -> set[str]:
    """Extrahiert relevante Stichwoerter - Filtert Stopwoerter."""
    if not text:
        return set()
    worte = re.findall(r"[a-zA-ZäöüÄÖÜß]+", str(text).lower())
    return {w for w in worte if len(w) > 3 and w not in STOPWOERTER}


import json
import re
import time
from pathlib import Path
from typing import Any

from core import lernregeln
from runtime_paths import user_data_path

# Datei fuer offene Verbesserungsvorschlaege
VORSCHLAG_DATEI = user_data_path("daten", "selbstverbesserung.jsonl")

# Mindestanzahl negativer Meldungen fuer einen Vorschlag
MIN_NEGATIVE_FUER_VORSCHLAG = 2
