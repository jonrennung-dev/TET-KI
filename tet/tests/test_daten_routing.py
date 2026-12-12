"""Tests für das Routing der /daten Befehle und den Cache im Vektor-Gedächtnis."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import tools.vektor_gedaechtnis as vektor_gedaechtnis
from core import daten_engine
from core.tet_core import handle_command


# ---------------------------------------------------------------------------
# Routing über tet_core
# ---------------------------------------------------------------------------


def test_daten_status_laeuft_ueber_handle_command():
    ergebnis = handle_command("/daten status")
    assert "Daten-Engine" in ergebnis.text
    assert "cache_eintraege" in ergebnis.metadata


def test_daten_unbekannt_zeigt_verwendung():
    ergebnis = handle_command("/daten quatsch")
    assert "Verwendung" in ergebnis.text


def test_daten_statistik_lehnt_pfad_ausserhalb_ab():
    ergebnis = handle_command("/daten statistik C:/Windows")
    assert "projektinterne" in ergebnis.text or "außerhalb" in ergebnis.text


def test_daten_statistik_ueber_handle_command(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a.txt").write_text("eins zwei\n", encoding="utf-8")
    ergebnis = handle_command("/daten statistik .")
    assert "1 Dateien" in ergebnis.text
    assert ergebnis.metadata["kennzahlen"]["zeilen"] == 1


# ---------------------------------------------------------------------------
# Vektor-Gedächtnis: gzip und Cache
# ---------------------------------------------------------------------------


def test_vektor_korpus_liest_gzip_wissen(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(vektor_gedaechtnis, "WISSEN_DATEI", tmp_path / "wissen.txt")
    monkeypatch.setattr(vektor_gedaechtnis, "GELERNT_DATEI", tmp_path / "gelernt.txt")
    monkeypatch.setattr(vektor_gedaechtnis, "GEDAECHTNIS_DATEI", tmp_path / "gedaechtnis.json")
    monkeypatch.setattr(vektor_gedaechtnis, "GESAMMELT_DATEI", tmp_path / "gesammelt.jsonl")
    monkeypatch.setattr(
        daten_engine,
        "_GLOBALER_CACHE",
        daten_engine.CacheSpeicher(pfad=tmp_path / "cache.json"),
        raising=False,
    )

    (tmp_path / "wissen.txt").write_text("Flugzeuge fliegen hoch\n", encoding="utf-8")
    gedaechtnis = vektor_gedaechtnis.VektorGedaechtnis()
    eintraege = gedaechtnis.lade_wissenskorpus()
    assert any("Flugzeuge" in text for text, _quelle in eintraege)

    # Der Korpus liegt jetzt im Cache -> zweiter Aufruf nutzt den Zwischenspeicher.
    assert daten_engine.globaler_cache().groesse() >= 1
    zweite = vektor_gedaechtnis.VektorGedaechtnis()
    assert zweite.lade_wissenskorpus() == eintraege

    # Wird die Quelle geändert, ist der Cache ungültig und der Korpus neu.
    (tmp_path / "wissen.txt").write_text("Zugfaehren fahren besonders lang\n", encoding="utf-8")
    dritte = vektor_gedaechtnis.VektorGedaechtnis()
    neu = dritte.lade_wissenskorpus()
    assert any("Zugfaehren" in text for text, _quelle in neu)


def test_vektor_korpus_liest_komprimierte_wissen_datei(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(vektor_gedaechtnis, "WISSEN_DATEI", tmp_path / "wissen.txt.gz")
    monkeypatch.setattr(vektor_gedaechtnis, "GELERNT_DATEI", tmp_path / "gelernt.txt")
    monkeypatch.setattr(vektor_gedaechtnis, "GEDAECHTNIS_DATEI", tmp_path / "gedaechtnis.json")
    monkeypatch.setattr(vektor_gedaechtnis, "GESAMMELT_DATEI", tmp_path / "gesammelt.jsonl")
    monkeypatch.setattr(
        daten_engine,
        "_GLOBALER_CACHE",
        daten_engine.CacheSpeicher(pfad=tmp_path / "cache.json"),
        raising=False,
    )

    roh = tmp_path / "wissen.txt"
    roh.write_text("Komprimiertes Wissen\n", encoding="utf-8")
    daten_engine.komprimiere_quelle(roh, tmp_path / "wissen.txt.gz")

    gedaechtnis = vektor_gedaechtnis.VektorGedaechtnis()
    eintraege = gedaechtnis.lade_wissenskorpus()
    assert any("Komprimiertes" in text for text, _quelle in eintraege)


def test_grosses_wissen_wird_ohne_vollindex_durchsucht(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    wissen = tmp_path / "wissen.txt"
    wissen.write_text(
        "PROMPT: What is Neralith?\n"
        "COMPLETION: Neralith is a local test sensor.\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(vektor_gedaechtnis, "WISSEN_DATEI", wissen)
    monkeypatch.setattr(vektor_gedaechtnis, "MAX_INDEX_WISSEN_BYTES", 1)
    monkeypatch.setattr(vektor_gedaechtnis, "GELERNT_DATEI", tmp_path / "gelernt.txt")
    monkeypatch.setattr(vektor_gedaechtnis, "GEDAECHTNIS_DATEI", tmp_path / "gedaechtnis.json")
    monkeypatch.setattr(vektor_gedaechtnis, "GESAMMELT_DATEI", tmp_path / "gesammelt.jsonl")
    monkeypatch.setattr(
        daten_engine,
        "_GLOBALER_CACHE",
        daten_engine.CacheSpeicher(pfad=tmp_path / "cache.json"),
        raising=False,
    )

    memory = vektor_gedaechtnis.VektorGedaechtnis()
    answer = memory.beste_antwort("What is Neralith?")

    assert answer is not None
    assert "Neralith is a local test sensor" in answer
    assert "[Quelle: wissen.txt]" in answer
    assert memory.dokumente == []
