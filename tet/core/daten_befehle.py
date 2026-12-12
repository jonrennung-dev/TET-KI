"""Befehlsroutinen der TET Daten-Engine (/daten ...).

Getrennt von tet_core.py, damit die Logik testbar bleibt und die
Oberfläche weiterhin nur tet_core.handle_command() aufruft.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable

from core import daten_engine


def zielpfad(argument: str) -> Path:
    """Wandelt ein Nutzerargument in einen sicheren Pfad im Projektordner.

    Absolute Pfade, Laufwerksbuchstaben und `..`-Sprünge werden abgelehnt.
    """
    roh = argument.strip().strip('"')
    if not roh:
        raise ValueError("Kein Pfad angegeben.")
    kandidat = Path(roh)
    if (
        kandidat.is_absolute()
        or kandidat.drive
        or kandidat.root
        or re.match(r"^[A-Za-z]:[\\/]", roh)
        or roh.startswith(("/", "\\"))
    ):
        raise ValueError("Nur projektinterne relative Pfade sind zugelassen.")
    wurzel = Path.cwd().resolve()
    ziel = (wurzel / kandidat).resolve()
    if ziel != wurzel and wurzel not in ziel.parents:
        raise ValueError("Pfad liegt außerhalb des Projektordners.")
    return ziel


def _antwort(text: str, thoughts: list[str], **metadata: Any) -> dict:
    return {"text": text, "metadata": metadata, "thoughts": thoughts}


def ausfuehren(
    cleaned: str,
    thoughts: list[str],
    confirm_callback: Callable[[str, str], bool] | None = None,
    ctx: dict[str, Any] | None = None,
) -> dict:
    """Führt einen /daten Befehl aus und liefert Antwort, Metadaten, Gedanken."""
    ctx = ctx or {}
    teile = cleaned.split(maxsplit=2)
    aktion = teile[1].casefold() if len(teile) > 1 else ""
    rest = teile[2].strip() if len(teile) > 2 else ""

    if aktion in {"", "status"}:
        cache = daten_engine.globaler_cache()
        eintraege = cache.groesse()
        ordner = sorted((p.name for p in Path(".").iterdir() if p.is_dir()))
        return _antwort(
            f"Daten-Engine bereit. Cache-Einträge: {eintraege}. Ordner im Projekt: {len(ordner)}.",
            thoughts,
            cache_eintraege=eintraege,
            ordner=ordner,
        )

    if aktion == "cache":
        cache = daten_engine.globaler_cache()
        if rest.casefold() in {"leeren", "clear"}:
            cache.leeren()
            return _antwort("Daten-Cache geleert.", thoughts)
        return _antwort(
            f"Cache-Einträge: {cache.groesse()}. Leeren mit: /daten cache leeren",
            thoughts,
        )

    if aktion in {"statistik", "verarbeiten"}:
        try:
            ziel = zielpfad(rest or ".")
        except ValueError as error:
            return _antwort(str(error), thoughts)
        try:
            dateien = daten_engine.sammle_dateien(ziel)
        except daten_engine.DatenFehler as error:
            return _antwort(str(error), thoughts)
        if not dateien:
            return _antwort("Keine verarbeitbaren Dateien gefunden.", thoughts)
        thoughts.append(f"Daten-Engine: {len(dateien)} Dateien werden ausgewertet...")
        try:
            statistiken = daten_engine.stapel_statistik(dateien)
        except Exception as error:  # pragma: no cover - Schutznetz
            return _antwort(f"Auswertung fehlgeschlagen: {error}", thoughts)
        kennzahlen = daten_engine.fasse_statistiken(statistiken)
        return _antwort(
            f"{kennzahlen['dateien']} Dateien, {kennzahlen['bytes']} Bytes, "
            f"{kennzahlen['zeilen']} Zeilen, {kennzahlen['woerter']} Wörter.",
            thoughts,
            kennzahlen=kennzahlen,
            dateien=[s.als_dict() for s in statistiken],
        )

    if aktion in {"komprimieren", "komprimiere"}:
        try:
            ziel = zielpfad(rest or ".")
        except ValueError as error:
            return _antwort(str(error), thoughts)
        try:
            if ziel.is_dir():
                ergebnis = daten_engine.komprimiere_ordner(ziel)
            else:
                pfad, gelesen, geschrieben = daten_engine.komprimiere_quelle(ziel)
                ergebnis = {
                    "archiv": pfad.as_posix(),
                    "dateien": 1,
                    "bytes": geschrieben,
                    "roh_bytes": gelesen,
                }
        except daten_engine.DatenFehler as error:
            return _antwort(str(error), thoughts)
        roh = ergebnis.get("roh_bytes")
        extra = f" Ersparnis: {max(0, roh - ergebnis['bytes'])} Bytes." if roh else ""
        return _antwort(
            f"Komprimiert: {ergebnis['dateien']} Datei(en) -> {ergebnis['archiv']} "
            f"({ergebnis['bytes']} Bytes).{extra}",
            thoughts,
            **ergebnis,
        )

    if aktion in {"entpacken", "entpacke"}:
        if not rest:
            return _antwort("Verwendung: /daten entpacken <datei.tar.gz> [zielordner]", thoughts)
        stuecke = rest.split(maxsplit=1)
        try:
            quelle = zielpfad(stuecke[0])
            zielordner = zielpfad(stuecke[1]) if len(stuecke) > 1 else quelle.parent / (quelle.stem + "_entpackt")
        except ValueError as error:
            return _antwort(str(error), thoughts)
        try:
            if quelle.name.casefold().endswith(".tar.gz"):
                ergebnis = daten_engine.entpacke_archiv(quelle, zielordner)
            else:
                pfad, _gelesen, geschrieben = daten_engine.entpacke_quelle(quelle, zielordner / quelle.stem)
                ergebnis = {"ziel": pfad.as_posix(), "eintraege": 1, "bytes": geschrieben}
        except daten_engine.DatenFehler as error:
            return _antwort(str(error), thoughts)
        return _antwort(
            f"Entpackt nach {ergebnis['ziel']} ({ergebnis['eintraege']} Eintrag/Einträge).",
            thoughts,
            **ergebnis,
        )

    return _antwort(
        "Verwendung: /daten status | /daten statistik [ordner] | "
        "/daten komprimieren <pfad> | /daten entpacken <datei> [ziel] | /daten cache [leeren]",
        thoughts,
    )
