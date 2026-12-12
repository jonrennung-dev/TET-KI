# Walkthrough WP1 – Nutzerdaten- und Modell-Schreibschutz

Datum: 2026-10-17

## Umfang und Sicherung

- Freigegebenes Arbeitspaket WP1 umgesetzt; kein Training, kein Checkpoint-Aktivieren, kein Download und kein Netzwerkzugriff.
- Arbeitsbasis: HEAD `7398139e1e6d3932c04f83766134969990aa5811`, lokaler Checkpoint-Tag `pre-wp1-20261017`.
- Vorher/nachher SHA-256-Prüfung für zehn geschützte Nutzerdaten-, Tokenizer- und Modellartefakte: alle zehn unverändert. Hashwerte werden nicht im Bericht gespeichert.
- `config/settings.example.json` enthält einen leeren Kontakt; der private, ignorierte `config/settings.json`-Kontakt blieb gültig. Werte wurden weder ausgegeben noch protokolliert.

## Nutzerdaten und Git

- `.gitignore` ignoriert `einstellungen.json`, `gedaechtnis.json`, `wissen.txt`, den generierten `wissen_2gb.txt`-Korpus und Kandidaten-Checkpoints.
- `einstellungen.json`, `gedaechtnis.json` und `wissen.txt` wurden mit `git rm --cached` aus dem Index entfernt. Die lokalen Dateien existieren weiterhin byteidentisch.
- Die Git-Historie wurde nicht umgeschrieben. Frühere Versionen der Dateien können daher weiterhin in älteren Commits stehen.
- `config/settings.example.json` blieb wegen des vorhandenen uncommitteten Nutzerstatus ungestaged. Die aktuelle Datei ist bereits auf einen leeren Kontakt bereinigt; sie wurde nicht in einen Commit aufgenommen.

## Modell-Schreibschutz

- Hintergrundtraining ist im Code-Default deaktiviert. Der aktuelle lokale Schalter war ebenfalls AUS.
- RNN-Training über `build_model` schreibt in `candidates/`; die Originaldatei `modell.json` ist als Save-Ziel gesperrt. Dauertraining verwendet über alle Zyklen denselben Kandidaten.
- Pure-Transformer-Training verwendet bei vorhandenem Original einen neuen Kandidatenpfad. Bei Probeverlust über 8,0 wird abgebrochen; der Originalcheckpoint wird nicht gelöscht oder überschrieben.
- Torch-Trainingspfade verwenden Kandidatenausgaben. `--resume` trennt Quellcheckpoint und Ausgabe; vorhandene Ausgabeziele werden abgelehnt.
- Direkte Transformer-Save-APIs lehnen bestehende Zieldateien ab.
- Kandidaten wurden in diesem Lauf nicht erzeugt und kein Modell wurde trainiert. Beim versteckten UI-Smoke wurde das Legacy-RNN nur in den Arbeitsspeicher geladen; Torch-Checkpoints wurden nicht geladen. Alle überwachten Gewichtsdateien blieben byteidentisch.

## Tests und Prüfungen

- Fokussuite `py -3.13 -m pytest tests/test_lokale_ki.py -q`: **29 passed, 6 subtests passed**.
- Volltest `py -3.13 -m pytest -p no:cacheprovider --basetemp daten/gesammelt_test/wp1_test_temp/pytest_final tests -q`:

```text
................uuuu..................uu.......................................................... [ 91%]
.........                                                                                          [100%]
101 passed, 6 subtests passed in 3.07s
```

- Temporäre Testdateien lagen unter dem ignorierten `daten/gesammelt_test/`-Pfad. Die SHA-256-Prüfung bestätigte alle zehn geschützten Dateien unverändert.
- Versteckter Tk-Start-Smoke: UI initialisiert, Hintergrundtraining blieb aus; das Fenster wurde direkt zerstört, ohne den Speichern-/Schließen-Handler auszuführen.
- Pylance-/Dateidiagnosen für die geänderten Python-Dateien: keine Fehler.
- Kein Screenshot aufgenommen: keine sichtbare UI-Änderung; der Smoke-Test lief absichtlich versteckt.

## Git-Status

Die Index-Entfernungen der drei Nutzerdaten-Dateien sind vorgemerkt, nicht committet. `.gitignore`, Modellschutz-Code, Tests und Dokumentation sind geändert. `config/settings.example.json` bleibt als bestehende Nutzeränderung separat und ungestaged. Es wurde kein Commit erstellt.
