# TET – Aufgabenliste

## Qualitätssicherung – PC-Steuerung und TaskManager

- [x] Neue `tests/test_pc_steuerung.py`: öffentliche PC-Befehle mit temporären Settings/Audit-Logs und gemockten Prozess-/Browsergrenzen testen.
- [x] Bestätigung, Ablehnung, Not-Aus, Sprachquellensperre, `allow_all_pc_actions`, Workflow-Abbruch und erfolgreichen Workflow, URL-Validierung und Workspace-Pfadgrenze prüfen.
- [x] Neue `tests/test_task_manager.py`: Workerfehler, unbekannte IDs, voneinander unabhängige Stopps, `stop_all()` und Task-ID-Wiederverwendung prüfen.
- [x] Workflow nach Ablehnung einer Teilaktion oder Not-Aus abbrechen und Auditstatus korrekt protokollieren.
- [x] `TaskManager.stop_all()` bei ausstehendem Worker nach Ablauf des Timeouts auf `STOPPING` belassen; Abschlussstatus erst nach Thread-Ende setzen.
- [x] Unvollständige Klassen-/Methodenstruktur in `core/meta_learning.py` reparieren und vorhandene Meta-Learning-Tests bestehen lassen.
- [x] Veraltete Vektorgedächtnis-Importe, `/sprich`-Routing, Deck-Vertrag und Core-Testisolation korrigieren.
- [x] Testfälle für unbekannte Fragen und bestätigtes Lernen von echtem Nutzerkorpus/Reindex isolieren.
- [x] Stochastischen Policy-Update-Test mit fester Ausgangs-Policy deterministisch machen.
- [x] Fokussierte Regressionen gemeinsam ausführen: 44 passed, 6 Subtests.
- [x] Vollständige Sammlung (359 Tests) ausführen; final: 359 passed, 6 Subtests.
- [x] Windows-Cache-Test-Fixture auf unterscheidbare Signatur ändern; `tests/test_daten_routing.py`: 6 passed.
- [x] Gesamtlauf nach der letzten Cache-Fixture-Korrektur erneut ausführen und Ergebnis ergänzen.

## M6.1 – Kontrollierter lokaler Lernzyklus

- [x] `core/lernzyklus.py`: Feedback lokal und lesend auswerten.
- [x] Menschlich bestätigte Korrekturbeispiele mit Status `zur_pruefung` speichern.
- [x] Explizit beschriftete Geheimnisse vor Speicherung maskieren.
- [x] `/lernen status`, `/lernen analyse` und `/lernen beispiel <Fehler> => <Korrektur>` über `tet_core` anbieten.
- [x] `/hilfe` um den neuen Befehl ergänzen.
- [x] Unit- und Integrationsprüfungen für Speicherung, Validierung, Maskierung, Bericht und Befehlsrouting ergänzen.
- [x] Walkthrough mit tatsächlich ausgeführtem Testergebnis dokumentieren.
- [x] M6.1 abgeschlossen; M6.2 wurde anschließend ausdrücklich freigegeben.

### Annahmen und Grenzen

- In diesem Meilenstein werden keine Modellgewichte geändert und kein Korpus automatisch trainiert.
- Feedback zur letzten Antwort enthält bislang nicht notwendigerweise die Nutzerfrage oder eine bestätigte richtige Antwort; daraus werden deshalb keine automatischen Trainingslabels abgeleitet.
- Korrekturbeispiele sind zunächst `zur_pruefung` und dürfen nicht ohne weitere Qualitätsprüfung ins Training gelangen.
- Die Tests wurden in einer Linux-Testumgebung mit virtuellem X-Display ausgeführt; der Windows-Desktop-Start wurde hier nicht ausgeführt.


## M6.2 – Korrekturen prüfen und kontrolliert exportieren

- [x] `/lernen pruefen`: offene Beispiele begrenzt auflisten und beschriftete Geheimnisse in der Anzeige maskieren.
- [x] `/lernen freigeben <id>`: nur offene, vorhandene Beispiele freigeben; Zeitstempel ergänzen.
- [x] `/lernen ablehnen <id> [grund]`: nur offene Beispiele ablehnen; optionalen Grund maskieren und speichern.
- [x] Statusänderungen nur bei gültigem Ausgangsstatus `zur_pruefung`; wiederholte Entscheidungen und unbekannte IDs werden abgewiesen.
- [x] JSONL vor Statusänderungen strikt prüfen und Änderungen atomar speichern; bei beschädigter Datei keine Änderung vornehmen.
- [x] Normalisierte exakte Duplikate beim Speichern verhindern; mögliche Widersprüche und Altduplikate im Bericht ausweisen.
- [x] `/lernen export`: ausschließlich freigegebene, maskierte Beispiele in `daten/lernexport_m6_2.jsonl` exportieren.
- [x] Vorhandene Exportdateien niemals überschreiben; ohne freigegebene Beispiele, bei doppelten Paaren oder widersprüchlichen freigegebenen Korrekturen keinen Export anlegen.
- [x] Exportdatei und persönliche Lernbeispieldatei in `.gitignore` aufnehmen.
- [x] Tests für Freigabe/Ablehnung, ungültige Fälle, beschädigte JSONL, Duplikate, Exportfilter, Überschreibschutz und Befehlsrouting ergänzen.
- [x] Walkthrough mit Testausgabe und Einschränkungen dokumentieren.
- [ ] Nach Walkthrough anhalten; M6.3 erst nach ausdrücklicher Freigabe beginnen.

### Annahmen und Grenzen

- Die menschliche Freigabe ist ein Workflow-Status, kein unabhängiger Beweis für die sachliche Richtigkeit einer Korrektur.
- Der Export ist eine getrennte Kandidatensammlung. Er wird nicht automatisch vom Trainingscode eingelesen und startet kein Training.
- Die Duplikaterkennung normalisiert Leerraum und Groß-/Kleinschreibung; semantisch ähnliche Formulierungen werden nicht automatisch als Duplikate eingestuft.
- Der Export verwendet einen festen Pfad und bricht ab, wenn dieser bereits existiert. Für einen weiteren Export muss der Nutzer die vorhandene Datei manuell sichern/umbenennen oder separat prüfen; TET überschreibt sie nicht.


## M6.3 – Kandidatenexport prüfen

- [x] Rein lesende Prüfung des Kandidatenexports implementieren.
- [x] JSONL-Syntax, Datensatztyp, Pflichtfelder und leere Texte prüfen.
- [x] Doppelte IDs, doppelte normalisierte Paare, identische Fehler/Korrektur-Texte und widersprüchliche Korrekturen melden.
- [x] `/lernen export-pruefen` über `tet_core` anbieten und Hilfe aktualisieren.
- [x] Tests für gültige und ungültige Exporte sowie unveränderte Datei ergänzen.
- [x] `docs/plan.md` und `docs/walkthrough_m6_3.md` aktualisieren.
- [x] `/sprich <text>` und `/vorlesen <text>` für lokale Sprachausgabe (Windows SAPI, asynchron) implementieren und in `/hilfe` dokumentieren.
- [x] `/lernen export-zum-training` einführen: freigegebene Korrekturbeispiele als separater Kandidatensatz für Training markieren.
- [x] Tests für Sprachausgabe und Lernzyklus-Export ergänzt (`py_compile` grün, handle_command-Stub-Prüfung grün).
- [x] Dokumentation aktualisiert: `docs/plan.md` (M6.4 Abschnitt) und `docs/tasks.md`.
## M6.5 – UI-Steuerung für lokale Sprachausgabe & Stimmeinstellungen

- [ ] `sprach_ausgabe.py`: `ermittle_verfuegbare_stimmen()`, Parameter `stimme`, `rate`, `lautstaerke` für `vorlesen()` ergänzen.
- [ ] `core/tet_core.py`: Befehle `/sprache stoppen`, `/stimmen` ergänzen; Unterstützung für `tts_voice` und `tts_rate` in Einstellungen.
- [ ] `ui/main_window.py`: Visueller Sprachindikator (animiert/leuchtend bei aktiver Sprache), Stopp-Button (`⏹ Stopp`) neben Vorlesen-Button.
- [ ] `ui/main_window.py`: Erweiterung des Einstellungs-Dialogs um Stimmenauswahl (ComboBox mit lokalen SAPI-Stimmen) und Sprechtempo (SpinBox).
- [ ] Tests in `tests/test_ui.py` und `tests/test_tet_core.py` für Stimmenauflistung, Stopp-Befehl und Indikator-Logik.
- [ ] Walkthrough `docs/walkthrough_m6_5.md` dokumentieren und auf Freigabe warten.

### Annahmen und Grenzen

- Lokale Offline-Sprachausgabe via Windows SAPI ohne externe Cloud-Dienste.
- Keine Sprachaufnahmen oder Cloud-TTS; reine lokale Synthese.
- Spracherkennung bleibt gemäß Regelstandard standardmäßig deaktiviert.

## M-UI – Kompaktes und ansprechendes UI-Redesign (PySide6 Desktop)

- [x] `ui/main_window.py`: Kompakte Geometrie und Abstände (Sidebar 218px, reduzierte Paddings von 24px auf 12-14px, Spacing optimiert).
- [x] Modernes Dark Obsidian Designsystem: harmonische Farbpalette (`#090d16` Obsidian Base, `#0c1220` Panels, `#1e293b` Borders & Elevate, `#3b82f6` / `#2563eb` Akzente).
- [x] Veredelte Chat-Nachrichten: moderne Message-Cards/Bubbles mit dezentem Sender-Badge, klarer Typografie und angenehmen Zeilenabständen.
- [x] Kompakter Composer: optimierte Eingabehöhe (48px), abgerundetes modernes Input-Feld, feiner Schnellbefehl-Button (+), kompakter Senden-Button.
- [x] Verschlankte Gedanken- & Statusanzeige: unaufdringliche, elegante Mini-Statusleiste statt raumgreifendem Kasten.
- [x] Dashboard-HUD: modernes, kompaktes 2x2 Kachelraster mit dezenten Icons, kompakten Aktionsbuttons und harmonischer Farbgebung.
- [x] Subtile Micro-Details: 6px schmale abgerundete Scrollbars, Hover-Effekte auf Listen und Knöpfen.
- [x] Bestehende Schnittstellen (`tet_core.handle_command`), Widget-Namen und Tests (`tests/test_ui.py`) vollständig intakt halten.
- [x] Automatisierte Tests ausführen (49 passed) und UI-Screenshots zur visuellen Verifikation erstellen.
- [x] Walkthrough `docs/walkthrough_ui_redesign.md` erstellt; angehalten und auf Freigabe warten.

### Annahmen und Grenzen

- Reine native PySide6-Anpassung ohne WebEngine oder externe Web-Frameworks (gemäß Projektregeln).
- Alle bestehenden Widget-Eigenschaften und Signal-Slots (`transcript`, `input`, `thoughts_label`, etc.) bleiben unverändert, um keine Regressionen auszulösen.

