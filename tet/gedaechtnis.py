"""Automatisches Fakten- und Langzeitgedächtnis für die lokale KI.

Erkennt automatisch Fakten über den Benutzer (Name, Vorlieben, Wohnort, Interessen, Notizen)
aus dem normalen Chatverlauf und speichert sie transparent in gedaechtnis.json ab.
Beantwortet Fragen wie 'Wer bin ich?' oder 'Was weißt du über mich?' direkt aus dem Gedächtnis.
"""

import json
import re
import time
from pathlib import Path
from runtime_paths import user_data_path

GEDAECHTNIS_DATEI = user_data_path("gedaechtnis.json")


def standard_gedaechtnis() -> dict:
    return {
        "profil": {
            "name": None,
            "interessen": [],
            "eigenschaften": [],
        },
        "fakten": [],
        "notizen": [],
    }


def _normalisiere_notiz(value):
    if isinstance(value, dict):
        text = value.get("text")
        if text is None:
            text = value.get("fakt")
        if not isinstance(text, str):
            text = str(text)
        return {"text": text.strip(), "zeit": value.get("zeit") or ""}
    if isinstance(value, str):
        return {"text": value.strip(), "zeit": ""}
    return {"text": str(value), "zeit": ""}


def _normalisiere_gedaechtnis(daten: dict) -> dict:
    """Normiert ältere oder inkonsistente Speicherformate auf das aktuelle Schema."""
    basis = standard_gedaechtnis()
    if not isinstance(daten, dict):
        return basis

    profil = daten.get("profil", {})
    if isinstance(profil, dict):
        basis["profil"]["name"] = profil.get("name")
        interessen = profil.get("interessen", [])
        basis["profil"]["interessen"] = interessen if isinstance(interessen, list) else []
        eigenschaften = profil.get("eigenschaften", [])
        basis["profil"]["eigenschaften"] = eigenschaften if isinstance(eigenschaften, list) else []
        if "wohnort" in profil:
            basis["profil"]["wohnort"] = profil.get("wohnort")

    fakten = daten.get("fakten", [])
    if isinstance(fakten, list):
        for item in fakten:
            if isinstance(item, dict):
                basis["fakten"].append({
                    "kategorie": item.get("kategorie", "allg"),
                    "fakt": item.get("fakt") or item.get("text") or str(item),
                    "zeit": item.get("zeit") or "",
                })
            elif item is not None:
                basis["fakten"].append({"kategorie": "allg", "fakt": str(item), "zeit": ""})

    notizen = daten.get("notizen", [])
    if isinstance(notizen, list):
        for n in notizen:
            basis["notizen"].append(_normalisiere_notiz(n))

    return basis


def lade_gedaechtnis() -> dict:
    if not GEDAECHTNIS_DATEI.is_file():
        daten = standard_gedaechtnis()
        speichere_gedaechtnis(daten)
        return daten
    try:
        daten = json.loads(GEDAECHTNIS_DATEI.read_text(encoding="utf-8"))
        normalisiert = _normalisiere_gedaechtnis(daten)
        if normalisiert != daten:
            speichere_gedaechtnis(normalisiert)
        return normalisiert
    except Exception:
        return standard_gedaechtnis()


def speichere_gedaechtnis(daten: dict):
    GEDAECHTNIS_DATEI.write_text(json.dumps(daten, ensure_ascii=False, indent=2), encoding="utf-8")


GEHEIMNIS_MUSTER = re.compile(
    r"(?i)(?:"
    r"\b(?:passwort|password|kennwort|api[_ -]?key|access[_ -]?token|auth[_ -]?token|secret|token|geheimnis)\b\s*[:=]\s*\S"
    r"|\b(?:mein|dein|sein|ihr|das)\s+(?:passwort|password|kennwort)\b\s+(?:ist|lautet)\s+\S"
    r"|\bbearer\s+[A-Za-z0-9._~+/=-]{8,}"
    r")"
)


def enthaelt_geheimnis(text: str) -> bool:
    """Erkennt Passwörter, API-Schlüssel und ähnliche Geheimnisse in einer Nachricht."""
    return bool(GEHEIMNIS_MUSTER.search(text or ""))


def lerne_aus_nachricht(nachricht: str) -> list[str]:
    """Prüft eine Nutzernachricht auf persönliche Fakten und speichert sie automatisch.

    Nachrichten mit Geheimnissen (Passwörter, API-Schlüssel) werden gar nicht
    erst aufgenommen – sie erscheinen auch nicht in der Rückgabeliste.
    """
    daten = lade_gedaechtnis()
    text = nachricht.strip()
    if enthaelt_geheimnis(text):
        return []
    neu_gelernt = []
    jetzt = time.strftime("%d.%m.%Y %H:%M")

    # 1. Name erkennen ("Ich heiße Anna", "Mein Name ist Max")
    name_match = re.search(r"\b(?:ich heiße|mein name ist)\s+([A-ZÄÖÜa-zäöüß]+)\b", text, re.IGNORECASE)
    if name_match:
        name = name_match.group(1).capitalize()
        if daten["profil"].get("name") != name:
            daten["profil"]["name"] = name
            fakt_text = f"Der Benutzer heißt {name}."
            if not any(f.get("fakt") == fakt_text for f in daten["fakten"]):
                daten["fakten"].append({"kategorie": "name", "fakt": fakt_text, "zeit": jetzt})
            neu_gelernt.append(f"Name gemerkt: {name}")

    # 2. "Ich mag ...", "Ich liebe ...", "Ich programmiere gerne in ..."
    vorliebe_match = re.search(r"\bich (?:mag|liebe|programmiere gerne in|interessiere mich für)\s+([^.,;!?\n]+)", text, re.IGNORECASE)
    if vorliebe_match:
        ding = vorliebe_match.group(1).strip()
        fakt_text = f"Der Benutzer mag {ding}."
        if not any(f.get("fakt") == fakt_text for f in daten["fakten"]):
            daten["fakten"].append({"kategorie": "vorliebe", "fakt": fakt_text, "zeit": jetzt})
            if ding not in daten["profil"]["interessen"]:
                daten["profil"]["interessen"].append(ding)
            neu_gelernt.append(f"Interesse gemerkt: {ding}")

    # 3. "Ich wohne in ...", "wohne in ...", "Ich lebe in ..."
    ort_match = re.search(r"\b(?:ich\s+)?(?:wohne|lebe)\s+(?:in|im)\s+([A-ZÄÖÜa-zäöüß\s-]+?)(?:[.,;!?]|$)", text, re.IGNORECASE)
    if ort_match:
        ort = ort_match.group(1).strip()
        fakt_text = f"Der Benutzer wohnt in {ort}."
        if not any(f.get("fakt") == fakt_text for f in daten["fakten"]):
            daten["fakten"].append({"kategorie": "wohnort", "fakt": fakt_text, "zeit": jetzt})
            daten["profil"]["wohnort"] = ort
            neu_gelernt.append(f"Wohnort gemerkt: {ort}")

    # 4. Explizite Notiz: "Merke dir: ...", "Erinnere dich: ..."
    notiz_match = re.search(r"\b(?:merke dir|erinnere dich daran|notiere dir|vergiss nicht)(?:,|:)?\s+(?:dass\s+)?(.+)", text, re.IGNORECASE)
    if notiz_match:
        notiz = notiz_match.group(1).strip().rstrip(".!?")
        fakt_text = f"Notiz: {notiz}"
        if not any(n.get("text") == notiz for n in daten["notizen"]):
            daten["notizen"].append({"text": notiz, "zeit": jetzt})
            daten["fakten"].append({"kategorie": "notiz", "fakt": fakt_text, "zeit": jetzt})
            neu_gelernt.append(f"Notiz gespeichert: {notiz}")

    if neu_gelernt:
        speichere_gedaechtnis(daten)
        try:
            from tools.vektor_gedaechtnis import invalidate_vektor_gedaechtnis
            invalidate_vektor_gedaechtnis()
        except Exception:
            pass

    return neu_gelernt


def beantworte_profil_frage(frage: str) -> str | None:
    """Prüft, ob die Frage sich auf das persönliche Gedächtnis bezieht."""
    f = frage.lower().strip()
    daten = lade_gedaechtnis()
    name = daten.get("profil", {}).get("name")
    fakten = daten.get("fakten", [])

    if any(q in f for q in ["wer bin ich", "wie heiße ich", "wie ist mein name", "kennst du meinen namen"]):
        if name:
            return f"Du heißt {name}."
        return "Deinen Namen kenne ich leider noch nicht. Sag mir einfach: 'Ich heiße [Dein Name]'!"

    if any(q in f for q in ["was weißt du über mich", "was weißt du von mir", "was hast du über mich gespeichert", "welche fakten kennst du über mich"]):
        if not fakten and not name:
            return "Ich habe bisher noch keine persönlichen Fakten über dich gespeichert. Sag mir gerne etwas über dich (z. B. 'Ich mag Python' oder 'Ich wohne in Berlin')!"
        ant = []
        if name:
            ant.append(f"• Name: {name}")
        for item in fakten:
            fakt = item.get("fakt", "") if isinstance(item, dict) else str(item)
            if name and f"Der Benutzer heißt {name}" in fakt:
                continue
            ant.append(f"• {fakt}")
        return "Das habe ich über dich in meinem lokalen Gedächtnis gespeichert:\n" + "\n".join(ant)

    if any(q in f for q in ["was mag ich", "was sind meine interessen", "was gefällt mir"]):
        interessen = daten.get("profil", {}).get("interessen", [])
        if interessen:
            return f"Du magst: {', '.join(interessen)}."
        return "Ich weiß noch nicht, was du gerne magst. Schreib mir einfach: 'Ich mag [Thema]'!"

    return None


def profil_zusammenfassung_text() -> str:
    """Erzeugt eine formatierte Übersicht für den GUI-Profil-Dialog."""
    daten = lade_gedaechtnis()
    profil = daten.get("profil", {})
    fakten = daten.get("fakten", [])
    notizen = daten.get("notizen", [])

    zeilen = [
        "BENUTZER-GEDAECHTNIS (gedaechtnis.json)",
        "--------------------------------------------------",
        f"Name:        {profil.get('name') or '(noch nicht bekannt)'}",
        f"Wohnort:     {profil.get('wohnort') or '(noch nicht bekannt)'}",
        f"Interessen:  {', '.join(profil.get('interessen', [])) or '(keine)'}",
        "",
        "Gespeicherte Fakten:",
    ]
    if not fakten:
        zeilen.append("  (Noch keine Fakten gelernt)")
    else:
        for idx, f in enumerate(fakten, 1):
            if isinstance(f, dict):
                text = f.get("fakt", "")
                kategorie = f.get("kategorie", "allg")
                zeit = f.get("zeit", "")
            else:
                text = str(f)
                kategorie = "allg"
                zeit = ""
            zeilen.append(f"  {idx}. [{kategorie}] {text} ({zeit})")

    if notizen:
        zeilen.append("\nNotizen:")
        for idx, n in enumerate(notizen, 1):
            if isinstance(n, dict):
                text = n.get("text", "")
                zeit = n.get("zeit", "")
            else:
                text = str(n)
                zeit = ""
            zeilen.append(f"  {idx}. {text} ({zeit})")

    return "\n".join(zeilen)


if __name__ == "__main__":
    test_nachrichten = [
        "Hallo, ich heiße Anna und wohne in Berlin.",
        "Ich programmiere gerne in Python und mag neuronale Netze.",
        "Merke dir: Mein Lieblingstier ist der Falke.",
    ]
    for msg in test_nachrichten:
        gelernt = lerne_aus_nachricht(msg)
        print(f"Nachricht: '{msg}' -> Gelernt: {gelernt}")

    print("\n" + profil_zusammenfassung_text())
    print("\nFrage: Wer bin ich? ->", beantworte_profil_frage("Wer bin ich?"))
    print("Frage: Was weißt du über mich? ->", beantworte_profil_frage("Was weißt du über mich?"))
