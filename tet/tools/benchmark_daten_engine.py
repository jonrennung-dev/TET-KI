"""Benchmark für die TET Daten-Engine (Durchsatz, Speicher, Komprimierung).

Aufruf:  python tools/benchmark_daten_engine.py
Schreibt keine Dateien in den Projektordner, sondern nur in ein temporäres
Verzeichnis. Die Ergebnisse werden auf der Konsole ausgegeben.
"""

from __future__ import annotations

import random
import statistics
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import daten_engine  # noqa: E402


def _texte_erzeugen(anzahl: int, zeilen: int) -> list[str]:
    worte = [
        "Daten", "Engine", "Komprimierung", "Statistik", "Cache", "Vektor",
        "Modell", "Antwort", "Lernen", "Wissen", "Speicher", "Analyse",
    ]
    zufall = random.Random(42)
    texte = []
    for nummer in range(anzahl):
        zeilen_text = [
            " ".join(zufall.choice(worte) for _ in range(zufall.randint(6, 14)))
            for _ in range(zeilen)
        ]
        texte.append(f"# Datei {nummer}\n" + "\n".join(zeilen_text) + "\n")
    return texte


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="tet_benchmark_") as tmp:
        basis = Path(tmp)
        texte = _texte_erzeugen(200, 400)
        ordner = basis / "korpus"
        ordner.mkdir()
        for nummer, text in enumerate(texte):
            (ordner / f"datei{nummer:04d}.txt").write_text(text, encoding="utf-8")

        gesamt_bytes = sum((ordner / f"datei{n:04d}.txt").stat().st_size for n in range(len(texte)))
        print(f"Testkorpus: {len(texte)} Dateien, {gesamt_bytes / 1024:.1f} KiB")

        # 1. Statistik (parallel) - Durchsatz ohne Tracing
        dateien = daten_engine.sammle_dateien(ordner)
        start = time.perf_counter()
        statistiken = daten_engine.stapel_statistik(dateien)
        dauer_statistik = time.perf_counter() - start
        kennzahlen = daten_engine.fasse_statistiken(statistiken)
        print(
            f"Statistik: {dauer_statistik:.2f} s | "
            f"{gesamt_bytes / 1024 / 1024 / dauer_statistik:.1f} MiB/s | "
            f"{kennzahlen['zeilen']} Zeilen, {kennzahlen['woerter']} Woerter"
        )

        # 1b. Speicherverbrauch separat messen (tracemalloc verfaelscht die Zeit)
        tracemalloc.start()
        daten_engine.stapel_statistik(dateien[:20])
        _, spitze_statistik = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print(f"Spitzen-Speicher (20 Dateien): {spitze_statistik / 1024 / 1024:.1f} MiB")

        # 2. gzip Komprimierung
        start = time.perf_counter()
        ziel, gelesen, geschrieben = daten_engine.komprimiere_quelle(ordner / "datei0000.txt", basis / "test.gz")
        dauer_gzip = time.perf_counter() - start
        ersparnis = (1 - geschrieben / gelesen) * 100 if gelesen else 0
        print(
            f"gzip Datei: {dauer_gzip * 1000:.0f} ms | "
            f"{gelesen / 1024:.1f} KiB -> {geschrieben / 1024:.1f} KiB | "
            f"Ersparnis {ersparnis:.1f} %"
        )

        # 3. tar.gz Ordner
        start = time.perf_counter()
        ergebnis = daten_engine.komprimiere_ordner(ordner, basis / "korpus.tar.gz")
        dauer_tar = time.perf_counter() - start
        print(
            f"tar.gz Ordner: {dauer_tar:.2f} s | "
            f"{ergebnis['dateien']} Dateien | {ergebnis['bytes'] / 1024:.1f} KiB"
        )

        # 4. Entpacken
        start = time.perf_counter()
        daten_engine.entpacke_archiv(basis / "korpus.tar.gz", basis / "ausgabe")
        dauer_entpacken = time.perf_counter() - start
        print(f"Entpacken: {dauer_entpacken:.2f} s")

        # 5. Cache: Signatur + Treffer
        cache = daten_engine.CacheSpeicher(pfad=basis / "cache.json")
        start = time.perf_counter()
        for _ in range(1000):
            cache.signatur(ordner / "datei0000.txt")
        dauer_signatur = (time.perf_counter() - start) / 1000
        print(f"Cache-Signatur: {dauer_signatur * 1_000_000:.1f} us pro Aufruf")

        # 6. Einzelstatistik vs. klassische Zählung
        datei = ordner / "datei0000.txt"
        start = time.perf_counter()
        for _ in range(50):
            daten_engine.stat_einer_datei(datei)
        dauer_engine = (time.perf_counter() - start) / 50
        start = time.perf_counter()
        for _ in range(50):
            with datei.open("r", encoding="utf-8") as handle:
                sum(1 for _ in handle)
        dauer_alt = (time.perf_counter() - start) / 50
        print(
            f"Einzelstatistik: {dauer_engine * 1000:.1f} ms | "
            f"klassisch: {dauer_alt * 1000:.1f} ms | "
            f"Faktor {dauer_engine / dauer_alt:.2f}x"
        )


if __name__ == "__main__":
    main()
