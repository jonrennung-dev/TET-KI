"""Tests für die TET Daten-Engine: Archive, Cache, Fingerabdruck, Befehle."""

from __future__ import annotations

import tarfile
from pathlib import Path

import pytest

from core import daten_befehle
from core import daten_engine


# ---------------------------------------------------------------------------
# tar.gz
# ---------------------------------------------------------------------------


def test_tar_gzip_rundlauf(tmp_path: Path):
    quelle = tmp_path / "quelle"
    quelle.mkdir()
    (quelle / "a.txt").write_text("eins", encoding="utf-8")
    (quelle / "b.txt").write_text("zwei", encoding="utf-8")

    ergebnis = daten_engine.komprimiere_ordner(quelle, tmp_path / "archiv.tar.gz")
    assert ergebnis["dateien"] == 2
    assert (tmp_path / "archiv.tar.gz").exists()

    ziel = tmp_path / "ausgabe"
    entpackt = daten_engine.entpacke_archiv(tmp_path / "archiv.tar.gz", ziel)
    assert entpackt["eintraege"] == 2
    assert (ziel / "a.txt").read_text(encoding="utf-8") == "eins"
    assert (ziel / "b.txt").read_text(encoding="utf-8") == "zwei"


def test_entpacken_lehnt_pfadausbruch_ab(tmp_path: Path):
    boese = tmp_path / "boese.tar.gz"
    quelle_datei = tmp_path / "x.txt"
    quelle_datei.write_text("x", encoding="utf-8")
    with tarfile.open(boese, "w:gz") as archiv:
        archiv.add(quelle_datei, arcname="../entwichen.txt")

    ziel = tmp_path / "ziel"
    with pytest.raises(daten_engine.DatenFehler):
        daten_engine.entpacke_archiv(boese, ziel)
    assert not (tmp_path / "entwichen.txt").exists()


def test_entpacken_defektes_archiv_meldet_fehler(tmp_path: Path):
    kaputt = tmp_path / "kaputt.tar.gz"
    kaputt.write_bytes(b"kein tar")
    with pytest.raises(daten_engine.DatenFehler):
        daten_engine.entpacke_archiv(kaputt, tmp_path / "ziel")


def test_komprimiere_ordner_ohne_dateien_meldet_fehler(tmp_path: Path):
    leer = tmp_path / "leer"
    leer.mkdir()
    with pytest.raises(daten_engine.DatenFehler):
        daten_engine.komprimiere_ordner(leer, tmp_path / "x.tar.gz")


# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------


def test_cache_roundtrip_und_invalidierung(tmp_path: Path):
    cache = daten_engine.CacheSpeicher(pfad=tmp_path / "cache.json")
    quelle = tmp_path / "a.txt"
    quelle.write_text("hallo", encoding="utf-8")

    signatur = cache.signatur(quelle)
    assert cache.hole("k", signatur) is None
    cache.setze("k", signatur, {"wert": 1})
    assert cache.hole("k", signatur) == {"wert": 1}
    assert cache.groesse() == 1

    # Datei geändert -> neue Signatur -> alter Wert ungültig.
    quelle.write_text("hallo welt", encoding="utf-8")
    neue_signatur = cache.signatur(quelle)
    assert neue_signatur != signatur
    assert cache.hole("k", neue_signatur) is None

    cache.leeren()
    assert cache.groesse() == 0


def test_cache_ueberlebt_neustart(tmp_path: Path):
    pfad = tmp_path / "cache.json"
    cache = daten_engine.CacheSpeicher(pfad=pfad)
    cache.setze("k", "sig", [1, 2, 3])
    neu = daten_engine.CacheSpeicher(pfad=pfad)
    assert neu.hole("k", "sig") == [1, 2, 3]


def test_cache_kaputte_datei_wird_ignoriert(tmp_path: Path):
    pfad = tmp_path / "cache.json"
    pfad.write_text("{kein json", encoding="utf-8")
    cache = daten_engine.CacheSpeicher(pfad=pfad)
    assert cache.groesse() == 0


# ---------------------------------------------------------------------------
# Fingerabdruck und Kopieren
# ---------------------------------------------------------------------------


def test_fingerprint_ist_stabil_und_aendert_sich(tmp_path: Path):
    datei = tmp_path / "a.bin"
    datei.write_bytes(b"abc")
    erste = daten_engine.datei_fingerprint(datei)
    assert erste == daten_engine.datei_fingerprint(datei)
    datei.write_bytes(b"abcd")
    assert daten_engine.datei_fingerprint(datei) != erste


def test_kopiere_ordner_ueberschreibt_nicht_standardmaessig(tmp_path: Path):
    quelle = tmp_path / "q"
    quelle.mkdir()
    (quelle / "a.txt").write_text("neu", encoding="utf-8")
    ziel = tmp_path / "z"
    ziel.mkdir()
    (ziel / "a.txt").write_text("alt", encoding="utf-8")

    ergebnis = daten_engine.kopiere_ordner(quelle, ziel)
    assert ergebnis["dateien"] == 0
    assert (ziel / "a.txt").read_text(encoding="utf-8") == "alt"

    ergebnis = daten_engine.kopiere_ordner(quelle, ziel, ueberschreiben=True)
    assert ergebnis["dateien"] == 1
    assert (ziel / "a.txt").read_text(encoding="utf-8") == "neu"


# ---------------------------------------------------------------------------
# Befehlsrouting
# ---------------------------------------------------------------------------


def test_zielpfad_lehnt_absolute_pfade_ab():
    with pytest.raises(ValueError):
        daten_befehle.zielpfad("C:/Windows/System32")


def test_zielpfad_lehnt_ausbruch_ab():
    with pytest.raises(ValueError):
        daten_befehle.zielpfad("../ausserhalb")


def test_befehl_unbekannt_zeigt_verwendung():
    ergebnis = daten_befehle.ausfuehren("/daten quatsch", [])
    assert "Verwendung" in ergebnis["text"]


def test_befehl_status_liefert_metadaten():
    ergebnis = daten_befehle.ausfuehren("/daten status", [])
    assert "Daten-Engine" in ergebnis["text"]
    assert "cache_eintraege" in ergebnis["metadata"]
