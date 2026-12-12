# Walkthrough Runde 2b

> Stand: 14.10.2026. Regeln gemäß `AGENTS.md`. Keine Datei gelöscht. Keine vorhandene `eval/baseline*.json` überschrieben. Keine neue Oberfläche begonnen.

## Eval v2b

Der Standardlauf von `eval/run_eval.py` schreibt nach `eval/laeufe/<zeitstempel>_v1.json` bzw. `_v2.json`. Nur `--als-baseline` erzeugt eine Baseline; Dateieröffnung erfolgt exklusiv und bricht ab, wenn das Ziel bereits existiert. `eval/baseline_v2.json` wurde nicht geändert. Der ausdrückliche Aufruf

```text
py -3.13 -m eval.run_eval --v2 --als-baseline --baseline-name baseline_v2b.json
```

erstellte die neue `eval/baseline_v2b.json`. HTTP-Zugriff war beim Eval-Lauf nicht beteiligt. Die 150 Eval-Fragen sind als exakte Zeichenketten eindeutig; Deutschvarianten `heißt` und `heisst` bleiben eigene Fälle. Bei mindestens zwei erwarteten Stichwörtern werden mindestens zwei Treffer verlangt.

| Kategorie | Alte v2 | Runde 2b | Quellen-Tags v2b |
|---|---:|---:|---:|
| Wissen wörtlich | 23/25 | 18/25 | 0/25 |
| Wissen umformuliert | 14/25 | 12/25 | 0/25 |
| Gesammelte Fixtures | 25/25 | 24/25 | 0/25 |
| Unbeantwortbar | 22/25 | 22/25 | 0/0 |
| Smalltalk | 21/25 | 25/25 | 0/0 |
| Befehle | 25/25 | 22/25 | 0/0 |
| **Gesamt** | **130/150** | **123/150** | **0/25 erforderliche Fixture-Tags** |

Die frühere Zeile „Fixtures 25/25 inklusive Quelle“ war ein Artefakt: Eval v2 hängte `[Quelle: …]` selbst an die Fixture-Antwort an. Runde 2b stellt die Fixture-Suche über einen isolierten lokalen Vektorindex `tet_core.handle_command` bereit und zählt nur Tags, die aus diesem Pfad zurückkommen. Die 0/25-Quote ist der Ausgangswert für M4a. Task 2f lautet nun: „Index: erledigt. Antwort mit Quellenangabe über tet_core: offen (M4a).“

Die neue Trefferregel senkte die Gesamtzahl von 130/150 auf 123/150. Metriken je Kategorie, Pfad und Quellenpflicht stehen vollständig in `eval/baseline_v2b.json`. Held-out-Loss und Perplexity wurden erneut auf derselben lokalen Fixture/Modellkonfiguration ermittelt: Loss 4,3368, Perplexity 76,46; 256 Tokens auf `tet_medium.pt` (CPU).

## M1-Befehlsparität

`docs/befehle_paritaet.md` dokumentiert für die alten Checklisten-Befehle Altverhalten samt Zeile, Core-Verhalten und Tests. Geschlossen wurden die Funktionslücken bei Code-Hybridsuche, persistenter Synthese, RL, echtem Engine-Training, begrenztem explizitem Engine-Webabruf, vollständigem Profiltext, `/sprich` und Smalltalk-Namensformen.

- `/engine train 1` wurde tatsächlich ausgeführt. `tests/test_tet_core.py::test_engine_train_runs_pipeline` verwendete nur temporäre Checkpointdateien und bestätigte Modell- und Statusdatei.
- `/engine web` ist ausschließlich mit gemocktem HTTP getestet: vollständige HTTP(S)-URL, 10-s-Timeout, kein Speichern. Kein Live-Aufruf.
- Der erste vollständige v2b-Messlauf führte B025 (`/engine synth`) noch mit dem damaligen Projekt-Datenspeicher aus und erzeugte `engine_daten/synthetische_daten_gui.json`. Diese Datei wurde nicht gelöscht oder verändert und wird nicht in Commits aufgenommen. Seitdem isoliert der Eval-Runner solche Befehle in temporärem `DATA_STORAGE`; `test_synthetic_command_does_not_touch_project_data` besteht.
- `/engine synth` speichert nach erfolgreichem Schreibvorgang Arithmetik-, Logik- und Grammatikdaten; Fehler meldet es ohne Erfolgsbehauptung.
- `/code generiere` gibt lokale Hybrid-Snippets aus, nicht neu generierten Modellcode.
- Beide Varianten „Wie heißt/heisst du“ einschließlich Fragezeichen sind Smalltalk und TET nennt sich TET.
- Nicht unterstützte Engine-Aktionen melden „noch nicht verfügbar“.

## Prüfungen

- `py -3.13 -m pytest tests -q`: **81 passed, 4 subtests passed**.
- Core-/Sammler-/Eval-Import sowie lokaler `/hilfe`-Smoke: erfolgreich.
- `git diff --check`: erfolgreich; verbleibende Meldungen betreffen nur LF/CRLF-Konvertierung.
- Alle HTTP-Aufrufe in Tests sind gemockt. Das M2-Live-Sammeln bleibt freigabepflichtig.
- Keine Dateien gelöscht. Die PySide6-GUI wurde weder begonnen noch gestartet.

## SmolLM2-/Hugging-Face-Audit

Nur berichtet; keine Fundstelle, Konfiguration, Gewichtedatei oder Trainingsdaten wurden geändert.

| Fundstelle | Zweck und Laufzeit | Abstammung / Daten |
|---|---|---|
| `soup_pretrain.yaml:1,4,24` | Konfiguration benennt `HuggingFaceTB/SmolLM2-135M`, Backend `transformers` und Ausgabeordner. Kein Projekt-Python importiert oder lädt diese Konfiguration. Ein externes Trainingswerkzeug, das sie ausführt, würde jedoch das angegebene Basismodell benötigen. | Der YAML-Eingabekorpus ist `soup_training_corpus.txt`. Die Dateien belegen nicht, ob dessen Text vorher aus einem Modell generiert wurde. |
| `soup_runs/smollm2-135m-tet/README.md:2,4,6,9,15,17,18,43,56,59` | Model-Card-Metadaten, Verweise und Frameworkhinweise. Zeile 23 enthält ein `from transformers import pipeline`-Beispiel im README; es wird nicht von TET importiert oder ausgeführt. | README bezeichnet den Run als SmolLM2-Finetuning mit TRL/SFT. |
| `soup_runs/smollm2-135m-tet/adapter_config.json:6` und `checkpoint-200/adapter_config.json:6`, `checkpoint-300/adapter_config.json:6`, `checkpoint-367/adapter_config.json:6` | Adapter-Metadaten verweisen auf den Basismodellnamen; keine TET-Laufzeit lädt diese JSON-Dateien. | Zugehörige `adapter_model.safetensors`-Dateien sind LoRA-Gewichte und laut Konfiguration/README vom SmolLM2-Basismodell abgeleitet. |
| `soup_runs/smollm2-135m-tet/tokenizer.json:36158` und je dieselbe Zeile in `checkpoint-200/tokenizer.json`, `checkpoint-300/tokenizer.json`, `checkpoint-367/tokenizer.json` | Das Wort `transformers` ist ein Eintrag im Tokenizer-Vokabular, kein Python-Import. TET-Code lädt diese Dateien nicht. | Run-Artefakte; die exakte Tokenizer-Herkunft ist durch den einzelnen Vokabulareintrag nicht beweisbar. `tokenizer_config.json` klassifiziert den Artefakt-Tokenizer als `GPT2Tokenizer`. |
| `soup_runs/smollm2-135m-tet/training_args.bin` und `checkpoint-200/training_args.bin`, `checkpoint-300/training_args.bin`, `checkpoint-367/training_args.bin` | Binäre Trainingsmetadaten ohne Textzeilennummer; Suchbegriffe tauchen in den gespeicherten Argumenten auf. Keine Projekt-Laufzeit liest diese Dateien. | Run-/Trainingsartefakte; genaue Argumentwerte wurden hier nicht dekodiert. |
| `soup_runs/smollm2-135m-tet/checkpoint-200/README.md:2,6,9`, `checkpoint-300/README.md:2,6,9`, `checkpoint-367/README.md:2,6,9` | Kopierte Model-Card-Angaben zu Basismodell und Transformers/TRL. Nur Hinweise/Metadaten. | Bestätigen die deklarierte Adapter-Abstammung, sind kein Laufzeitimport. |
| `transformer-status` | Die Teilzeichenkette „transformers“ steht in einem UI-Statussatz über TETs eigenen Sprachtransformer. | Kein Hugging-Face-Bezug, keine externe Modellinitialisierung. |

Im Projektcode und in Trainingsskripten wurde kein `from_pretrained`, `hf_hub`, `from transformers`, `import transformers` oder SmolLM2-Ladeaufruf gefunden. Die Model-Card enthält ein Beispiel für `transformers.pipeline`, aber nur als Dokumentation. Im Run-Ordner liegen SmolLM2-Adaptergewichte; das ist eine dokumentierte externe Modellabstammung, aber kein Nachweis, dass TET sie lädt. Die Provenienz des lokalen Korpus `soup_training_corpus.txt` ist aus den geprüften Projektmetadaten nicht vollständig bestimmbar. Entscheidung bleibt beim Nutzer.

## Geänderte Dateien und Commits

Die Änderungen sind in vier Commits gruppiert: (a) M1/Core, PC und Tests; (b) Sammler samt Quellen/Test; (c) Eval v2/v2b und Tests; (d) `docs/`, inklusive dieses Walkthroughs und `befehle_paritaet.md`. Regeln aus Runde 2 bleiben in ihrem separaten Regel-Commit. Tag `runde2-fertig` wird nach den vier Commits gesetzt.

Gelöschte Dateien: keine. `engine_daten/synthetische_daten_gui.json` bleibt als erzeugte Nutzerdatendatei erhalten und ist nicht Teil der Commits.
