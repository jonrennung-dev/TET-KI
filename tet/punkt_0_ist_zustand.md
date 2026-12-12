# Punkt 0 â€“ Ist-Zustand

## Git-History (3 Commits, Branch `master`)

| Commit | Beschreibung |
|--------|-------------|
| `05be671` | feat(core): Meilenstein 1 â€“ tet_core, TaskManager, Security und Theme implementiert |
| `7199239` | chore: Phase 0 Baseline und Eval-Harness angelegt |
| `4f48e55` | chore: Initialer Git-Checkpoint mit Projektregeln |

## Git Status

- **GeÃ¤ndert** (nicht gestaged): `.agents/rules/projektregeln.md` (Regelaktualisierung)
- **Ungetrackt**: `config/`, `sammler/` â† gehÃ¶ren zu **M2** (nicht committed)

## Dateizuordnung

### M1 (committed in `05be671`) â€“ Status: umgesetzt, aber **NachprÃ¼fung offen** (Punkt 2)

| Datei | Beschreibung |
|-------|-------------|
| [`core/__init__.py`](file:///<Projektverzeichnis>/core/__init__.py) | Paket-Init |
| [`core/tet_core.py`](file:///<Projektverzeichnis>/core/tet_core.py) | Zentraler Orchestrator â€“ `handle_command()` |
| [`core/security.py`](file:///<Projektverzeichnis>/core/security.py) | `SecurityManager` mit Not-Aus, Undo, BestÃ¤tigung |
| [`core/task_manager.py`](file:///<Projektverzeichnis>/core/task_manager.py) | Hintergrundjobs mit separatem Start/Stop/Status |
| [`core/theme.py`](file:///<Projektverzeichnis>/core/theme.py) | Design-Tokens und QSS-Generator |
| [`tests/test_tet_core.py`](file:///<Projektverzeichnis>/tests/test_tet_core.py) | 18 Tests fÃ¼r Core, TaskManager, Security, Theme |

### M2 (ungetrackt, **in Arbeit**, nicht freigegeben)

| Datei | Beschreibung |
|-------|-------------|
| [`config/sources.json`](file:///<Projektverzeichnis>/config/sources.json) | 5 Wikipedia-Quellen (Whitelist) |
| [`sammler/__init__.py`](file:///<Projektverzeichnis>/sammler/__init__.py) | Paket-Init |
| [`sammler/pipeline.py`](file:///<Projektverzeichnis>/sammler/pipeline.py) | Fetch â†’ Clean â†’ Filter â†’ Dedup â†’ Store |
| [`sammler/robots.py`](file:///<Projektverzeichnis>/sammler/robots.py) | Robots.txt-Parser + Rate-Limiter |
| [`sammler/indexer.py`](file:///<Projektverzeichnis>/sammler/indexer.py) | Vektor-Indexer + Training-Corpus-Export |

### Vorbereitung (committed in `7199239`) â€“ Phase 0

| Datei | Beschreibung |
|-------|-------------|
| [`eval/fragen_de.json`](file:///<Projektverzeichnis>/eval/fragen_de.json) | 60 Eval-Fragen (v1) |
| [`eval/run_eval.py`](file:///<Projektverzeichnis>/eval/run_eval.py) | Eval-Runner |
| [`eval/baseline.json`](file:///<Projektverzeichnis>/eval/baseline.json) | Baseline-Ergebnis v1 |

## Teststand

**37 Tests â€“ alle grÃ¼n** (Python 3.13.7, `pytest 9.0.2`)

## Erkannte Probleme fÃ¼r Punkt 2â€“4

### M1 NachprÃ¼fung (Punkt 2)

1. **`pc_steuerung._confirm_or_deny`** (Zeile 184â€“207): Bei `allow_all_pc_actions=True` Ã¼berspringt es **alle** Aktionen, auch destruktive (LÃ¶schen, Verschieben, Beenden, Herunterfahren). Der Test `test_erlaubnis_einstellung_ueberspringt_bestaetigung_nicht_notaus` testet genau dieses alte Verhalten: `allow_all=True` â†’ `_confirm_or_deny` gibt `None` zurÃ¼ck (kein Veto). Die neue `core/security.py` hat das korrekte Verhalten (destruktiv â†’ immer BestÃ¤tigung), aber `tet_core.handle_command` ruft `GLOBAL_SECURITY.confirm_action` auf **und dann** `execute_pc_command(cmd, confirm=confirm_callback)`, das intern wieder `_confirm_or_deny` aufruft â€“ **doppelte PrÃ¼fung mit unterschiedlichem Ergebnis**.

2. **`oberflaeche.py`**: `btn_open_image` nicht gefunden im Code (bereits entfernt oder nie vorhanden). Hotfix-Bedarf prÃ¼fen.

### M2 Probleme (Punkt 4)

1. **robots.txt**: Nutzt `rp.read()` (stdlib), das HTTP intern selbst handhabt â€“ kein eigener Fetch mit TET-User-Agent und 10s Timeout, kein 404/401/403-Handling, kein Cache-Ablauf.
2. **User-Agent**: Hardcoded als `"TET-Knowledge-Bot/1.0 (+local-desktop-assistant)"`, nicht im Wikimedia-Format, kein Kontakt aus settings.
3. **Redirects**: `fetch_url` nutzt `urllib.request.urlopen`, folgt Redirects ohne Host-PrÃ¼fung.
4. **`is_quality_content`**: PrÃ¼ft `lang not in {"deutsch", "englisch"}` â€“ muss geprÃ¼ft werden, ob `detect_language` tatsÃ¤chlich diese Strings zurÃ¼ckgibt.
5. **Dedup-Hashes**: `dedup.save()` nur am Ende, nicht in `finally`.
6. **Lizenzfeld**: Fehlt in `sources.json` und EintrÃ¤gen.
7. **Indexer**: Greift auf `_datei_signatur` (privat) zu, liest gesammelte JSONL nicht direkt in den Vektor-Index.
8. **`soup_training_corpus.txt`**: Wird direkt verÃ¤ndert.
9. **Keine Tests** fÃ¼r den Sammler.
10. **Whitelist-PrÃ¼fung**: `is_url_allowed_by_whitelist` existiert, wird aber in `run_collection_cycle` nicht aufgerufen.
