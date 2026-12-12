"""TET Daten-Engine: Massenverarbeitung und Komprimierung, vollständig lokal.

Aufgaben dieses Moduls:
- Viele Dateien schnell auswerten (Statistik) statt Datei für Datei zu öffnen.
- Komprimieren und Entpacken ohne Fremdbibliothek (nur Standardbibliothek).
- Zwischenspeicher (Cache) auf Basis von Pfad + Änderungszeit + Größe, damit
  wiederholte Auswertungen nicht jedes Mal neu berechnet werden.

Alle Zugriffe bleiben lokal im Projektordner. Es werden keine Netzwerk-
verbindungen aufgebaut und keine Fremdmodelle verwendet.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import shutil
import tarfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable
from runtime_paths import user_data_path

# Verzeichnis für Cache-Dateien (lokale Zwischenspeicher).
CACHE_VERZEICHNIS = user_data_path("engine_daten", "cache")

# Dateitypen, die standardmäßig verarbeitet werden.
TEXT_SUFFIXE = {
    ".txt", ".md", ".json", ".jsonl", ".py", ".js", ".ts", ".tsx", ".jsx",
    ".java", ".c", ".h", ".cpp", ".cs", ".go", ".rs", ".html", ".css", ".sql",
    ".xml", ".yaml", ".yml", ".sh", ".ps1",
}

# Blockgröße für alle streaming Operationen (I/O freundlich, wenig Speicher).
BLOCKGROESSE = 1 << 20  # 1 MiB

# Dateitypen, die nie gelesen oder komprimiert werden dürfen.
GESPERRTE_SUFFIXE = {
    ".pt", ".exe", ".dll", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp",
    ".zip", ".gz",
}

# Ordner, die bei der Dateisuche übersprungen werden.
IGNORIERTE_ORDNER = {".git", "__pycache__", ".venv", "venv", "node_modules", ".pytest_cache"}


class DatenFehler(RuntimeError):
    """Fehler bei der lokalen Datenverarbeitung."""


def ist_komprimiert(pfad: str | Path) -> bool:
    """Prüft, ob eine Datei gzip-komprimiert ist (Magic-Header)."""
    ziel = Path(pfad)
    try:
        with ziel.open("rb") as datei:
            return datei.read(2) == b"\x1f\x8b"
    except OSError:
        return False


def lies_text(pfad: str | Path, encoding: str = "utf-8", errors: str = "replace") -> str:
    """Liest eine Datei ein und dekomprimiert gzip-Dateien automatisch."""
    ziel = Path(pfad)
    if ist_komprimiert(ziel):
        with gzip.open(ziel, "rt", encoding=encoding, errors=errors) as datei:
            return datei.read()
    return ziel.read_text(encoding=encoding, errors=errors)


def lies_zeilen(pfad: str | Path, encoding: str = "utf-8", errors: str = "replace"):
    """Liest eine Datei zeilenweise und dekomprimiert gzip-Dateien automatisch."""
    ziel = Path(pfad)
    if ist_komprimiert(ziel):
        with gzip.open(ziel, "rt", encoding=encoding, errors=errors) as datei:
            yield from datei
        return
    with ziel.open("r", encoding=encoding, errors=errors) as datei:
        yield from datei


def sammle_dateien(
    wurzel: str | Path,
    suffixe: Iterable[str] | None = None,
    rekursiv: bool = True,
    maximal: int | None = None,
) -> list[Path]:
    """Sammelt lesbare Textdateien unterhalb von `wurzel`."""
    basis = Path(wurzel)
    if not basis.exists():
        raise DatenFehler(f"Ordner oder Datei nicht gefunden: {basis}")
    erlaubt = {s.casefold() for s in suffixe} if suffixe is not None else None

    if basis.is_file():
        return [basis]

    treffer: list[Path] = []
    walker = basis.rglob("*") if rekursiv else basis.glob("*")
    for pfad in walker:
        if not pfad.is_file():
            continue
        if IGNORIERTE_ORDNER.intersection(pfad.parts):
            continue
        suffix = pfad.suffix.casefold()
        if suffix in GESPERRTE_SUFFIXE:
            continue
        if erlaubt is not None and suffix not in erlaubt:
            continue
        treffer.append(pfad)
        if maximal is not None and len(treffer) >= maximal:
            break
    treffer.sort()
    return treffer


@dataclass
class DateiStatistik:
    """Statistik einer einzelnen Datei."""

    pfad: str
    bytes: int = 0
    zeilen: int = 0
    woerter: int = 0
    zeichen: int = 0
    durchschnittliche_zeilenlaenge: float = 0.0
    fehler: str | None = None

    def als_dict(self) -> dict:
        return {
            "pfad": self.pfad,
            "bytes": self.bytes,
            "zeilen": self.zeilen,
            "woerter": self.woerter,
            "zeichen": self.zeichen,
            "durchschnittliche_zeilenlaenge": round(self.durchschnittliche_zeilenlaenge, 2),
            "fehler": self.fehler,
        }


def stat_einer_datei(pfad: str | Path) -> DateiStatistik:
    """Ermittelt Zeilen-, Wort- und Zeichenzahlen ohne die ganze Datei zu laden."""
    ziel = Path(pfad)
    statistik = DateiStatistik(pfad=ziel.as_posix())
    try:
        statistik.bytes = ziel.stat().st_size
    except OSError as error:
        statistik.fehler = str(error)
        return statistik

    zeilen = 0
    woerter = 0
    zeichen = 0
    letzte_zeile_unvollstaendig = False
    try:
        with ziel.open("r", encoding="utf-8", errors="replace") as datei:
            while True:
                block = datei.read(BLOCKGROESSE)
                if not block:
                    break
                zeichen += len(block)
                zeilen += block.count("\n")
                woerter += len(block.split())
                letzte_zeile_unvollstaendig = not block.endswith("\n")
    except OSError as error:
        statistik.fehler = str(error)
        return statistik

    # Eine letzte Zeile ohne Zeilenumbruch zählt als eigene Zeile.
    if letzte_zeile_unvollstaendig:
        zeilen += 1
    statistik.zeilen = zeilen
    statistik.woerter = woerter
    statistik.zeichen = zeichen
    statistik.durchschnittliche_zeilenlaenge = (zeichen / zeilen) if zeilen else float(zeichen)
    return statistik


def stapel_statistik(
    dateien: list[Path],
    max_workers: int | None = None,
    fortschritt: Callable[[int, int], None] | None = None,
) -> list[DateiStatistik]:
    """Verarbeitet viele Dateien parallel und liefert die Statistiken."""
    if not dateien:
        return []
    worker = max_workers or min(8, (os.cpu_count() or 2))
    ergebnisse: list[DateiStatistik] = []
    erledigt = 0
    sperre = threading.Lock()

    def verarbeite(pfad: Path) -> DateiStatistik:
        nonlocal erledigt
        ergebnis = stat_einer_datei(pfad)
        with sperre:
            erledigt += 1
            if fortschritt:
                fortschritt(erledigt, len(dateien))
        return ergebnis

    with ThreadPoolExecutor(max_workers=worker) as pool:
        for ergebnis in pool.map(verarbeite, dateien):
            ergebnisse.append(ergebnis)
    return ergebnisse


def fasse_statistiken(statistiken: list[DateiStatistik]) -> dict:
    """Fasst Einzelstatistiken zu Kennzahlen zusammen."""
    fehlerfrei = [s for s in statistiken if not s.fehler]
    return {
        "dateien": len(statistiken),
        "fehler": len(statistiken) - len(fehlerfrei),
        "bytes": sum(s.bytes for s in fehlerfrei),
        "zeilen": sum(s.zeilen for s in fehlerfrei),
        "woerter": sum(s.woerter for s in fehlerfrei),
        "zeichen": sum(s.zeichen for s in fehlerfrei),
    }



def komprimiere_quelle(
    quelle: str | Path,
    ziel: str | Path | None = None,
    stufe: int = 6,
    blockgroesse: int = BLOCKGROESSE,
) -> tuple[Path, int, int]:
    """Komprimiert eine Datei nach gzip.

    Gibt (zielpfad, bytes_gelesen, bytes_geschrieben) zurück.
    """
    quelle = Path(quelle)
    if not quelle.is_file():
        raise DatenFehler(f"Quelldatei nicht gefunden: {quelle}")
    if ziel is None:
        ziel = quelle.with_suffix(quelle.suffix + ".gz")
    ziel = Path(ziel)
    if ziel.exists():
        raise DatenFehler(f"Zieldatei existiert bereits und wird nicht überschrieben: {ziel}")
    ziel.parent.mkdir(parents=True, exist_ok=True)

    gelesen = 0
    try:
        with quelle.open("rb") as quelle_datei, gzip.open(ziel, "wb", compresslevel=stufe) as ziel_datei:
            while True:
                block = quelle_datei.read(blockgroesse)
                if not block:
                    break
                gelesen += len(block)
                ziel_datei.write(block)
        geschrieben = ziel.stat().st_size
    except OSError as error:
        ziel.unlink(missing_ok=True)
        raise DatenFehler(f"Komprimierung fehlgeschlagen: {error}") from error
    return ziel, gelesen, geschrieben


def entpacke_quelle(
    quelle: str | Path,
    ziel: str | Path | None = None,
    blockgroesse: int = BLOCKGROESSE,
) -> tuple[Path, int, int]:
    """Entpackt eine gzip-Datei wieder als Klartext."""
    quelle = Path(quelle)
    if not quelle.is_file():
        raise DatenFehler(f"Quelldatei nicht gefunden: {quelle}")
    if ziel is None:
        ziel = quelle.with_suffix("") if quelle.suffix == ".gz" else quelle.with_suffix(".entpackt")
    ziel = Path(ziel)
    if ziel.exists():
        raise DatenFehler(f"Zieldatei existiert bereits und wird nicht überschrieben: {ziel}")
    ziel.parent.mkdir(parents=True, exist_ok=True)

    gelesen = 0
    try:
        with gzip.open(quelle, "rb") as quelle_datei, ziel.open("wb") as ziel_datei:
            while True:
                block = quelle_datei.read(blockgroesse)
                if not block:
                    break
                gelesen += len(block)
                ziel_datei.write(block)
        geschrieben = ziel.stat().st_size
    except (OSError, EOFError) as error:
        ziel.unlink(missing_ok=True)
        raise DatenFehler(f"Entpacken fehlgeschlagen: {error}") from error
    return ziel, gelesen, geschrieben



def komprimiere_ordner(
    wurzel: str | Path,
    ausgabe: str | Path | None = None,
    stufe: int = 6,
    fortschritt: Callable[[int, int], None] | None = None,
) -> dict:
    """Komprimiert alle Textdateien eines Ordners in ein einzelnes tar.gz Archiv."""
    basis = Path(wurzel)
    dateien = sammle_dateien(basis, suffixe=TEXT_SUFFIXE)
    if not dateien:
        raise DatenFehler(f"Keine verarbeitbaren Dateien unter: {basis}")
    if ausgabe is None:
        ausgabe = basis.with_name(basis.name + ".tar.gz")
    ausgabe = Path(ausgabe)
    if ausgabe.exists():
        raise DatenFehler(f"Ausgabedatei existiert bereits: {ausgabe}")
    ausgabe.parent.mkdir(parents=True, exist_ok=True)

    erledigt = 0
    try:
        with tarfile.open(ausgabe, "w:gz", compresslevel=stufe) as archiv:
            for pfad in dateien:
                archiv.add(pfad, arcname=pfad.name)
                erledigt += 1
                if fortschritt:
                    fortschritt(erledigt, len(dateien))
    except (OSError, tarfile.TarError) as error:
        ausgabe.unlink(missing_ok=True)
        raise DatenFehler(f"Archiv konnte nicht erstellt werden: {error}") from error
    return {
        "archiv": ausgabe.as_posix(),
        "dateien": len(dateien),
        "bytes": ausgabe.stat().st_size,
    }


def entpacke_archiv(archiv: str | Path, zielordner: str | Path) -> dict:
    """Entpackt ein tar.gz Archiv in einen Zielordner.

    Pfade, die aus dem Zielordner hinausführen, werden abgelehnt.
    """
    quelle = Path(archiv)
    if not quelle.is_file():
        raise DatenFehler(f"Archiv nicht gefunden: {quelle}")
    ziel = Path(zielordner)
    ziel.mkdir(parents=True, exist_ok=True)
    ziel_abspath = str(ziel.resolve())
    eintraege = 0
    try:
        with tarfile.open(quelle, "r:gz") as tar:
            mitglieder = tar.getmembers()
            for mitglied in mitglieder:
                zielpfad = str((ziel / mitglied.name).resolve())
                if zielpfad != ziel_abspath and not zielpfad.startswith(ziel_abspath + os.sep):
                    raise DatenFehler(f"Unzulässiger Pfad im Archiv: {mitglied.name}")
            try:
                tar.extractall(ziel, filter="data")
            except TypeError:  # Python < 3.12 kennt den Filter nicht.
                tar.extractall(ziel)
            eintraege = len(mitglieder)
    except (OSError, tarfile.TarError) as error:
        raise DatenFehler(f"Entpacken fehlgeschlagen: {error}") from error
    return {"ziel": ziel.as_posix(), "eintraege": eintraege}



@dataclass
class CacheSpeicher:
    """Kleiner JSON-Cache im Projektordner (kein SQLite, keine Fremddatenbank)."""

    pfad: Path = field(default_factory=lambda: CACHE_VERZEICHNIS / "cache.json")
    _daten: dict = field(default_factory=dict, repr=False)
    _geladen: bool = field(default=False, repr=False)

    def _lade(self) -> None:
        if self._geladen:
            return
        self._geladen = True
        try:
            if self.pfad.is_file():
                geladen = json.loads(self.pfad.read_text(encoding="utf-8"))
                if isinstance(geladen, dict):
                    self._daten = geladen
        except (OSError, ValueError):
            self._daten = {}

    def _sichere(self) -> None:
        try:
            self.pfad.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.pfad.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._daten, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.pfad)
        except OSError:
            pass

    def signatur(self, pfad: str | Path) -> str:
        """Liefert eine Signatur aus Pfad, Änderungszeit und Größe."""
        ziel = Path(pfad)
        try:
            stat = ziel.stat()
        except OSError:
            return f"{ziel.as_posix()}|fehlt"
        return f"{ziel.as_posix()}|{stat.st_mtime_ns}|{stat.st_size}"

    def hole(self, schluessel: str, signatur: str) -> object | None:
        """Gibt den Cachewert zurück, falls die Signatur noch passt."""
        self._lade()
        eintrag = self._daten.get(schluessel)
        if not isinstance(eintrag, dict):
            return None
        if eintrag.get("signatur") != signatur:
            return None
        return eintrag.get("wert")

    def setze(self, schluessel: str, signatur: str, wert: object) -> None:
        """Speichert einen Wert im Cache."""
        self._lade()
        self._daten[schluessel] = {"signatur": signatur, "wert": wert, "zeit": time.time()}
        self._sichere()

    def leeren(self) -> None:
        """Leert den Cache."""
        self._lade()
        self._daten.clear()
        self._sichere()

    def groesse(self) -> int:
        """Anzahl der gespeicherten Einträge."""
        self._lade()
        return len(self._daten)


_GLOBALER_CACHE = CacheSpeicher()


def globaler_cache() -> CacheSpeicher:
    """Gibt den gemeinsamen Cache zurück."""
    return _GLOBALER_CACHE


def datei_fingerprint(pfad: str | Path, blockgroesse: int = BLOCKGROESSE) -> str:
    """Berechnet einen SHA-256 Fingerabdruck einer Datei (blockweise)."""
    ziel = Path(pfad)
    digest = hashlib.sha256()
    with ziel.open("rb") as datei:
        while True:
            block = datei.read(blockgroesse)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def kopiere_ordner(quelle: str | Path, ziel: str | Path, ueberschreiben: bool = False) -> dict:
    """Kopiert die Dateien eines Ordners (flach) und zählt sie."""
    quelle = Path(quelle)
    ziel = Path(ziel)
    if not quelle.is_dir():
        raise DatenFehler(f"Quellordner nicht gefunden: {quelle}")
    ziel.mkdir(parents=True, exist_ok=True)
    kopiert = 0
    bytes_kopiert = 0
    for pfad in quelle.iterdir():
        if not pfad.is_file():
            continue
        zielpfad = ziel / pfad.name
        if zielpfad.exists() and not ueberschreiben:
            continue
        shutil.copy2(pfad, zielpfad)
        kopiert += 1
        bytes_kopiert += zielpfad.stat().st_size
    return {"ziel": ziel.as_posix(), "dateien": kopiert, "bytes": bytes_kopiert}

    return treffer
