# Walkthrough M4 – KI-Verbesserungen

Datum: 2026-10-18
Implementierungs-Commit: `55f7291` (feat(ki): M4 umsetzen – Quellen-Tags, Modellverwaltung, Langzeitgedächtnis und Lernregeln)
Meilenstein: M4 laut `docs/tasks.md` (einschließlich M4a und M4b). Nichts wurde gelöscht oder ersetzt.

## 1. M4a – Quellen-Tags fließen durch `tet_core`

**Änderungen**

- `vektor_gedaechtnis.py`: neue statische Hilfsmethode `_mit_quellenangabe()`; `beste_antwort()` hängt die tatsächlich verwendeten Quellen als `[Quelle: …]`-Tag an (auch beim kombinierten zweiten Treffer). Die Quellen-Metadaten (u. a. `daten/gesammelt/wissen_gesammelt.jsonl`) waren bereits im Index vorhanden, wurden aber verworfen.
- `ki.py`: neue Hilfsfunktion `_mit_quelle()`; `learned_answer()` liefert Tags in allen Pfaden: Profil (`gedaechtnis.json`), bestätigtes Wissen (`gelernt.txt`), Zeilen-Fallback (`wissen.txt`). Der Vektor-Pfad liefert den Tag bereits aus `beste_antwort()`.
- `tests/test_eval_v2.py`: Die Ausgangs-Assertion `assertNotIn("[Quelle:", …)` (Ausgangswert 0/25) wurde durch `assertIn("[Quelle: fixture://tet/neralith]", …)` ersetzt – der Tag kommt jetzt aus dem Antwortpfad selbst, nicht aus dem Eval.

**Verifikation (Fixture-Tests)**

- `tests/test_m4_ki.py::test_retrieval_answer_carries_source_tag_via_core` – Antwort über `handle_command` enthält `[Quelle: wissen.txt]`.
- `tests/test_m4_ki.py::test_profile_answer_carries_memory_source` – Profilantwort enthält `[Quelle: gedaechtnis.json]`.
- `tests/test_m4_ki.py::test_keyword_fallback_carries_source_tag` – Fallback enthält `[Quelle: wissen.txt]`.
- `tests/test_eval_v2.py::test_collected_fixture_uses_local_vector_retrieval_and_source` – Fixture-Antwort enthält den Fixture-Quellen-Tag.

**Eval-Vergleich (Ausgangswert `eval/baseline_v2b.json` vs. M4-Lauf `eval/laeufe/20261018_172238_485500_v2.json`)**

| Kategorie | v2b Treffer | M4 Treffer | v2b Quellen-Tags | M4 Quellen-Tags |
|---|---:|---:|---:|---:|
| wissen_woertlich (25) | 18 | 0 **¹** | 0/25 | 0/25 **¹** |
| wissen_umformuliert (25) | 12 | 0 **¹** | 0/25 | 0/25 **¹** |
| gesammelt_fixture (25) | 24 | 24 | 0/25 | **25/25** |
| unbeantwortbar (25) | 22 | 25 | – | – |
| smalltalk (25) | 25 | 25 | – | – |
| befehl (25) | 22 | 23 | – | – |
| **Gesamt** | **123/150** | **97/150** | | |

¹ Dieser Worktree enthält `wissen.txt`/`gelernt.txt` und `.pt`-Checkpoints nicht (gitignore, lokale Dateien der Hauptinstallation). Die Wissenskategorien und der Validierungsverlust sind hier daher **nicht vergleichbar** mit der Baseline; das trifft den M4a-Mechanismus nicht. Der Kern-Nachweis steht mit den Fixture-Fixtures: **Quellen-Tags 0/25 → 25/25** bei unverändertem Trefferergebnis (24/25, der Fall G010 fehlte bereits in v2b). Erfolgskriterium E4 („Quellen-Tag separat messen") ist damit für den gemessenen Pfad erfüllt.

- Antwortzeit: Ø 463,72 ms, Median 1,25 ms, p95 2,19 ms (Max 35,6 s: einmaliger Modell-Ladevorgang des bibliotheksfreien Transformers).
- Validierungsverlust: `{"error": "Kein PyTorch-Modell unter engine_modelle gefunden"}` – erwartet, siehe ¹.
- Die Baselines `eval/baseline.json`, `eval/baseline_v2.json`, `eval/baseline_v2b.json` wurden **nicht** verändert.

## 2. M4b – Lokale Modellverwaltung (`core/modelle.py`, `/modell`)

- **Inventar** unterscheidet `checkpoint` (engine_modelle/tet_*.pt), `kandidat` (candidates/), `sicherung` (*.pt.backup*), `rolle` (Rollenprofil ohne eigene Datei) und `daten` (sprach_transformer.json, modell.json).
- **Rollenprofile** `schnell`/`standard`/`stark` sind reine Vorauswahlen mit Checkpoint-Reihenfolge; **automatische Auswahl nach Aufgabe** (`/modell auto <aufgabe>`, Aufgaben: z. B. antwort, schnell, komplex, code, training) und **manuelle Überschreibung** (`/modell setzen <größe|rolle>`, `/modell zurücksetzen`) in `config/settings.json` unter `modell_override` – die Überschreibung schlägt die Automatik immer (Test: `test_automatische_auswahl_und_manuelle_ueberschreibung`).
- **`ki.torch_generate()`** nutzt die Verwaltung als erste Wahl (ohne Überschreibung identisch zur bisherigen Reihenfolge medium→small→nano, dadurch kein Verhaltenbruch).
- **Installation nur bestätigt:** `/modell laden <pfad> [name]` läuft über `GLOBAL_SECURITY.confirm_action()`; ohne Callback bzw. ohne Bestätigung passiert nichts; Quelle muss innerhalb des Projektordners liegen; **Überschreiben bestehender Originalgewichte ist technisch ausgeschlossen**; es gibt keinen automatischen Download und keine automatische Aktivierung (`test_modell_laden_verlangt_bestatigung_und_schont_originale`).
- **Eval- und Ressourcenmessung:** `/modell status` zeigt aktive Auswahl, Überschreibung, Rolle, Gerät (torch/CUDA-Build), GPU, den jüngsten Lauf aus `eval/laeufe/` (nur lesend) sowie vorhandene Checkpoints (`test_modell_status_zeigt_auswahl_eval_und_geraet`).
- **GPU bevorzugen, CPU-Fallback getestet:** `get_device()` (ki_engine_torch) mit mocks geprüft – CUDA wird bevorzugt, ohne CUDA fällt es sauber auf CPU zurück (`test_get_device_bevorzugt_gpu_und_faellt_auf_cpu_zurueck`).

## 3. Automatisches Langzeitgedächtnis mit Geheimnisfilter

- `gedaechtnis.lerne_aus_nachricht()` war bislang nirgends aufgerufen. `handle_command()` ruft sie jetzt für **normale Nachrichten** (keine Slash-Befehle) auf, meldet den Erwerb sichtbar im Denkschritt („Lokales Langzeitgedächtnis: …") und ist über die Einstellung `auto_memory` (Standard AN) abschaltbar (`test_auto_memory_merkt_fakten_mit_denkschritt`, `test_auto_memory_laesst_sich_abschalten`).
- **Geheimnisse werden vor der Aufnahme ausgeschlossen:** neue Funktionen `enthaelt_geheimnis()` und `GEHEIMNIS_MUSTER` in `gedaechtnis.py` (Passwort/API-Key/Token/Bearer-Muster, inkl. „mein Passwort lautet …"); betroffene Nachrichten werden gar nicht gespeichert, auch nicht teilweise (`test_geheimnisse_landen_nicht_im_langzeitgedaechtnis`).
- **Anzeigen, Bearbeiten, Korrigieren, Löschen** bestand bereits aus M3 und ist weiterhin verfügbar: `/gedaechtnis liste | fakt|notiz bearbeiten|löschen … | undo` in `tet_core` (mit Bestätigung + Undo) und der Gedächtnis-Dialog der UI; Nachweis: `tests/test_tet_core.py::test_memory_view_masks_secrets_and_edits_require_confirmation_and_undo` und `tests/test_ui.py::test_memory_dialog_uses_core_and_closes_cleanly` laufen weiter grün.

## 4. Dynamische Lernregeln, Feedback und Fehleranalyse (`core/lernregeln.py`)

- `/regel [liste|hinzufügen <text>|entfernen <id>]` speichert Regeln lokal in `config/learned_rules.json`; **genutzt** werden sie im sichtbaren automatischen Analyse-Report (`build_automatic_analysis_report` ergänzt eine Zeile „Lernregeln: …"), aber **nicht** im Generierungsprompt (sonst wäre jede Eval-Vergleichbarkeit verfälscht – Annahme, siehe tasks.md).
- `/bewertung [gut|schlecht|status]` protokolliert Feedback der letzten KI-Antwort in `daten/feedback.jsonl`; Fehler aus PC-Steuerung, Websuche, Sprachausgabe und Engine-Training laufen maskiert ins `daten/fehlerprotokoll.jsonl` (vier Aufrufstellen in `tet_core`).
- Maskierung: Passwörter/API-Schlüssel stehen als `[maskiert]` im Protokoll (`test_bewertung_protokolliert_maskiert_und_zaehlt`, `test_pc_fehler_wird_maskiert_lokal_protokolliert`).
- **Keine automatische Gewichtsänderung:** `test_keine_gewichtsveraenderung_durch_m4_funktionen` hashst `bpe_vocab.json`, `engine_modelle/sprach_transformer.json` und alle `engine_modelle/*.pt*` vor und nach Regeln-, Feedback-, Fehler- und Modellstatus-Aufrufen – unverändert (SHA-256).

## 5. Prüfungen und Messwerte

### 5.1 Token-Abdeckung (Aufgabe: prüfen, nur mit Eval-Vergleich ändern)

Gemessen mit `BPETokenizer.load()` (`bpe_vocab.json`) und `_collect_tokenizer_corpus()`:

| Messung | Ergebnis |
|---|---|
| Vokabulardatei | **325 Einträge, 180 Merges** |
| Trainierungsnahes Korpus (README.md, code_daten, Unterhaltungen …) | 73.218 Zeichen → 58.204 Tokens, davon 5.116 `<unk>` = **8,79 % unk-Quote**, Kompaktfaktor 1,26 |
| `eval/heldout_v2.txt` | 821 Zeichen → 539 Tokens, **0 `<unk>` = 100 % Abdeckung** |

**Befund:** Die v1-Angabe „647 Tokens" (`implementation_plan.md`) lässt sich mit der aktuellen `bpe_vocab.json` nicht bestätigen; die Datei enthält 325 Einträge. Eine Änderung am Vokabular wurde **nicht** vorgenommen (Regel: nur mit Eval-Vergleich). Die unk-Quote von 8,79 % im vorallem Code-lastigen Korpus ist als Ausgangswert notiert und ungeklärt, ob ein größeres Vokabular per Eval gewinnt – das wäre eine Rückfrage.

### 5.2 Val-Split beim Training (Aufgabe: prüfen)

- `torch_transformer.py` `TETTransformer.train()` (ab Zeile 292): **kein Val-Split** – das gesamte tokenisierte Korpus wird in Chunks aufgeteilt und vollständig trainiert (Zeilen 314–336); `best_loss` trackt den *Trainings*-Loss.
- `train_torch.py` `load_text_corpus()` (Zeilen 69–130): liest `wissen.txt`/`gelernt.txt` vollständig; es gibt **keinen Ausschluss einer Held-out-Datei**.
- Eval v2 misst ausschließlich auf separater Datei `eval/heldout_v2.txt` (`run_eval.py` Zeilen 401–402) – dieser Pfad trainiert nichts.
- **Warnbefund:** der v1-Eval-Pfad (`heldout_path=None`) bildet die Val-Menge als „jede 5. Zeile von `wissen.txt`" (`run_eval.py` Zeile 228) – diese Zeilen sind zugleich Trainingsdaten; ein v1-Val-Loss wäre damit verfälscht. Eval v2 nutzt diesen Pfad nicht.
- **Überlappung Held-out ↔ Trainingskorpus:** Stichprobe der 9 langen Held-out-Sätze gegen die hier vorhandenen Kandidaten (`README.md`, `soup_training_corpus.txt`, `code_daten/`): **0 Treffer**. `wissen.txt`, `gelernt.txt`, `gespraeche.txt` fehlen in diesem Worktree (gitignore) – die Gesamtüberlappung ist damit **ungeprüft** und muss in der Hauptinstallation nachgeholt werden.

### 5.3 GPU / CUDA (Aufgabe: nur vorschlagen)

- `nvidia-smi --query-gpu=name,driver_version,memory.total`: **Quadro T2000 with Max-Q Design, Treiber 581.95, 4096 MiB** – GPU physisch vorhanden.
- `torch 2.10.0+cpu`, `torch.version.cuda = None`, `torch.cuda.is_available() = False` → **aktiv läuft TET auf der CPU**; `get_device()` liefert korrekt `cpu`.
- **Vorschlag (braucht ausdrückliche Freigabe, wurde NICHT ausgeführt):** Wechsel auf eine CUDA-fähige torch-Variante, danach erst `get_device()`/Training neu messen. Der Status von `/modell status` meldet dies mit dem Wortlaut „nur nach ausdrücklicher Freigabe installieren und danach erst messen" (`test_gpu_fund_wird_nur_vorgeschlagen`).

## 6. Testausgabe und Laufwerkzeuge

- Grundlage vor M4: `python -m pytest tests/ -q` → **124 passed, 6 subtests**.
- Nach M4: `python -m pytest tests/ -q` → **142 passed, 6 subtests** (18 neue M4-Tests in `tests/test_m4_ki.py`).
- `git diff --check`: keine Meldungen.
- Eval-Lauf: `python eval/run_eval.py --v2` → `eval/laeufe/20261018_172238_485500_v2.json` (kein `--als-baseline`, Baselines unangetastet).
- In dieser Umgebung wurde PySide6 nachinstalliert (war in `requirements.txt`, lokal nicht vorhanden); das ist eine Umgebungsänderung, keine Dateiänderung.

## 7. Annahmen und Umgebungshinweise

- `auto_memory` ist über `config/settings.json` bzw. den Kontext abschaltbar; ein eigener UI-Schalter war für M4 nicht gefordert (Einstellungsfläche gehört zu M6/M3-Altbestand).
- Lernregeln wirken im sichtbaren Analyse-Report, nicht im Generierungsprompt (siehe 4).
- Dieser Worktree hat keine lokalen Modell-/Wissensdateien; Wissenskategorien des Eval-Vergleichs und der Val-Loss sind daher hier nicht belastbar (siehe 1 und 5.2).
- Keine Dateien gelöscht oder ersetzt; Altcode bleibt unberührt.

## 8. Offene Punkte für die Freigabe

1. **CUDA-Variante von torch** auf der Quadro T2000: Einbau und Nachmessung nur nach ausdrücklicher Freigabe (Paketwechsel, große Änderung).
2. **Tokenizer-Vokabular**: 325 statt der dokumentierten 647 Einträge; unk-Quote 8,79 % – Vergrößerung nur nach Freigabe und mit Eval-Vergleich.
3. **Val-Split-Überlappung** mit `wissen.txt`/`gelernt.txt` in der Hauptinstallation prüfen (hier nicht möglich).
4. Nächster Meilenstein: **M5 – Gesten und Deck** – beginne ich erst nach deiner ausdrücklichen Freigabe.


