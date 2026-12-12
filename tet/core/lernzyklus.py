"""Kontrollierter lokaler Lernzyklus für TET.

Der erste Meilenstein sammelt bestätigte Korrekturbeispiele und wertet Feedback
nur lesend aus. Er verändert weder Modellgewichte noch Trainingskorpora automatisch.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any
from runtime_paths import user_data_path

FEEDBACK_DATEI = user_data_path("daten", "feedback.jsonl")
BEISPIELE_DATEI = user_data_path("daten", "lernbeispiele.jsonl")
EXPORT_DATEI = user_data_path("daten", "lernexport_m6_2.jsonl")

_GEHEIMNIS = re.compile(
    r"(?i)(\b(?:passwort|password|kennwort|api[_ -]?key|token|secret)\b[\"']?\s*[:=]\s*[\"']?)([^\"'\s,}]+)"
)


def _maskiere(text: Any) -> str:
    """Maskiert einfache, explizit beschriftete Geheimnisse vor dem Speichern."""
    return _GEHEIMNIS.sub(r"\1[maskiert]", str(text or "")).strip()


def _lese_jsonl(pfad: Path) -> list[dict[str, Any]]:
    if not pfad.is_file():
        return []
    ergebnis: list[dict[str, Any]] = []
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
            ergebnis.append(wert)
    return ergebnis


def speichere_korrektur(fehler: str, korrektur: str) -> dict[str, Any]:
    """Speichert ein vom Menschen bestätigtes Korrekturbeispiel für spätere Prüfung."""
    fehler = _maskiere(fehler)[:2000]
    korrektur = _maskiere(korrektur)[:2000]
    if not fehler or not korrektur:
        raise ValueError("Fehler und Korrektur müssen beide ausgefüllt sein.")
    if fehler.casefold() == korrektur.casefold():
        raise ValueError("Fehler und Korrektur sind identisch; bitte eine echte Korrektur angeben.")
    bestehende = _lese_jsonl(BEISPIELE_DATEI)
    fehler_key = _normalisiere(fehler)
    korrektur_key = _normalisiere(korrektur)
    for alt in bestehende:
        if _normalisiere(alt.get("fehler", "")) == fehler_key and _normalisiere(alt.get("korrektur", "")) == korrektur_key:
            raise ValueError(f"Dieses Korrekturbeispiel existiert bereits (ID: {alt.get('id', 'unbekannt')}).")
    eintrag = {
        "id": f"lz-{time.time_ns()}",
        "fehler": fehler,
        "korrektur": korrektur,
        "status": "zur_pruefung",
        "quelle": "manuell_bestaetigt",
        "zeit": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    BEISPIELE_DATEI.parent.mkdir(parents=True, exist_ok=True)
    with BEISPIELE_DATEI.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(eintrag, ensure_ascii=False) + "\n")
    return eintrag


def _normalisiere(wert: Any) -> str:
    """Vergleichsschlüssel für Duplikaterkennung ohne Groß-/Kleinschreibung."""
    return " ".join(str(wert or "").split()).casefold()


def _lese_jsonl_streng(pfad: Path) -> list[dict[str, Any]]:
    """Liest eine bearbeitete JSONL-Datei strikt, damit Updates nichts still verlieren."""
    if not pfad.exists():
        return []
    ergebnis: list[dict[str, Any]] = []
    try:
        zeilen = pfad.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        raise ValueError(f"Datei kann nicht gelesen werden: {pfad}: {error}") from error
    for nummer, zeile in enumerate(zeilen, 1):
        if not zeile.strip():
            continue
        try:
            wert = json.loads(zeile)
        except (ValueError, TypeError) as error:
            raise ValueError(f"Ungültiges JSON in {pfad}, Zeile {nummer}; nichts wurde geändert.") from error
        if not isinstance(wert, dict):
            raise ValueError(f"Ungültiger Eintrag in {pfad}, Zeile {nummer}; nichts wurde geändert.")
        ergebnis.append(wert)
    return ergebnis


def _schreibe_jsonl_atomar(pfad: Path, eintraege: list[dict[str, Any]]) -> None:
    """Schreibt Änderungen über eine temporäre Datei und ersetzt erst danach das Original."""
    pfad.parent.mkdir(parents=True, exist_ok=True)
    temp_pfad: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=pfad.parent,
            prefix=f".{pfad.name}.", suffix=".tmp", delete=False,
        ) as handle:
            temp_pfad = Path(handle.name)
            for eintrag in eintraege:
                handle.write(json.dumps(eintrag, ensure_ascii=False) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_pfad, pfad)
    except OSError as error:
        raise ValueError(f"Änderung konnte nicht sicher gespeichert werden: {error}") from error
    finally:
        if temp_pfad is not None and temp_pfad.exists():
            try:
                temp_pfad.unlink()
            except OSError:
                pass


def pruefe_beispiel(beispiel_id: str, freigeben: bool, grund: str = "") -> dict[str, Any]:
    """Setzt ein offenes Beispiel einmalig auf freigegeben oder abgelehnt."""
    zielstatus = "freigegeben" if freigeben else "abgelehnt"
    beispiel_id = str(beispiel_id or "").strip()
    if not beispiel_id:
        raise ValueError("Bitte eine Beispiel-ID angeben.")
    if zielstatus == "abgelehnt":
        grund = _maskiere(grund)[:500]
    eintraege = _lese_jsonl_streng(BEISPIELE_DATEI)
    gefunden = None
    for eintrag in eintraege:
        if str(eintrag.get("id", "")) == beispiel_id:
            gefunden = eintrag
            break
    if gefunden is None:
        raise ValueError(f"Kein Korrekturbeispiel mit ID '{beispiel_id}' gefunden.")
    status = gefunden.get("status", "zur_pruefung")
    if status != "zur_pruefung":
        raise ValueError(f"Beispiel {beispiel_id} ist bereits '{status}' und kann nicht erneut geprüft werden.")
    gefunden["status"] = zielstatus
    gefunden["geprueft_zeit"] = time.strftime("%Y-%m-%d %H:%M:%S")
    if zielstatus == "abgelehnt" and grund:
        gefunden["ablehnungsgrund"] = grund
    _schreibe_jsonl_atomar(BEISPIELE_DATEI, eintraege)
    return gefunden


def pruefuebersicht_text(max_anzahl: int = 20) -> str:
    """Listet offene Beispiele, ohne sie automatisch freizugeben."""
    beispiele = _lese_jsonl(BEISPIELE_DATEI)
    offen = [e for e in beispiele if e.get("status", "zur_pruefung") == "zur_pruefung"]
    if not offen:
        return "Keine Korrekturbeispiele zur Prüfung vorhanden."
    zeilen = [f"Korrekturbeispiele zur Prüfung: {len(offen)} (zeige höchstens {max_anzahl})"]
    for eintrag in offen[:max_anzahl]:
        zeilen.append(
            f"- {eintrag.get('id', 'ohne-id')}: Fehler: {_maskiere(eintrag.get('fehler', ''))[:160]} "
            f"| Korrektur: {_maskiere(eintrag.get('korrektur', ''))[:160]}"
        )
    if len(offen) > max_anzahl:
        zeilen.append("Weitere Beispiele sind vorhanden; Liste zur Übersicht gekürzt.")
    return "\n".join(zeilen)


def exportiere_freigegebene() -> dict[str, Any]:
    """Exportiert nur freigegebene Beispiele in eine neue Datei; überschreibt niemals."""
    beispiele = _lese_jsonl_streng(BEISPIELE_DATEI)
    freigegeben = [e for e in beispiele if e.get("status") == "freigegeben"]
    if not freigegeben:
        raise ValueError("Keine freigegebenen Korrekturbeispiele vorhanden; es wurde nichts exportiert.")
    paare = [(_normalisiere(e.get("fehler", "")), _normalisiere(e.get("korrektur", ""))) for e in freigegeben]
    if len(paare) != len(set(paare)):
        raise ValueError("Freigegebene Beispiele enthalten doppelte Paare; bitte vor dem Export bereinigen.")
    korrekturen_pro_fehler: dict[str, set[str]] = {}
    for fehler_key, korrektur_key in paare:
        if fehler_key and korrektur_key:
            korrekturen_pro_fehler.setdefault(fehler_key, set()).add(korrektur_key)
    if any(len(korrekturen) > 1 for korrekturen in korrekturen_pro_fehler.values()):
        raise ValueError("Freigegebene Beispiele enthalten widersprüchliche Korrekturen; es wurde nichts exportiert.")
    datensaetze = []
    for eintrag in freigegeben:
        fehler = _maskiere(eintrag.get("fehler", ""))[:2000]
        korrektur = _maskiere(eintrag.get("korrektur", ""))[:2000]
        if not fehler or not korrektur:
            continue
        datensaetze.append({
            "id": str(eintrag.get("id", "")),
            "fehler": fehler,
            "korrektur": korrektur,
            "quelle": "m6_2_menschlich_freigegeben",
            "freigegeben_zeit": str(eintrag.get("geprueft_zeit", "")),
        })
    if not datensaetze:
        raise ValueError("Freigegebene Einträge enthalten keine verwendbaren Fehler/Korrektur-Paare.")
    EXPORT_DATEI.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(EXPORT_DATEI, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError as error:
        raise ValueError(f"Exportdatei existiert bereits und wird nicht überschrieben: {EXPORT_DATEI}") from error
    except OSError as error:
        raise ValueError(f"Exportdatei konnte nicht angelegt werden: {error}") from error
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            for datensatz in datensaetze:
                handle.write(json.dumps(datensatz, ensure_ascii=False) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
    except OSError as error:
        try:
            EXPORT_DATEI.unlink(missing_ok=True)
        except OSError:
            pass
        raise ValueError(f"Export konnte nicht vollständig geschrieben werden: {error}") from error
    return {"datei": str(EXPORT_DATEI), "anzahl": len(datensaetze)}



def pruefe_export(pfad: Path | None = None) -> dict[str, Any]:
    """Prüft den Kandidatenexport ausschließlich lesend auf Struktur und Datenqualität."""
    datei = Path(pfad) if pfad is not None else EXPORT_DATEI
    probleme: list[str] = []
    if not datei.is_file():
        return {
            "datei": str(datei),
            "anzahl": 0,
            "gueltig": False,
            "probleme": ["Exportdatei wurde nicht gefunden."],
        }
    try:
        zeilen = datei.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as error:
        return {
            "datei": str(datei),
            "anzahl": 0,
            "gueltig": False,
            "probleme": [f"Datei kann nicht gelesen werden: {error}"],
        }

    datensaetze: list[tuple[int, dict[str, Any]]] = []
    pflichtfelder = ("id", "fehler", "korrektur", "quelle", "freigegeben_zeit")
    for nummer, zeile in enumerate(zeilen, 1):
        if not zeile.strip():
            probleme.append(f"Zeile {nummer}: leere Zeile ist kein gültiger JSONL-Datensatz.")
            continue
        try:
            wert = json.loads(zeile)
        except (ValueError, TypeError) as error:
            probleme.append(f"Zeile {nummer}: ungültiges JSON ({error}).")
            continue
        if not isinstance(wert, dict):
            probleme.append(f"Zeile {nummer}: erwartet wird ein JSON-Objekt.")
            continue
        fehlend = [feld for feld in pflichtfelder if feld not in wert]
        if fehlend:
            probleme.append(f"Zeile {nummer}: Pflichtfelder fehlen: {', '.join(fehlend)}.")
        for feld in ("id", "fehler", "korrektur", "quelle", "freigegeben_zeit"):
            if feld in wert and (not isinstance(wert[feld], str) or not wert[feld].strip()):
                probleme.append(f"Zeile {nummer}: Feld '{feld}' muss ein nichtleerer Text sein.")
        if not isinstance(wert.get("fehler"), str) or not isinstance(wert.get("korrektur"), str):
            continue
        if _normalisiere(wert.get("fehler")) == _normalisiere(wert.get("korrektur")):
            probleme.append(f"Zeile {nummer}: Fehler und Korrektur sind identisch.")
        datensaetze.append((nummer, wert))

    ids: dict[str, int] = {}
    paare: dict[tuple[str, str], int] = {}
    korrekturen_pro_fehler: dict[str, dict[str, int]] = {}
    for nummer, datensatz in datensaetze:
        beispiel_id = datensatz.get("id")
        if isinstance(beispiel_id, str) and beispiel_id.strip():
            if beispiel_id in ids:
                probleme.append(f"Zeile {nummer}: doppelte ID '{beispiel_id}' (zuerst in Zeile {ids[beispiel_id]}).")
            else:
                ids[beispiel_id] = nummer
        fehler = _normalisiere(datensatz.get("fehler"))
        korrektur = _normalisiere(datensatz.get("korrektur"))
        if not fehler or not korrektur:
            continue
        paar = (fehler, korrektur)
        if paar in paare:
            probleme.append(f"Zeile {nummer}: doppeltes Fehler/Korrektur-Paar (zuerst in Zeile {paare[paar]}).")
        else:
            paare[paar] = nummer
        korrekturen_pro_fehler.setdefault(fehler, {})[korrektur] = nummer

    for korrekturen in korrekturen_pro_fehler.values():
        if len(korrekturen) > 1:
            zeilen_text = ", ".join(str(nummer) for nummer in korrekturen.values())
            probleme.append(f"Widersprüchliche Korrekturen für denselben normalisierten Fehler in Zeilen: {zeilen_text}.")

    if not datensaetze:
        probleme.append("Die Exportdatei enthält keine prüfbaren Datensätze.")
    return {
        "datei": str(datei),
        "anzahl": len(datensaetze),
        "gueltig": not probleme,
        "probleme": probleme,
    }


def pruefbericht_export_text(pfad: Path | None = None) -> str:
    """Formatiert den reinen Lesebericht zum Kandidatenexport."""
    bericht = pruefe_export(pfad)
    status = "BESTANDEN" if bericht["gueltig"] else "NICHT BESTANDEN"
    zeilen = [
        f"Exportprüfung: {status}",
        f"Datei: {bericht['datei']}",
        f"Prüfbare Datensätze: {bericht['anzahl']}",
    ]
    if bericht["probleme"]:
        zeilen.append("Feststellungen:")
        zeilen.extend(f"- {problem}" for problem in bericht["probleme"])
    else:
        zeilen.append("Keine strukturellen oder textuellen Qualitätsprobleme gefunden.")
    zeilen.append("Die Prüfung liest nur; Datei, Modellgewichte und Trainingskorpus wurden nicht verändert.")
    return "\n".join(zeilen)


def erstelle_bericht() -> dict[str, Any]:
    """Erstellt eine einfache, transparente Auswertung ohne automatische Lernentscheidung."""
    feedback = _lese_jsonl(FEEDBACK_DATEI)
    beispiele = _lese_jsonl(BEISPIELE_DATEI)
    positiv = sum(e.get("art") == "gut" for e in feedback)
    negativ = sum(e.get("art") == "schlecht" for e in feedback)
    offen = sum(e.get("status", "zur_pruefung") == "zur_pruefung" for e in beispiele)
    freigegeben = sum(e.get("status") == "freigegeben" for e in beispiele)
    abgelehnt = sum(e.get("status") == "abgelehnt" for e in beispiele)
    paare = [(_normalisiere(e.get("fehler", "")), _normalisiere(e.get("korrektur", ""))) for e in beispiele]
    duplikate = len(paare) - len(set(paare))
    nach_fehler: dict[str, set[str]] = {}
    for fehler, korrektur in paare:
        if fehler and korrektur:
            nach_fehler.setdefault(fehler, set()).add(korrektur)
    widersprueche = sum(len(korrekturen) > 1 for korrekturen in nach_fehler.values())
    return {
        "feedback_gesamt": positiv + negativ,
        "positiv": positiv,
        "negativ": negativ,
        "korrekturbeispiele": len(beispiele),
        "beispiele_zur_pruefung": offen,
        "beispiele_freigegeben": freigegeben,
        "beispiele_abgelehnt": abgelehnt,
        "duplikate": duplikate,
        "widerspruechliche_fehler": widersprueche,
        "empfehlungen": [
            "Negative Bewertungen einzeln prüfen: Das Feedback enthält bisher keine bestätigte Musterursache.",
            "Freigegebene Korrekturen vor Export auf Duplikate und Widersprüche prüfen.",
            "Vor jedem Modelltraining eine feste, getrennte Testmenge auswerten.",
        ],
    }


def bericht_text() -> str:
    daten = erstelle_bericht()
    zeilen = [
        "TET-Lernzyklus (lokale Auswertung)",
        f"Feedback: {daten['feedback_gesamt']} gesamt – {daten['positiv']} positiv, {daten['negativ']} negativ.",
        f"Korrekturbeispiele: {daten['korrekturbeispiele']} gesamt – {daten['beispiele_zur_pruefung']} zur Prüfung, "
        f"{daten['beispiele_freigegeben']} freigegeben, {daten['beispiele_abgelehnt']} abgelehnt.",
        f"Qualitätswarnungen: {daten['duplikate']} doppelte Paare, {daten['widerspruechliche_fehler']} mögliche Widersprüche.",
        "Es wurden keine Modellgewichte oder Trainingskorpora verändert.",
        "Nächste Schritte:",
        *[f"- {punkt}" for punkt in daten["empfehlungen"]],
    ]
    return "\n".join(zeilen)
