"""Tests für die TET Daten-Engine: Statistik und gzip-Komprimierung."""

from __future__ import annotations

import gzip
from pathlib import Path

import pytest

from core import daten_engine


# ---------------------------------------------------------------------------
# Statistik
# ---------------------------------------------------------------------------


def test_statistik_mit_zeilenumbruch_am_ende(tmp_path: Path):
    datei = tmp_path / "a.txt"
    datei.write_text("eins\nzwei\ndrei\n", encoding="utf-8")
    statistik = daten_engine.stat_einer_datei(datei)
    assert statistik.zeilen == 3
    assert statistik.woerter == 3
    assert statistik.zeichen == len("eins\nzwei\ndrei\n")
    assert statistik.fehler is None


def test_statistik_ohne_abschliessenden_umbruch(tmp_path: Path):
    datei = tmp_path / "b.txt"
    datei.write_text("eins\nzwei", encoding="utf-8")
    statistik = daten_engine.stat_einer_datei(datei)
    assert statistik.zeilen == 2


def test_statistik_leere_datei(tmp_path: Path):
    datei = tmp_path / "leer.txt"
    datei.write_text("", encoding="utf-8")
    statistik = daten_engine.stat_einer_datei(datei)
    assert statistik.zeilen == 0
    assert statistik.woerter == 0
    assert statistik.zeichen == 0


def test_altmodus_textdatei_liefert_gleiche_statistik(tmp_path: Path):
    """Statistik muss mit einer klassischen Zeilen-zu-Zeilen Zählung übereinstimmen."""
    datei = tmp_path / "alt.txt"
    inhalt = "erste\nzweite\n\nvierte"
    datei.write_text(inhalt, encoding="utf-8")
    statistik = daten_engine.stat_einer_datei(datei)
    assert statistik.zeilen == len(inhalt.splitlines())
    assert statistik.woerter == len(inhalt.split())


def test_stapel_statistik_und_aggregate(tmp_path: Path):
    for nummer in range(5):
        (tmp_path / f"f{nummer}.txt").write_text("a b c\n", encoding="utf-8")
    dateien = daten_engine.sammle_dateien(tmp_path)
    assert len(dateien) == 5
    statistiken = daten_engine.stapel_statistik(dateien)
    kennzahlen = daten_engine.fasse_statistiken(statistiken)
    assert kennzahlen["dateien"] == 5
    assert kennzahlen["zeilen"] == 5
    assert kennzahlen["woerter"] == 15
    assert kennzahlen["fehler"] == 0


def test_sammle_dateien_ignoriert_gesperrte_typen(tmp_path: Path):
    (tmp_path / "gut.txt").write_text("x", encoding="utf-8")
    (tmp_path / "bild.png").write_bytes(b"\x89PNG")
    (tmp_path / "modell.pt").write_bytes(b"bin")
    treffer = [p.name for p in daten_engine.sammle_dateien(tmp_path)]
    assert treffer == ["gut.txt"]


def test_sammle_dateien_fehlt_wirft_fehler(tmp_path: Path):
    with pytest.raises(daten_engine.DatenFehler):
        daten_engine.sammle_dateien(tmp_path / "gibt_es_nicht")


# ---------------------------------------------------------------------------
# gzip
# ---------------------------------------------------------------------------


def test_gzip_rundlauf(tmp_path: Path):
    quelle = tmp_path / "daten.txt"
    inhalt = "Zeile eins\nZeile zwei\n" * 100
    quelle.write_text(inhalt, encoding="utf-8")

    ziel, gelesen, geschrieben = daten_engine.komprimiere_quelle(quelle)
    assert ziel.exists()
    # Achtung: Windows schreibt \r\n, deshalb die Dateigröße als Maßstab.
    assert gelesen == quelle.stat().st_size
    assert geschrieben == ziel.stat().st_size
    assert daten_engine.ist_komprimiert(ziel)

    zurueck, _, _ = daten_engine.entpacke_quelle(ziel, tmp_path / "zurueck.txt")
    assert zurueck.read_text(encoding="utf-8") == quelle.read_text(encoding="utf-8")


def test_gzip_ueberschreibt_nicht(tmp_path: Path):
    quelle = tmp_path / "daten.txt"
    quelle.write_text("hallo", encoding="utf-8")
    daten_engine.komprimiere_quelle(quelle)
    with pytest.raises(daten_engine.DatenFehler):
        daten_engine.komprimiere_quelle(quelle)


def test_lies_text_und_lies_zeilen_kapseln_gzip(tmp_path: Path):
    quelle = tmp_path / "daten.txt"
    quelle.write_text("a\nb\nc\n", encoding="utf-8")
    ziel, _, _ = daten_engine.komprimiere_quelle(quelle)
    assert daten_engine.lies_text(ziel) == "a\nb\nc\n"
    assert list(daten_engine.lies_zeilen(ziel)) == ["a\n", "b\n", "c\n"]


def test_entpacken_defekter_gzip_meldet_fehler(tmp_path: Path):
    kaputt = tmp_path / "kaputt.gz"
    kaputt.write_bytes(b"kein gzip")
    with pytest.raises(daten_engine.DatenFehler):
        daten_engine.entpacke_quelle(kaputt, tmp_path / "ziel.txt")


def test_gzip_ist_lesbar_fuer_standardbibliothek(tmp_path: Path):
    quelle = tmp_path / "a.txt"
    quelle.write_text("standard", encoding="utf-8")
    ziel, _, _ = daten_engine.komprimiere_quelle(quelle)
    with gzip.open(ziel, "rt", encoding="utf-8") as datei:
        assert datei.read() == "standard"
