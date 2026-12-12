# Walkthrough M2 – Quellen und Sammler

Datum: 2026-10-16

## Datenschutz und Checkpoint

- `config/settings.json` wurde mit `git ls-files` geprüft und war nicht getrackt. `git rm --cached` war deshalb nicht erforderlich; die Datei und ihr Wert sind nicht in einem Commit enthalten.
- `.gitignore` enthält `config/settings.json`, `daten/gesammelt_test/` und `engine_daten/synthetische_daten_gui.json`.
- `config/settings.example.json` enthält `sammler_kontakt` leer.
- Das Kontaktformat wurde lokal geprüft; der Wert wurde nicht ausgegeben oder protokolliert.
- Vor dem ersten Netzwerkzugriff wurde Checkpoint `8008203` (`Checkpoint vor Quellenprüfung`) erstellt. Die gestagte Dateiliste enthielt weder die Settings-Datei noch die synthetische GUI-Datendatei.
- Der einzige externe Zugriff in diesem Lauf waren HEAD-Anfragen für die Quellen und die erforderlichen Robots.txt-Prüfungen. Es wurden keine Seiteninhalte gesammelt.

## Pipeline und Abrufschutz

- `run_collection_cycle` nimmt `storage_dir`, `raw_html_dir` und `source_ids` an. Standardpfade bleiben erhalten; das Ergebnis enthält `quellen_statistik` je Quelle.
- Ohne explizite IDs wählt der Lauf nur `wiki_kuenstliche_intelligenz`, `wiki_maschinelles_lernen`, `wiki_neuronales_netz`, `wiki_python` und `wiki_transformer`.
- Der harte Abrufzähler verhindert einen sechsten Seitenabruf und weist die übrigen Statistiken mit `seitenlimit` aus.
- Index-Testdaten werden über einen gepatchten `GESAMMELT_DATEI`-Pfad unter einem temporären `daten/gesammelt_test/` gelesen. Der Test prüft, dass keine Kopie nach `daten/gesammelt/` entsteht.
- Der Extraktor überspringt ausgeschlossene DOM-Bereiche per Tiefenzählung, Referenzabschnitte bis zur nächsten Überschrift gleicher oder höherer Ebene und Absätze mit weniger als 12 % sprachspezifischen Stoppwörtern.

## Quellenprüfung

Die 14 zusätzlichen, bereits konfigurierten URLs wurden am 2026-10-16 per HEAD mit Robots-Prüfung, mindestens zwei Sekunden Abstand je Host und maximal zehn Sekunden Timeout geprüft. Alle antworteten mit HTTP 200 und ohne Redirect:

| Quellen-ID | HEAD |
|---|---:|
| `wiki_deep_learning` | 200 |
| `wiki_reinforcement_learning` | 200, kein Redirect |
| `wiki_convolutional_neural_network` | 200 |
| `wiki_computerlinguistik` | 200 |
| `wiki_informatik` | 200 |
| `wiki_betriebssystem` | 200 |
| `wiki_algorithmus` | 200 |
| `wiki_datenbank` | 200 |
| `wiki_kryptographie` | 200 |
| `wiki_internet` | 200 |
| `wiki_sonnensystem` | 200 |
| `wiki_dna` | 200 |
| `wiki_relativitaetstheorie` | 200 |
| `wiki_photosynthese` | 200 |

Der fehlende Eintrag `wiki_generative_adversarial_network` wurde per HEAD mit HTTP 404 geprüft und anschließend mit `aktiv: false` ergänzt, nicht gelöscht. Die Konfiguration enthält nun 20 Einträge, davon 19 aktiv.

## Bericht – Eval und Commit

Die drei nicht bestandenen Befehlsfälle aus `eval/baseline_v2b.json`:

- **B018** `/sprachtransformer Sprachtransformer prueft lokale Modelle` – Antwort: „Keine verlässliche lokale Fortsetzung gefunden. Trainiere den Transformer mit mehr passenden Beispielen.“ Grund: Das erwartete Stichwort `sprachtransformer` fehlt in der Antwort.
- **B019** `/analyse Ein zweiter lokaler Prüftext.` – Antwort: „Analyse: Sprache: Deutsch | Zeichen: 29 | Wörter: 4 | Sätze: 1 | Verschiedene Wörter: 4 | Ø Wortlänge: 6.2 | Lesezeit: ~1s“. Grund: `sätze` wurde gefunden, das ebenfalls erwartete `gespeichert` fehlt.
- **B025** `/engine synth 2` – Antwort: „Engine-Daten erzeugt und gespeichert: 2 Beispiele je Kategorie in engine_daten\synthetische_daten_gui.json.“ Grund: `beispiele` wurde gefunden, das erwartete `synthetisiert` fehlt; die Antwort verwendet stattdessen `erzeugt`.

Commit `f331710` änderte in `ki.py` die Smalltalk-Erkennung für TET-Identitätsfragen, normalisierte Satzzeichen vor der Klassifikation und Antwortauswahl und änderte die Selbstbeschreibung von „Lokal“ zu „TET“. `ki.py` wurde in diesem Arbeitsschritt nicht verändert.

## Offline-Prüfung und Ergebnis

Ein gespeichertes Roh-HTML war im Workspace nicht vorhanden; unter `daten/` gab es kein Verzeichnis, und die gefundenen HTML-Dateien waren Codebeispiele. Daher konnte die geforderte Messung auf echtem gespeicherten Roh-HTML nicht ausgeführt werden.

Als reproduzierbarer Offline-Probevergleich wurde dieselbe verschachtelte HTML-Fixture mit dem Pipeline-Code aus Checkpoint `8008203` und dem aktuellen Code geparst: vorher 0 Absätze, nachher 2. Das ist ein Fixture-Ergebnis, kein Messwert eines gespeicherten Quellartikels.

Fokustest: `py -3.13 -m pytest tests/test_sammler.py -q` – 23 passed.
Volltest: `py -3.13 -m pytest tests -q`:

```text
.............uuuu....................................................... [ 75%]
......................                                                   [100%]
90 passed, 4 subtests passed in 2.83s
```

Pylance bestätigte Kompatibilität an allen sieben Aufrufstellen; `pipeline.py` hatte keine Diagnosen oder Syntaxfehler. Es gab keine UI-Änderung, daher keinen UI-Screenshot.

Offen bleibt ausschließlich der Vorher/Nachher-Lauf auf einem echten gespeicherten Roh-HTML. Ein inhaltlicher Live-Sammellauf wurde nicht ausgeführt und bleibt separat freigabepflichtig.
