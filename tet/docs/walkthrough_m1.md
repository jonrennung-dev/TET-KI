# Walkthrough M1 – Nachprüfung

> Aktualisiert am 13.10.2026. Der historische M1-Walkthrough war weder unter `docs/` noch in den durchsuchten Antigravity-Artefakten vorhanden. Dies ist ein neuer Nachweis aus den tatsächlich erneut gelaufenen Prüfungen; frühere Angaben werden nicht rekonstruiert.

## Änderungen

- `pc_steuerung._confirm_or_deny` liest `allow_all_pc_actions` nicht mehr und delegiert die Freigabe an `core/security`.
- Die Freigabeprüfung liegt einmalig im PC-Dispatcher. `tet_core` übergibt den Quelltyp (`ui`, Plugin, Geste oder Stimme); Workflow-Schritte behalten diese Herkunft.
- Sicherheitsregeln und die Erkennung destruktiver Befehle liegen bei `core/security`. Die alte PC-Sperre für Not-Aus/Widerruf bleibt zusätzlich bestehen.
- Der aktuelle UI-/Trainingshinweis ist präzisiert: Die TaskManager-Entkopplung betrifft Kernverhalten und nicht die UI-Integration selbst.

## Nachweise

tests/test_tet_core.py:43:        # Testet Behebung des alten btn_open_image AttributeError Bugs
Der gespeicherte Echtpfadtest rief `tet_core.handle_command` für Löschen, Verschieben, Prozessbeenden und Herunterfahren bei `allow_all_pc_actions=True` auf. Alle vier erhielten genau eine Bestätigungsanfrage und wurden bei Ablehnung gestoppt; es wurde keine Systemaktion ausgeführt. Die Dispatcher- und Workflow-Regressionen bestanden ebenfalls.

Syntaxprüfung: `python -m py_compile core/tet_core.py` – erfolgreich.

Gesamttests: `py -3.13 -m pytest tests -q` – `58 passed, 4 subtests passed`.

## Audit

Der angeforderte Scan fand keine Treffer für `api_key`, `openai`, `gemini`, `anthropic`, `access_token`, `Bearer`, `Authorization` oder `requests.post`. Treffer für `secret` stammen aus den lokalen Schutzprüfungen und Wortschatzeinträgen der Tokenizer-Dateien. Lokale Trainingsartefakte erwähnen Hugging Face/SmolLM2; dieser Befund wurde nicht verändert. Der Textscan ist kein Beweis für die Abwesenheit aller denkbaren externen Dienste.

## Grenzen

Die vollständige PySide6-Oberfläche wurde nicht begonnen oder gestartet. Ein UI-Screenshot ist für diese reine Kern-/Dokumentationsnachprüfung nicht entstanden.
