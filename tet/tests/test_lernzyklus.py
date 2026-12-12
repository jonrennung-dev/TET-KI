"""Tests für M6.1: kontrollierte, lokale Lernzyklus-Grundlage."""
import json

import pytest

import core.lernzyklus as lernzyklus
import core.tet_core as tet_core


def test_speichert_menschlich_bestaetigtes_korrekturbeispiel(tmp_path, monkeypatch):
    datei = tmp_path / "lernbeispiele.jsonl"
    monkeypatch.setattr(lernzyklus, "BEISPIELE_DATEI", datei)

    eintrag = lernzyklus.speichere_korrektur("Das ist falsch", "Das ist richtig")

    gespeichert = json.loads(datei.read_text(encoding="utf-8").splitlines()[0])
    assert eintrag["status"] == "zur_pruefung"
    assert gespeichert["fehler"] == "Das ist falsch"
    assert gespeichert["korrektur"] == "Das ist richtig"
    assert gespeichert["quelle"] == "manuell_bestaetigt"


def test_lehnt_leere_oder_identische_korrektur_ab(tmp_path, monkeypatch):
    monkeypatch.setattr(lernzyklus, "BEISPIELE_DATEI", tmp_path / "beispiele.jsonl")
    with pytest.raises(ValueError):
        lernzyklus.speichere_korrektur("", "Korrektur")
    with pytest.raises(ValueError):
        lernzyklus.speichere_korrektur("gleich", "GLEICH")
    assert not (tmp_path / "beispiele.jsonl").exists()


def test_maskiert_explizit_beschriftetes_geheimnis(tmp_path, monkeypatch):
    datei = tmp_path / "lernbeispiele.jsonl"
    monkeypatch.setattr(lernzyklus, "BEISPIELE_DATEI", datei)
    eintrag = lernzyklus.speichere_korrektur("api_key=ABC123 falsch", "Antwort korrekt")
    assert "ABC123" not in datei.read_text(encoding="utf-8")
    assert "[maskiert]" in eintrag["fehler"]


def test_bericht_zaehlt_feedback_und_offene_beispiele(tmp_path, monkeypatch):
    feedback = tmp_path / "feedback.jsonl"
    beispiele = tmp_path / "beispiele.jsonl"
    feedback.write_text('{"art":"gut"}\n{"art":"schlecht"}\n', encoding="utf-8")
    beispiele.write_text('{"status":"zur_pruefung"}\n{"status":"freigegeben"}\n', encoding="utf-8")
    monkeypatch.setattr(lernzyklus, "FEEDBACK_DATEI", feedback)
    monkeypatch.setattr(lernzyklus, "BEISPIELE_DATEI", beispiele)

    bericht = lernzyklus.erstelle_bericht()
    assert (bericht["feedback_gesamt"], bericht["positiv"], bericht["negativ"]) == (2, 1, 1)
    assert bericht["korrekturbeispiele"] == 2
    assert bericht["beispiele_zur_pruefung"] == 1


def test_lernen_befehl_speichert_nur_vorgemerkte_korrektur(tmp_path, monkeypatch):
    monkeypatch.setattr(lernzyklus, "BEISPIELE_DATEI", tmp_path / "beispiele.jsonl")
    result = tet_core.handle_command(
        "/lernen beispiel Falsche Aussage => Korrigierte Aussage",
        context={"settings": {"auto_tools": False, "auto_memory": False}},
    )
    assert "zur Prüfung vorgemerkt" in result.text
    assert "nichts trainiert" in result.text
    assert (tmp_path / "beispiele.jsonl").is_file()


def test_lernen_status_sagt_dass_gewichte_unveraendert_bleiben(tmp_path, monkeypatch):
    monkeypatch.setattr(lernzyklus, "FEEDBACK_DATEI", tmp_path / "feedback.jsonl")
    monkeypatch.setattr(lernzyklus, "BEISPIELE_DATEI", tmp_path / "beispiele.jsonl")
    result = tet_core.handle_command(
        "/lernen status",
        context={"settings": {"auto_tools": False, "auto_memory": False}},
    )
    assert "keine Modellgewichte" in result.text


def test_pruefen_und_freigeben_ist_nur_einmal_moeglich(tmp_path, monkeypatch):
    datei = tmp_path / "lernbeispiele.jsonl"
    monkeypatch.setattr(lernzyklus, "BEISPIELE_DATEI", datei)
    eintrag = lernzyklus.speichere_korrektur("Falscher Satz", "Richtiger Satz")

    geprueft = lernzyklus.pruefe_beispiel(eintrag["id"], freigeben=True)
    gespeichert = json.loads(datei.read_text(encoding="utf-8").splitlines()[0])
    assert geprueft["status"] == gespeichert["status"] == "freigegeben"
    assert gespeichert["geprueft_zeit"]
    with pytest.raises(ValueError, match="bereits"):
        lernzyklus.pruefe_beispiel(eintrag["id"], freigeben=False)


def test_ablehnung_speichert_maskierten_grund(tmp_path, monkeypatch):
    datei = tmp_path / "lernbeispiele.jsonl"
    monkeypatch.setattr(lernzyklus, "BEISPIELE_DATEI", datei)
    eintrag = lernzyklus.speichere_korrektur("Fehler", "Korrektur")

    lernzyklus.pruefe_beispiel(eintrag["id"], freigeben=False, grund="api_key=TOPSECRET ist enthalten")
    text = datei.read_text(encoding="utf-8")
    gespeichert = json.loads(text.splitlines()[0])
    assert gespeichert["status"] == "abgelehnt"
    assert "TOPSECRET" not in text
    assert "[maskiert]" in gespeichert["ablehnungsgrund"]


def test_unbekannte_id_und_beschaedigte_datei_bleiben_unveraendert(tmp_path, monkeypatch):
    datei = tmp_path / "lernbeispiele.jsonl"
    datei.write_text('{"id":"lz-1","status":"zur_pruefung"}\nkaputt\n', encoding="utf-8")
    monkeypatch.setattr(lernzyklus, "BEISPIELE_DATEI", datei)
    vorher = datei.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="Ungültiges JSON"):
        lernzyklus.pruefe_beispiel("lz-1", freigeben=True)
    assert datei.read_text(encoding="utf-8") == vorher


def test_pruefuebersicht_zeigt_nur_offene_beispiele(tmp_path, monkeypatch):
    datei = tmp_path / "lernbeispiele.jsonl"
    monkeypatch.setattr(lernzyklus, "BEISPIELE_DATEI", datei)
    offen = lernzyklus.speichere_korrektur("Offen", "Korrektur")
    genehmigt = lernzyklus.speichere_korrektur("Geprüft", "Korrekt")
    lernzyklus.pruefe_beispiel(genehmigt["id"], freigeben=True)

    text = lernzyklus.pruefuebersicht_text()
    assert offen["id"] in text
    assert genehmigt["id"] not in text


def test_exportiert_nur_freigegebene_beispiele_ohne_ueberschreiben(tmp_path, monkeypatch):
    beispiele = tmp_path / "lernbeispiele.jsonl"
    export = tmp_path / "export.jsonl"
    monkeypatch.setattr(lernzyklus, "BEISPIELE_DATEI", beispiele)
    monkeypatch.setattr(lernzyklus, "EXPORT_DATEI", export)
    offen = lernzyklus.speichere_korrektur("Noch offen", "Nicht exportieren")
    genehmigt = lernzyklus.speichere_korrektur("Freigegeben", "Exportieren")
    lernzyklus.pruefe_beispiel(genehmigt["id"], freigeben=True)

    ergebnis = lernzyklus.exportiere_freigegebene()
    zeilen = [json.loads(zeile) for zeile in export.read_text(encoding="utf-8").splitlines()]
    assert ergebnis["anzahl"] == 1
    assert len(zeilen) == 1
    assert zeilen[0]["id"] == genehmigt["id"]
    assert offen["id"] not in export.read_text(encoding="utf-8")
    vorher = export.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="existiert bereits"):
        lernzyklus.exportiere_freigegebene()
    assert export.read_text(encoding="utf-8") == vorher


def test_export_ohne_freigaben_legt_keine_datei_an(tmp_path, monkeypatch):
    monkeypatch.setattr(lernzyklus, "BEISPIELE_DATEI", tmp_path / "beispiele.jsonl")
    export = tmp_path / "export.jsonl"
    monkeypatch.setattr(lernzyklus, "EXPORT_DATEI", export)
    with pytest.raises(ValueError, match="Keine freigegebenen"):
        lernzyklus.exportiere_freigegebene()
    assert not export.exists()


def test_duplikate_werden_abgewiesen_und_widersprueche_gemeldet(tmp_path, monkeypatch):
    datei = tmp_path / "lernbeispiele.jsonl"
    monkeypatch.setattr(lernzyklus, "BEISPIELE_DATEI", datei)
    lernzyklus.speichere_korrektur("Gleicher Fehler", "Erste Korrektur")
    with pytest.raises(ValueError, match="existiert bereits"):
        lernzyklus.speichere_korrektur(" gleicher   Fehler ", "Erste Korrektur")
    lernzyklus.speichere_korrektur("Gleicher Fehler", "Andere Korrektur")
    bericht = lernzyklus.erstelle_bericht()
    assert bericht["duplikate"] == 0
    assert bericht["widerspruechliche_fehler"] == 1


def test_befehle_pruefen_freigeben_ablehnen_und_exportieren(tmp_path, monkeypatch):
    beispiele = tmp_path / "lernbeispiele.jsonl"
    export = tmp_path / "export.jsonl"
    monkeypatch.setattr(lernzyklus, "BEISPIELE_DATEI", beispiele)
    monkeypatch.setattr(lernzyklus, "EXPORT_DATEI", export)
    context = {"settings": {"auto_tools": False, "auto_memory": False}}

    angelegt = tet_core.handle_command("/lernen beispiel Falscher Satz => Richtiger Satz", context=context)
    beispiel_id = json.loads(beispiele.read_text(encoding="utf-8").splitlines()[0])["id"]
    assert "zur Prüfung vorgemerkt" in angelegt.text
    assert beispiel_id in tet_core.handle_command("/lernen pruefen", context=context).text
    assert "freigegeben" in tet_core.handle_command(f"/lernen freigeben {beispiel_id}", context=context).text
    assert "1 freigegebene" in tet_core.handle_command("/lernen export", context=context).text
    assert export.exists()


def test_statusbericht_zaehlt_pruefstatus_und_qualitaetswarnungen(tmp_path, monkeypatch):
    feedback = tmp_path / "feedback.jsonl"
    beispiele = tmp_path / "beispiele.jsonl"
    feedback.write_text('{"art":"gut"}\n', encoding="utf-8")
    beispiele.write_text(
        '{"id":"1","fehler":"F","korrektur":"A","status":"freigegeben"}\n'
        '{"id":"2","fehler":"F","korrektur":"B","status":"abgelehnt"}\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(lernzyklus, "FEEDBACK_DATEI", feedback)
    monkeypatch.setattr(lernzyklus, "BEISPIELE_DATEI", beispiele)
    bericht = lernzyklus.erstelle_bericht()
    assert bericht["beispiele_freigegeben"] == 1
    assert bericht["beispiele_abgelehnt"] == 1
    assert bericht["widerspruechliche_fehler"] == 1


def test_export_blockiert_widerspruechliche_freigegebene_korrekturen(tmp_path, monkeypatch):
    beispiele = tmp_path / "lernbeispiele.jsonl"
    export = tmp_path / "export.jsonl"
    monkeypatch.setattr(lernzyklus, "BEISPIELE_DATEI", beispiele)
    monkeypatch.setattr(lernzyklus, "EXPORT_DATEI", export)
    erste = lernzyklus.speichere_korrektur("Derselbe Fehler", "Korrektur A")
    zweite = lernzyklus.speichere_korrektur("Derselbe Fehler", "Korrektur B")
    lernzyklus.pruefe_beispiel(erste["id"], freigeben=True)
    lernzyklus.pruefe_beispiel(zweite["id"], freigeben=True)

    with pytest.raises(ValueError, match="widersprüchliche"):
        lernzyklus.exportiere_freigegebene()
    assert not export.exists()


def test_exportpruefung_bestaetigt_gueltigen_datensatz_ohne_aenderung(tmp_path, monkeypatch):
    export = tmp_path / "export.jsonl"
    export.write_text(
        json.dumps({
            "id": "lz-1", "fehler": "Falscher Satz", "korrektur": "Richtiger Satz",
            "quelle": "m6_2_menschlich_freigegeben", "freigegeben_zeit": "2026-10-24 10:00:00",
        }, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(lernzyklus, "EXPORT_DATEI", export)
    vorher = export.read_bytes()

    bericht = lernzyklus.pruefe_export()
    text = lernzyklus.pruefbericht_export_text()

    assert bericht["gueltig"] is True
    assert bericht["anzahl"] == 1
    assert bericht["probleme"] == []
    assert "BESTANDEN" in text
    assert export.read_bytes() == vorher


def test_exportpruefung_meldet_fehlende_datei(tmp_path):
    bericht = lernzyklus.pruefe_export(tmp_path / "fehlt.jsonl")
    assert bericht["gueltig"] is False
    assert bericht["probleme"] == ["Exportdatei wurde nicht gefunden."]


def test_exportpruefung_meldet_malformed_json_und_pflichtfelder(tmp_path):
    export = tmp_path / "export.jsonl"
    export.write_text('{"id":"ok"}\n{kaputt}\n', encoding="utf-8")
    bericht = lernzyklus.pruefe_export(export)
    assert bericht["gueltig"] is False
    assert any("Pflichtfelder fehlen" in problem for problem in bericht["probleme"])
    assert any("ungültiges JSON" in problem for problem in bericht["probleme"])


def test_exportpruefung_meldet_doppelte_ids_paare_und_widersprueche(tmp_path):
    export = tmp_path / "export.jsonl"
    basis = {
        "id": "lz-1", "fehler": "Derselbe Fehler", "korrektur": "Korrektur A",
        "quelle": "manuell", "freigegeben_zeit": "2026-10-24",
    }
    zweiter = {**basis, "id": "lz-1", "fehler": " derselbe   FEHLER ", "korrektur": "korrektur a"}
    dritter = {**basis, "id": "lz-3", "korrektur": "Korrektur B"}
    export.write_text("\n".join(json.dumps(item, ensure_ascii=False) for item in (basis, zweiter, dritter)) + "\n", encoding="utf-8")

    bericht = lernzyklus.pruefe_export(export)
    assert bericht["gueltig"] is False
    assert any("doppelte ID" in problem for problem in bericht["probleme"])
    assert any("doppeltes Fehler/Korrektur-Paar" in problem for problem in bericht["probleme"])
    assert any("Widersprüchliche Korrekturen" in problem for problem in bericht["probleme"])


def test_exportpruefung_befehl_ist_nur_lesend(tmp_path, monkeypatch):
    export = tmp_path / "export.jsonl"
    export.write_text("nicht-json\n", encoding="utf-8")
    monkeypatch.setattr(lernzyklus, "EXPORT_DATEI", export)
    vorher = export.read_bytes()
    result = tet_core.handle_command(
        "/lernen export-pruefen",
        context={"settings": {"auto_tools": False, "auto_memory": False}},
    )
    assert "NICHT BESTANDEN" in result.text
    assert "nur; Datei" in result.text or "nur" in result.text
    assert export.read_bytes() == vorher
