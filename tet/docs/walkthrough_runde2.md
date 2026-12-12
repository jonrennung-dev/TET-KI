# Walkthrough Runde 2

> Stand: 13.10.2026. Nach diesem Walkthrough wird gestoppt und auf ausdrückliche Freigabe gewartet.

## Ergebnis

### Regeln und Plan

- Regeln in `AGENTS.md` vereinigt; `.agents/rules/projektregeln.md` enthält nur `Maßgeblich ist AGENTS.md.`. Regel-Commit: `0fc7b2c` (`Regeln in AGENTS.md zusammenführen`).
- `docs/plan.md` und `docs/tasks.md` enthalten v2-Änderungen sowie Architektur/Datenfluss, KI- und Brahma-Tabellen, Deck-Rendering, 26 Gesten-Proben und vollständige Altfeld-Checkliste.
- Die ursprünglichen v1-Dateien unter `docs/` und der historische M1-Walkthrough waren nicht vorhanden. `implementation_plan.md` und `task_list.md` im Projektstamm wurden als inhaltliche v1-Ersatzquellen verwendet. `docs/walkthrough_m1.md` ist ein neuer Nachweis aus aktuellen Läufen, keine Rekonstruktion früherer Resultate.
- Planentscheidungen enthalten M6 inklusive Plugin-Grenzen, Boot-Sentry, Diagnose, Clipboard-Sentry und regelbasierter Selbstheilung; M7 ist nur nach Rückfrage, Paketierung ist M8. Browserautomation ist zurückgestellt, Cloud-Integration ausgeschlossen.

### M1-Nachprüfung

- `pc_steuerung._confirm_or_deny` liest `allow_all_pc_actions` nicht mehr und delegiert an `core/security`; der Dispatcher autorisiert genau einmal je Aktion. `tet_core` reicht den Quelltyp weiter.
- Echtpfadtests über `tet_core.handle_command` verweigern Löschen, Verschieben, Prozessbeenden und Herunterfahren bei `allow_all=True` mit genau einer Bestätigungsanfrage. Es wurde dabei keine PC-Aktion ausgeführt.
- `btn_open_image` war vorhanden; der Zugriff im UI-Code ist mit `hasattr` geschützt.
- Der Chat-/Trainingshinweis ist präzisiert: Die TaskManager-Entkopplung belegt Kernverhalten und nicht die UI-Integration während Training.

### Eval v2

- `eval/fragen_de_v2.json`: 150 Fälle, sechs Kategorien mit je 25 Fällen.
- Vollständiger lokaler Lauf mit Netzwerkzugriff ausdrücklich blockiert: **130/150 Treffer**.
- Wörtliches Wissen: **23/25**, Ziel 20/25 – erreicht.
- Umformuliertes Wissen: **14/25**, Ziel 15/25 – nicht erreicht.
- Gesammelte Fixtures: **25/25 Retrieval-Treffer**. Die Quellenzählung dieser ersten Messung war ein Artefakt des Eval-Codes, der `[Quelle: …]` selbst anfügte; sie ist kein Nachweis für einen Quellen-Tag aus `tet_core`.
- Unbeantwortbare Fragen: **22/25**, Ziel 25/25 – nicht erreicht.
- Smalltalk: **21/25**, Ziel 25/25 – nicht erreicht.
- Befehle: **25/25**, Ziel 23/25 – erreicht.
- Antwortpfade: Retrieval **84/100**, Smalltalk **21/25**, Befehle **23/23**, Modellgenerierung **2/2**. Reguläre Wissensfälle mit Quellenpflicht lieferten **0/50** Quellen-Tags; sichtbar im Eval-Bericht.
- Held-out-Messung auf `eval/heldout_v2.txt`: Loss **4,3368**, Perplexity **76,46**, **256** vom Modell ausgewertete Tokens auf `tet_medium.pt` (CPU). Wegen anderem Text/Split nicht direkt mit der historischen v1-Messung vergleichbar.
- `eval/baseline_v2.json` erstellt. `eval/baseline.json` blieb unverändert.

### M2-Sammler

- Robots.txt wird explizit mit TET-User-Agent und höchstens 10 Sekunden geladen. 404 erlaubt, 401/403 gesperrt, Netzwerkfehler fail-closed und nicht dauerhaft gecacht; Cache 24 Stunden.
- Sammler startet ohne `config/settings.json`-Kontakt `sammler_kontakt` nicht. Redirects bleiben auf demselben Host und der Whitelist; Whitelist wird vor dem Abruf geprüft.
- Sprachfilter stimmt auf `Deutsch`/`Englisch`; Quellen und Einträge enthalten Lizenz. Dedup-Hashes werden auch im Fehlerpfad gespeichert.
- Indexer verwendet öffentliche `indizieren()`-API und bindet gesammelte JSONL-Einträge mit URL als Quelle ein. Trainingskorpus-Export ist opt-in und schreibt nach `daten/gesammelt/korpus.txt`; `soup_training_corpus.txt` blieb unverändert.
- 15 Sammler-Regressionstests verwenden gemocktes HTTP; kein Live-Lauf und keine Seiten wurden abgerufen. Redirect-Auflösung der Quellen 7/8 bleibt bis zu einer freigegebenen Sammlung offen.

## Prüfungen

- `py -3.13 -m pytest tests -q`: **58 passed, 4 subtests passed**.
- `py -3.13` Import-/Core-Smoke für `core.tet_core`, `sammler.pipeline`, `eval.run_eval` und lokalen `/hilfe`-Pfad: erfolgreich.
- `python -m py_compile core/tet_core.py`: erfolgreich.
- `git diff --check`: erfolgreich; Git meldet lediglich die konfigurierte LF/CRLF-Konvertierung.
- Die native GUI wurde nicht gestartet und es gibt keine UI-Screenshots: In Runde 2 wurde keine Oberfläche umgesetzt.
- Audit-Scan fand keine Treffer für `api_key`, `openai`, `gemini`, `anthropic`, `access_token`, `Bearer`, `Authorization` oder `requests.post`. `secret`-Treffer waren Schutzprüfungen und Tokenizer-Wortschatz; lokale Trainingsmetadaten erwähnen Hugging Face/SmolLM2. Keine Audit-Treffer wurden verändert.

## Dateiübersicht

**Geändert und committet**

- `AGENTS.md`
- `.agents/rules/projektregeln.md`

**Geändert, noch nicht committet**

- `core/tet_core.py`
- `pc_steuerung.py`
- `vektor_gedaechtnis.py`
- `eval/run_eval.py`
- `tests/test_lokale_ki.py`
- `tests/test_tet_core.py`
- `config/sources.json` (war zu Beginn bereits untracked)
- `sammler/robots.py`, `sammler/pipeline.py`, `sammler/indexer.py` (waren zu Beginn bereits untracked)

**Neu erstellt**

- `docs/plan.md`
- `docs/tasks.md`
- `docs/walkthrough_m1.md`
- `docs/walkthrough_runde2.md`
- `eval/fragen_de_v2.json`
- `eval/heldout_v2.txt`
- `eval/baseline_v2.json`
- `tests/test_sammler.py`
- `tests/test_eval_v2.py`

**Gelöscht**

- Keine Dateien.

## Offen

Die E4-Ziele für umformuliertes Wissen, unbekannte Fragen und Smalltalk wurden verfehlt; reguläre Wissensantworten haben noch keine Quellen-Tags. Kein Live-Sammlerlauf ohne Freigabe. Vollständiger App-/GUI-Start und Screenshots sind ungeprüft.
