# TET – Umsetzungsplan

> Maßgebliche Planfassung. Zusammengeführt aus dem v2-Plan und den im Projektstamm vorhandenen v1-Entsprechungen `implementation_plan.md` und `task_list.md`.

## Qualitätssicherung – PC-Steuerung, TaskManager und Meta-Learning (in Arbeit)

- Direkte Tests für `pc_steuerung.execute()` prüfen Bestätigung, Ablehnung, Not-Aus, Quellensperre, `allow_all_pc_actions`, ungültige URLs, Pfadgrenzen sowie bestätigte und abgebrochene Workflows.
- TaskManager-Tests prüfen Workerfehler, unbekannte IDs, unabhängige Tasks, `stop_all()` inklusive Timeout und die Wiederverwendung einer abgeschlossenen Task-ID.
- Die abgetrennten Klassen-/Methodenblöcke in `core/meta_learning.py` wurden anhand der vorhandenen Tests und Core-Integration wiederhergestellt; kurze Zustandsvektoren werden für den Encoder normiert.
- Veraltete Vektorgedächtnis-Importe auf `tools.vektor_gedaechtnis` umgestellt; der Auto-Pilot nutzt `learned_answer()` und behält Quellen-Tags.
- `/sprich` und `/vorlesen` teilen wieder den lokalen Sprachhandler. Deck-, Status- und Routingtests erwarten nun den tatsächlichen Vertrag und isolieren Nutzerdaten.
- Fokusläufe: PC/TaskManager/Meta-Learning 22 passed; Eval/M4 30 passed; Deck/Core 24 passed; Auto-Pilot/lokale KI/Meta-Learning 44 passed, 6 Subtests.
- Vollständige Sammlung erfolgreich: 359 Tests.
- Finaler Gesamtlauf nach den Korrekturen: 359 passed, 6 subtests passed.
- Behoben: Der Workflow-Dispatcher bricht bei einer abgelehnten Teilaktion oder aktiviertem Not-Aus ab und protokolliert den Workflow als `abgebrochen`; Regressionstests decken Abbruch und erfolgreichen Ablauf ab.
- Behoben: `TaskManager.stop_all()` lässt einen noch lebenden Worker nach Timeout auf `STOPPING` und markiert ihn erst nach tatsächlichem Thread-Ende als `STOPPED`.
- Behoben: Tests für unbekannte Fragen und bestätigtes Lernen verwenden temporäre Retrieval-Quellen statt den vollständigen Nutzerkorpus.
- Behoben: Das Cache-Fixture nutzt eine geänderte Dateigröße, damit die explizite Signatur aus Änderungszeit und Größe sich auch bei gleicher Zeitstempelauflösung unterscheidet; `tests/test_daten_routing.py` besteht mit 6 Tests.
- Offen: Nur die bestehende pytest-Warnung `Unknown config option: verbosity`; keine Testfehler verbleiben.

## Änderungsprotokoll v2 & Anforderungsabgleich (Runden 1–13 + Zusätze)

- **Runde 1 (Grundidee & Ziel):** Lokale KI, Chat, Sprache, PC-Steuerung; bestehendes Projekt ausbauen; native PySide6 Windows-Desktop-App ohne Webserver.
- **Runde 2 (Intelligenz & Fähigkeiten):** Kontextverständnis, Planung, Fehlererkennung, Unsicherheitsbekenntnis, Wissensdokumente, Werkzeugauswahl, Lernen ohne automatisches Gewichtstraining.
- **Runde 3 (Planung, PC-Steuerung, Selbstständigkeit):** Mehrstufige Pläne; ungefährliche Schritte autonom, riskante Aktionen (Löschen, Überschreiben, Installationen, Systemänderungen, Downloads, unbekannter Code) nur nach Bestätigung + Undo.
- **Runde 4 (Internet, Erstellung, Zusatzfunktionen):** Lokale Webrecherche, Browserautomatisierung; Generierung von Code, Dokumenten, Bildern, Audio; Text + Sprache gleichwertig; Mikrofon manuell schaltbar (Standard AUS).
- **Runde 5 & Zusatzanforderung (Modelle & Wissen):** Ausbau des eigenen Sprachmodells; getrennte lokale Modellspezialisierungen; Originalgewichte geschützt; RAG (lokale Dateien, Projekte, Gespräche, Webquellen); Langzeitgedächtnis editierbar.
- **Runde 6 (Sicherheit & Datenschutz):** Vollständig offline/lokal; geschützter Arbeitsbereich; Passwörter/Geheimnisse weder speichern noch loggen, sensible Daten maskieren; Audit-Logs.
- **Runde 7 & M9 (Windows-Desktop-App):** Kein Konsolenfenster im Betrieb; Icon, Verknüpfungen, Taskleiste; Windows-Installer; Update-Informationen nur mit Bestätigung, Backups vor Änderungen.
- **Runde 8 (Architektur & Leistung):** Modular; GPU-Präferenz mit CPU-Fallback; geringer Ressourcenverbrauch bei hoher Qualität; asynchrone Tasks via `TaskManager`.
- **Runde 9 (Tests & Freigabe):** Strikte Testpyramide (Unit, Integration, UI, Modell, Tools); Bestätigung & Rollback vor Änderungen; Meilenstein-Freigabeprinzip.
- **Runde 10 & M3 (Oberfläche, Chat, Sprache):** PySide6 UI; Seitenleiste mit Chats/Projekten/Wissen/Werkzeugen/Einstellungen; Chat-Organisation (Suchen, Anheften, Umbenennen, Import/Export, Lösch-Sicherheitsabfrage); Themes, Zoom, Shortcuts; aufklappbares Diagnosefenster.
- **Runde 11 & M4 (Langzeitgedächtnis & Lernen):** Automatisches Merken wichtiger Fakten; Verwaltung/Korrektur im UI; RAG-Index; Feedback-Lernen ohne Gewichtsveränderung; Geheimnisfilter.
- **Runde 12 (PC-Steuerung & Schutz):** Autorisierung exklusiv über `core/security`; geschützter Arbeitsbereich; Bestätigung + Undo für destruktive Aktionen.
- **Runde 13 (Modellauswahl & Ressourcen):** Automatische Modellauswahl nach Aufgabe mit manuellem Override; GPU/CPU-Statusanzeige; neue Modelle nur nach Auswahl und Freigabe.
- **Zusatzanforderung „Analysiere und rekonstruiere“ (M8):** Native App-Funktion zur strukturierten Analyse von Projekten/Code, Erkennung von Lücken, Rekonstruktionsplan, gesicherter Wiederherstellung und Verifikationstests.
- **Status Meilensteine:** M1 (Kern & Sicherheit), M1b (Befehlsparität), Eval v2/v2b, M2 (Sammler) und WP1 (Modell-/Nutzerdatenschutz) abgeschlossen. M3 (PySide6 UI) umgesetzt und getestet (124 passed). M4 (KI-Verbesserungen: Quellen-Tags, Modellverwaltung, Auto-Langzeitgedächtnis, Lernregeln/Feedback) umgesetzt und getestet (142 passed, Walkthrough `docs/walkthrough_m4.md`). M5 (Gesten und Deck) umgesetzt und getestet (247 passed, Walkthrough `docs/walkthrough_m5.md`). M6–M9 folgen strukturiert nach Freigabe. **Zusätzlich:** Code-Cleanup & Architektur abgeschlossen (Experimentelle Skripte in `tools/`, `core/_fix.py`/`_test_syntax.py` entfernt).

## M6.1 – Kontrollierter Lernzyklus (umgesetzt, fokussiert getestet)

- Neu: `core/lernzyklus.py` erstellt einen transparenten Bericht aus lokalem Feedback und speichert manuell bestätigte Korrekturpaare im Status `zur_pruefung`.
- Neu: `/lernen status`, `/lernen analyse` und `/lernen beispiel <Fehler> => <Korrektur>` über `tet_core`; `/hilfe` dokumentiert den Befehl.
- Sicherheitsgrenze: keine automatischen Gewichtsänderungen, keine automatischen Trainingsdaten-Exporte und keine automatische Freigabe von Beispielen.
- Fokustests: `tests/test_lernzyklus.py` plus `tests/test_m4_ki.py`: 24 passed in 3.04s in Linux mit virtuellem X-Display. Vollständige Suite und Windows-GUI nicht ausgeführt.
- Walkthrough: `docs/walkthrough_m6_1.md`. M6.1 ist abgeschlossen.

## M6.2 – Prüfung und kontrollierter Kandidatenexport (implementiert, fokussiert getestet)

- `/lernen pruefen`: listet offene Beispiele begrenzt und maskiert sensible, beschriftete Geheimnisse in der Anzeige.
- `/lernen freigeben <id>` und `/lernen ablehnen <id> [grund]`: erlauben eine einmalige menschliche Entscheidung je offenem Beispiel; Prüfzeit und Ablehnungsgrund werden gespeichert.
- Statusänderungen werden streng validiert und über temporäre Datei plus atomaren Austausch geschrieben. Beschädigte JSONL-Dateien werden nicht stillschweigend neu geschrieben.
- Exakte normalisierte Duplikatpaare werden beim Erfassen abgewiesen; der Statusbericht zeigt doppelte Altpaare und Fälle, in denen derselbe Fehler mehrere unterschiedliche Korrekturen hat.
- `/lernen export`: exportiert ausschließlich freigegebene Beispiele in die neue Datei `daten/lernexport_m6_2.jsonl`. Eine bestehende Exportdatei wird nie überschrieben. Doppelte oder widersprüchliche freigegebene Paare blockieren den Export. Export ist ein getrennter Kandidatensatz, kein Trainingslauf.
- Neue Tests in `tests/test_lernzyklus.py`; fokussierter Lauf `xvfb-run -a python -m pytest tests/test_lernzyklus.py tests/test_m4_ki.py -q`: **33 passed**.
- Nicht ausgeführt: vollständige Testsuite, nativer Windows-GUI-Start und tatsächliches Modelltraining. Modellgewichte und bestehender Trainingskorpus wurden nicht verändert.
- Walkthrough: `docs/walkthrough_m6_2.md`. Vor M6.3 auf ausdrückliche Freigabe warten.

## M6.3 – Qualitätsprüfung des Kandidatenexports (umgesetzt, fokussiert getestet)

- `/lernen export-pruefen` liest `daten/lernexport_m6_2.jsonl` ausschließlich lesend und meldet fehlende Datei, ungültiges JSONL, falsche Datensatztypen, fehlende/leere Pflichtfelder, identische Fehler/Korrektur-Texte, doppelte IDs, doppelte Paare sowie widersprüchliche Korrekturen.
- Die Prüfung ändert weder den Export noch Lernbeispiele, Trainingskorpus oder Modellgewichte. Sie bewertet Struktur und textuelle Konsistenz, nicht die sachliche Richtigkeit der Korrekturen.
- Tests: `xvfb-run -a python -m pytest tests/test_lernzyklus.py tests/test_m4_ki.py -q`: **39 passed in 2.29s**. `python -m compileall -q core/lernzyklus.py core/tet_core.py ki.py tests/test_lernzyklus.py` erfolgreich.
- Walkthrough: `docs/walkthrough_m6_3.md`. Nach dem Walkthrough anhalten und auf ausdrückliche Freigabe warten.

## M6.5 – UI-Steuerung für lokale Sprachausgabe & Stimmeinstellungen (in Planung)

- **Ziel:** Vollständige Kontrolle über die lokale Offline-Sprachausgabe (Windows SAPI) direkt aus dem Desktop-UI.
- **Funktionen:**
  - `sprach_ausgabe.py`: Abfrage verfügbarer Windows-Stimmen (`ermittle_verfuegbare_stimmen()`), Parameter für Stimme (`stimme`), Sprechtempo (`rate`) und Lautstärke (`lautstaerke`).
  - `core/tet_core.py`: Befehle `/sprache stoppen`, `/stimmen`, Speichern von `tts_voice` und `tts_rate` in den Einstellungen.
  - `ui/main_window.py`: Visueller Sprachindikator (akustisches Symbol leuchtet bei Sprachausgabe), Stopp-Button zum sofortigen Abbrechen des Sprechvorgangs, Konfiguration im Einstellungs-Dialog.
- **Sicherheitsgrenze:** Reine Offline-Synthese, keine Cloud-Anbindung, keine Audioaufnahmen.


## M-UI – Kompaktes und ansprechendes UI-Redesign (PySide6 Desktop)

- **Ziel:** Überarbeitung der Desktop-Oberfläche in `ui/main_window.py` für ein deutlich kompakteres, professionelles und visuell ansprechendes Erscheinungsbild (Dark Obsidian / Slate Design).
- **Kompaktes Layout:**
  - Sidebar-Breite optimiert (220px), Margins und Paddings der Navigation gestrafft.
  - Chat-Bereich: Margins von 24px auf 12–14px verkleinert, Spacings verfeinert.
  - Schlanker Chat-Header mit dezentem Status-Chip und kompakten Aktionsbuttons.
  - Kompakter Composer: ergonomische Höhe (48px statt 72px), eleganter abgerundeter Rand, moderner Senden-Button.
  - Gedankenanzeige ("Thoughts") als unaufdringliche, schlanke Statuszeile.
  - Dashboard: Modernes HUD/Control-Center mit 2x2 Kompaktkacheln, harmonisiertem Schnellzugriff und reduzierten Weiß-/Leerräumen.
- **Design-Aesthetik:**
  - Dark Obsidian Farbpalette (`#0b0f19` Base, `#0f172a` Panels, `#1e293b` Card/Borders, `#3b82f6` Sapphire Blue / `#6366f1` Indigo Akzent).
  - Moderne Nachrichten-Bubbles mit Sender-Badges und klar strukturierter Typografie.
  - Schlanke 6px Scrollbars mit abgerundeten Ecken.
- **Schnittstellen & Tests:**
  - Reine native PySide6-Lösung ohne Webview/Browser.
  - 100% Abwärtskompatibilität für alle `tet_core`-Aufrufe und Widget-Attribute.
  - Bestehende UI-Tests (`tests/test_ui.py`) bleiben vollständig grün.


## 1. Ausgangslage und Architektur (v1)

### 1.1 Projektziel

TET ist eine lokale KI mit eigenem RNN, Sprachtransformer und Engine. Ziel ist eine native Windows-Desktop-App mit PySide6. Es gibt kein browserbasiertes TET-UI, keinen lokalen Webserver und kein QtWebEngine; lokale Browserautomatisierung bleibt als Werkzeug möglich. Alle KI-Antworten stammen aus TETs eigenen lokalen Modellen; externe KI-Dienste und Fremdmodelle sind weder regulär noch als Fallback zulässig.

Getrennte Modellvarianten müssen eigene, nachvollziehbare Checkpoints sein. Rollen und Konfigurationen allein gelten nicht als separate Modelle. Das ursprüngliche Modell und seine Gewichte bleiben erhalten; Modellauswahl, Downloads, Installation und Aktivierung neuer Checkpoints benötigen eine ausdrückliche Auswahl und Bestätigung.

Die UI ist Ein-/Ausgabe. Sie ruft `tet_core.handle_command(...)` auf. Hintergrundjobs laufen über `TaskManager` und besitzen eigenen Start-, Stopp- und Statuszugriff. Riskante PC-Aktionen laufen ausschließlich über `core/security` und verlangen Bestätigung sowie Undo. Die Anwendung sendet keine Passwörter, Cookies, Kamerabilder, Audioaufnahmen oder Chats an Dritte.

### 1.2 Historische Umgebung und Messwerte

Die v1-Notizen nennen Windows 11, Python 3.13.7, PyTorch 2.14.0 im CPU-Modus, einen Intel Core i9-10885H, 32 GB RAM und eine Quadro T2000 mit 4 GB VRAM. Die Bibliotheks- und Hardwareangaben sind historische Planwerte und für Runde 2 nicht erneut geprüft.

Die v1-Eval notierte 56/60 Treffer (93,33 %), 13,3 ms mittlere Wissensantwortzeit und Perplexity 4,39 auf dem damaligen Validierungssplit. Das sind historische Baseline-Angaben; für aktuelle Aussagen ist E3 maßgeblich.

### 1.3 Zielarchitektur und Datenfluss

```mermaid
graph TD
  UI[Native PySide6 UI, Launcher und Deck] --> Core[tet_core.handle_command]
  Core --> Security[core/security: Bestätigung und Undo]
  Core --> Jobs[TaskManager: Start, Stop, Status]
  Core --> TET[TET Engine, Transformer und lokales Wissen]
  Camera[Kamera nur nach Aktivierung] --> Tracker[Lokaler Hand-Tracker]
  Tracker --> Gestures[Reine Gesten-Engine]
  Gestures --> Deck[Deck-Rendering]
  Collector[Whitelist-Sammler] --> Storage[daten/gesammelt]
  Storage --> Retrieval[Vektor-Gedächtnis]
  Jobs --> Collector
```

- `core/`: `tet_core.py`, `task_manager.py`, `security.py`, `theme.py`.
- `ui/`: native Widgets für Launcher, Hauptfenster, Gedanken-/Statusanzeige und Stile.
- `gesten/`: reine Engine, Tracker, Deck und Adapter.
- `sammler/`: Whitelist-Pipeline, Robots-Regeln, Indexer.
- `config/`: Quellen und App-Einstellungen.
- `eval/` und `tests/`: feste lokale Eval-Fixtures und automatisierte Tests.

### 1.4 Sammler und Quellen

Sammlung erfolgt ausschließlich aus `config/sources.json`, nach Robots-Prüfung, Host-Rate-Limit und Timeout. Ein Datensatz enthält mindestens finale Quell-URL, Datum, Lizenz, Titel, Kategorie und Text. Der Sammler schreibt in `daten/gesammelt/`; das Trainingskorpus wird nicht automatisch verändert. Export in `daten/gesammelt/korpus.txt` ist eine separate, standardmäßig deaktivierte Aktion.

Quellenentscheidung:

| Quellen | Entscheidung |
|---|---|
| 1–7, 9–17, 27–30 | Übernommen |
| 18 | Gestrichen: Python-2.7-Buch; Unterseite „Einführung“ fehlt in der Kapitelliste |
| 19 | Erst nach Prüfung |
| 20–23 | Bis zur Tokenizer-Entscheidung in M4 zurückgestellt |
| 24–26 | Gestrichen: deutsche MDN-Seiten eingefroren/veraltet |

Die HEAD-Prüfung vom 2026-10-16 bestätigte für `wiki_reinforcement_learning` HTTP 200 ohne Weiterleitung. Der fehlende GAN-Pfad antwortete mit HTTP 404 und bleibt als deaktivierter Eintrag erhalten. Erst nach ausdrücklicher Freigabe eines Live-Laufs werden Redirect-Ziele aufgelöst, Duplikate zusammengeführt und finale URLs gespeichert. Ein Lauf darf höchstens fünf Seiten abrufen.

Der Standardlauf des Sammlers verwendet nur `wiki_kuenstliche_intelligenz`, `wiki_maschinelles_lernen`, `wiki_neuronales_netz`, `wiki_python` und `wiki_transformer`. Die Pipeline begrenzt tatsächliche Seitenabrufe zusätzlich auf fünf. Roh-HTML wird nur über einen expliziten `raw_html_dir` gespeichert. Der Extraktor überspringt Referenzabschnitte (Literatur, Weblinks, Einzelnachweise, Siehe auch, Anmerkungen, Fußnoten und Quellen) bis zur nächsten gleich- oder höherrangigen Überschrift; Sprachabsätze benötigen mindestens 12 % Stoppwörter der erkannten Sprache.

## 2. Oberfläche und Altfeld-Anforderungen (v1)

M3 ist erst abgeschlossen, wenn alle Einträge der Altfeld-Checkliste in `docs/tasks.md` in der neuen Oberfläche erreichbar oder ausdrücklich vom Nutzer gestrichen sind. Das umfasst insbesondere Training mit Live-Fortschritt, Offenbarung, Profil und Gedächtnis, letztes Bild, Seitenleiste, `+`-Menü und Vorlesen.

Zielkomponenten: Launcher/Tray, Chat mit Verlauf, Gedanken-/Arbeitsanzeige, Dashboard, Trainingsansicht, Offenbarung/Deck, Profil/Gedächtnis und Einstellungen. Theme-Tokens werden zentral über `core/theme.py` verwaltet. Sprachausgabe hat einen eigenen Schalter. Spracherkennung bleibt standardmäßig AUS.

### 2.1 Deck-Rendering (v1)

Vorgesehen ist ein PySide6-Deck mit `QOpenGLWidget` und QPainter-Rendering, Kamera-Frame als gespiegeltem Hintergrund, Orbs, Karten, Partikeln, Shelf, Reader-Modus, Trägheit/Federn/Wurfphysik. Simulationsmodus und Maus-Fallback müssen ohne Kamera nutzbar sein. Kamera nur nach bewusster Aktivierung, mit sichtbarem Indikator und Stopp; Schließen des Decks beendet die Kamera. Eine FPS-Zahl ist ein Ziel, kein Ergebnis, bis sie gemessen wird.

## 3. KI-Verbesserungen (v1)

| Maßnahme | Umsetzung | Erwarteter Effekt | Messmethode |
|---|---|---|---|
| Hybrides Retrieval | Lokale Fakten, TF-IDF/Subwort-Vektoren und gesammelte Daten | Fakten auch bei abweichenden Wortformen finden | Eval nach Kategorie |
| Retrieval-Augmented Generation | Relevante lokale Fakten als Kontext für TET | Antworten flüssiger und faktengebunden formulieren | Fixture-Tests und Quellenangaben |
| Transparente Quellen | Genutzte lokale Datei oder Sammler-URL kenntlich machen | Antworten nachvollziehbar halten | Anteil erforderlicher Quellen-Tags |
| Checkpoint-Vergleich | Trainingseval vergleicht lokal gemessene Modellmetriken | Nur geprüfte Checkpoints aktivieren | Loss-/Perplexity-Test, ohne geschützte Baselines zu überschreiben |
| Dynamische Lernregeln | Lokal gespeicherte Regeln nach expliziter Freigabe | Antwortstil lokal anpassen | gezielte Regeltests |

TET verwendet ausschließlich eigene lokale Modelle.

## 4. Brahma-Funktionen und Sicherheitsgrenzen (v1, aktualisiert)

| Funktion | v1-Idee | Umsetzung / Grenze |
|---|---|---|
| Launcher | Edge-Snapping, Always-on-Top und Schnellsuche | Native PySide6-Komponente; M3 |
| Gedankenanzeige | Sichtbarer Thinking-Stream | Statusschritte aus `tet_core`; M3 |
| Plugins | Hooks und Lifecycle | Nur lokal installierte und vom Nutzer aktivierte Plugins mit Berechtigungs-Manifest. Riskante Aktionen ausschließlich über `core/security` und UI-Bestätigung. Keine Sandbox-Garantie: gleicher Prozess, keine vollständige technische Isolation. |
| System-Diagnose | CPU, RAM, Festplatte und Akku | Lokal im Dashboard anzeigen; M6 |
| Clipboard-Sentry | Zwischenablage beobachten und Aktionen vorschlagen | Opt-in; keine dauerhafte Speicherung sensibler Inhalte; Aktion nur nach Bestätigung; M6 |
| Boot-Sentry | Gesundheitsprüfung und Crash-Warnung | Erkennt Startabsturz nach Änderung, stellt letzte funktionierende Version wieder her und zeigt es an; Backup und Bestätigung; M6 |
| Selbstheilung | Fehlererkennung und Wiederherstellung | Stacktrace anzeigen, bekannte Muster regelbasiert vorschlagen und Rollback anbieten. Keine automatisch generierten Patches; Backup und Bestätigung; M6 |
| Desktop-Organizer | Dateien nach Regeln sortieren | Nur freigegebene Ordner, Vorschau/Undo und Bestätigung; riskante Aktionen über `core/security`; M6 |
| Window Context | Aktiven Fenstertitel als Kontext | Lokal, keine Screenshot-Speicherung; M6 |
| Browser-Automation | Recherche und wiederholbare Browserabläufe | Als lokale Funktion in M6 vorgesehen. Kein Browser-UI für TET und keine Cloud-KI. Downloads werden geprüft; unbekannter Code wird nicht ungeprüft ausgeführt. Riskante Aktionen benötigen UI-Bestätigung. |
| Cloud-Integration | Frühere Idee für Workspace-Dienste | Entfällt aufgrund der lokalen Offline-Identität von TET. |

## 5. Gesten-Engine und 26 Probe-Fälle (v1)

Die Engine ist reines Python, unabhängig von Kamera, OpenCV und PySide6. Sie verarbeitet 21 Landmark-Punkte je Hand mit Zeitstempel, One-Euro-Filter und Hand-Identitätszuordnung. Tracker/Kamera laufen lokal in einem Worker, Frames dürfen bei Rückstau verworfen werden. Das lokale Hand-Landmarker-Modell wird nur nach Lizenz- und Bezugsprüfung hinzugefügt.

Die 26 Fälle aus `holo.html?probe=1` bleiben als konkrete Testabdeckung erhalten:

1. `gates` – Pinch-, Faust- und Handflächen-Schwellen.
2. `openOrb` – Orb öffnen und Karten auffächern.
3. `grab` – Pinch greift Karte.
4. `drag` – Ziehen bewegt Karte.
5. `flick` – schneller Wurf überträgt Geschwindigkeit.
6. `dock` – am rechten Rand andocken.
7. `zoom` – Zwei-Hand-Pinch zoomt.
8. `pull` – Kraft-Zug-Geste.
9. `clap` – Klatschen/Aufräumen.
10. `open` – Reader öffnen.
11. `close` – Reader schließen.
12. `spin` – Handdrehung rotiert Objekt.
13. `target` – oberste Karte gewinnt Treffer.
14. `dismiss` – Wegschnippen entfernt Karte.
15. `stretch` – Zwei-Hand-Aufziehen vergrößert Karte.
16. `ink` – Zeigefinger zeichnet.
17. `push` – Repulsor stößt Objekte weg.
18. `scroll` – Handflächen-Wischen scrollt Reader.
19. `squeeze` – Karte zusammenfassen und vorlesen.
20. `jarvis` – TET-Stimme kommentiert.
21. `tidy` – Handflächen wischen nach unten zum Aufräumen.
22. `peace` – Szene zurücksetzen.
23. `peaceObjs` – Objektbestand bleibt erhalten.
24. `explode` – Modell auseinanderziehen.
25. `ghostnan` – doppelte Hand erzeugt keine NaN-Werte.
26. `noframeerr` – Frame-Loop bleibt fehlerfrei.

Gesten dürfen nur Lese-/Ansichtsaktionen anstoßen. Löschen, Verschieben, Beenden und Herunterfahren sind nicht direkt durch Gesten ausführbar. Die 26 Probe-Fälle sind Engine-Tests, keine Behauptung, dass eine Umsetzung bereits existiert.

## 6. Meilensteine

### M1 – Kern nachprüfen

`tet_core`, TaskManager, SecurityManager und Theme sind vorhanden. Nachprüfung: Security-Gate über echten PC-Pfad, nur `core/security` entscheidet destruktiv, eine Autorisierungsprüfung statt einer doppelten Prüfung, Tests für Löschen/Verschieben/Beenden/Herunterfahren, Bildzugriff prüfen und M1-Walkthrough mit korrekter Aussage zu Chat/Training.

### M2 – Sammler abschließen

Robots.txt mit eigenem TET-User-Agent und 10-s-Timeout, Statusbehandlung (404 erlaubt, 401/403 gesperrt, Netzwerkfehler überspringen und nicht cachen), 24-h-Cache; Wikimedia-User-Agent mit Kontakt aus `config/settings.json`; nur Same-Host-Redirects; tatsächliche Whitelistprüfung; Sprachfilterwerte Deutsch/Englisch; Hashspeicherung in `finally`; Lizenzmetadaten; öffentliche Indexer-API; opt-in Korpusexport nach `daten/gesammelt/korpus.txt`; gemockte Tests ohne Netzwerk.

Ergänzende Grenzen: Standardmäßig nur die fünf ursprünglichen Quellen, maximal fünf Seitenabrufe je Lauf, Testdaten ausschließlich über ein gepatchtes `GESAMMELT_DATEI` unter `daten/gesammelt_test/`, Tiefenzählung für ausgeschlossene HTML-Blöcke, Ausschluss der Referenzabschnitte und mindestens 12 % sprachspezifische Stoppwörter.

### WP1 – Lokale Daten und Modell-Schreibschutz

Lokale Einstellungs-, Gedächtnis- und Wissensdateien bleiben auf dem Rechner und werden nicht mehr in künftigen Git-Commits geführt; bestehende Historie wird nicht umgeschrieben. Hintergrundtraining ist standardmäßig deaktiviert. RNN-, Pure-Transformer- und Torch-Training verwenden Kandidaten-Checkpoints, bestehende Originaldateien werden nicht automatisch gelöscht oder überschrieben. Kandidaten werden nicht automatisch aktiviert. Dieses Paket trainiert keine Modelle.

### Eval v2 – vor Abschluss von M2

E1: mindestens 150 eindeutige Fälle, sechs Kategorien und lokale Fixtures für gesammelte Fakten. E2: Kategoriebericht, Retrieval/Suche getrennt von Modellgenerierung, Perplexity auf Held-out-Text. E3: Messläufe standardmäßig nach `eval/laeufe/`; neue Baselines nur explizit und ohne Überschreiben. E4: Mindesttreffer als Fallzahlen: wörtliches Wissen 20/25, umformuliertes Wissen 15/25, gesammelte Fixtures 25/25 Retrieval-Treffer; Quellen-Tags werden unabhängig gezählt und bilden den Ausgangswert für M4a; unbeantwortbare Fragen 25/25, Smalltalk 25/25 und Befehle 23/25.

### M3 – Neue native Oberfläche

Launcher/Tray, Chat, Gedankenanzeige, Dashboard, Einstellungen, Training mit Live-Fortschritt, Offenbarung/Deck, Profil/Gedächtnis, letztes Bild, Seitenleiste, `+`-Menü, Vorlesen und vollständige Altfeld-Checkliste. Chats sind getrennt verwaltbar, durchsuchbar, umbenennbar, anheftbar, organisierbar, Projekten zuordenbar sowie importier- und exportierbar. Chat-Löschung verlangt eine Sicherheitsabfrage. Tastaturbedienung, anpassbare Schriftgröße und Skalierung sowie helle/dunkle und eigene Farben gehören zur Oberfläche. UI ruft ausschließlich `tet_core.handle_command` auf.

### M4 – KI-Verbesserungen und lokale Modellverwaltung

Eval v2 anwenden, Tokenizer-Abdeckung und Entscheidung zu englischen Python-Dokuquellen prüfen, Val-Split untersuchen. Retrieval nutzt freigegebene lokale Dateien, Projekte, Gespräche, Datenbanken und gespeicherte Webquellen. M4a: Quellenangaben aus Retrieval-Antworten durch `tet_core` führen; Ausgangswert der Fixture-Sources ist in `baseline_v2b.json` dokumentiert. CUDA ist nur ein Vorschlag; Installation erst nach Freigabe und Vorher/Nachher-Messung. TET verwendet ausschließlich eigene lokale Modelle. Eine Modellverwaltung unterscheidet echte Checkpoint-Varianten von Rollenprofilen, erlaubt automatische Auswahl mit manueller Überschreibung und bevorzugt die GPU mit verständlichem CPU-Fallback, wenn unterstützt. Sie priorisiert geringen Ressourcenverbrauch bei erhaltener Antwortqualität; Auswahl und Änderungen werden mit Eval- und Ressourcenmessungen geprüft. Downloads und Installation neuer Modelle erfolgen nie automatisch und erst nach Auswahl und Bestätigung. Wichtiges Wissen kann automatisch lokal erinnert werden; Erinnerungen bleiben sichtbar und bearbeitbar, Geheimnisse ausgeschlossen.

### M4b – Daten-Engine

Lokale Massenstatistik über Dateibäume (parallel, streaming), gzip- und tar.gz-Komprimierung mit sicherer Entpackung (kein Pfadausbruch), lokaler Cache mit atomarem Schreiben und Quell-Signaturen. Der Vektor-Korpus nutzt den Cache und liest komprimierte Quellen. Befehle `/daten status|statistik|komprimieren|entpacken|cache` laufen über `tet_core`; Pfade sind auf den Projektordner beschränkt. Eine gebündelte PC-Aktion (Workflow) benötigt immer eine Bestätigung, auch bei `allow_all_pc_actions`. Nur Standardbibliothek, keine neue Abhängigkeit.

### M5 – Gesten und Deck

Reine Engine und 26 Probe-Tests, lokale Kamera/Tracker mit Opt-in und Indikator, Deck-Rendering, Simulationsmodus, Maus-Fallback, Sicherheits-Gatekeeper. FPS nur gemessen berichten.

Umgesetzt in M5: `gesten/engine.py` (reine Engine, 21 Landmarken, One-Euro-Filter, Handzuordnung, Gesten `peace`, `ink`, `squeeze`, `explode`, `tidy`), `gesten/deck.py` (Qt-freies Deck-Modell: Karten, Orbs, Shelf, Reader, Partikel, Tintenspuren, Physik, `DeckEvent`), `gesten/tracker.py` (optionaler OpenCV/MediaPipe-Tracker, Opt-in, keine Aufzeichnung), `ui/deck_window.py` (PySide6-Deck mit Maus- und Tastatur-Fallback) sowie die Menücintegration `Ansicht → Deck öffnen` in `ui/main_window.py`. Karten, Orbs und Spuren werden weder gespeichert noch gesendet; die Kamera ist standardmäßig aus und wird beim Schließen des Decks freigegeben. FPS ist **ungeprüft**.

### M6 – Lokale Werkzeuge, Browser und Brahma-Funktionen

Lokale Plugins mit Manifest und expliziter Aktivierung, Boot-Sentry, optionale Offline-Spracherkennung, Desktop-Organizer nach Bestätigung, Window Context, System-Diagnose, Clipboard-Sentry (Opt-in), regelbasierte Selbstheilung sowie lokale Webrecherche und Browserautomatisierung. Stimmeingabe: Schalter in Einstellungen und Launcher, Standard AUS, sichtbarer Mikrofonindikator, nur offline (z. B. Vosk), Modell-Download nur nach Freigabe, keine Aufnahme speichern. Sprachausgabe besitzt einen eigenen Schalter. Browser-/Download-Aktionen bleiben nachvollziehbar; Downloads werden vor Nutzung geprüft, fremder Code nicht ungeprüft ausgeführt. Geheimnisse werden weder gespeichert noch protokolliert; lokale Aktions-, Ergebnis- und Fehlerprotokolle maskieren sensible Inhalte. Jede Änderung/Recovery braucht Backup, Vorschau und bei riskanten Schritten Bestätigung sowie Undo.

### M7 – Aufräumen (nur nach Rückfrage)

Nur Inventar erstellen: veralteter Code, alte Einstellungsdateien nach Migration und Tests für Altverhalten. Für jeden Kandidaten Import-/Referenzsuche und Testnachweis sammeln, Liste zur Freigabe vorlegen. Nichts löschen, verschieben oder neu schreiben. Erst nach ausdrücklicher Freigabe in eigenem Commit mit Git-Tag löschen; danach alle Tests und App-Start ausführen.

### Code-Cleanup & Architektur (ephemere Werkzeuge)

Die Projektwurzel enthielt während der Entwicklung viele experimentelle Skripte und Hilfsmittel, die ihre Aufgabe erfüllt haben oder nicht zum Produkt gehören. Diese wurden sauber sortiert:

- **Experimente & Hilfswerkzeuge** → `tools/`:
  `fix_method.py`, `fix_methods.py`, `fix_model.py`, `fix_sort.py`, `fix_storage.py`, `fix_toggled.py`,
  `add_duplicate.py`, `add_methods.py`, `add_save_state.py`, `_combine.py`, `_missing_gui.py`, `_missing2_gui.py`, `_missing3_gui.py`,
  `_patch_import_method.py`, `_patch_import_progress.py`, `_test_window.py`, `insert_method.py`,
  `korpus_bereinigen.py`, `korpus_laden.py`, `modify_graph.py`, `quellen_pruefung.py`, `replace_step.py`,
  `quick_test.py`, `run_training.py`, `run_training_full.py`, `train_small.py`, `tokeniser.py`,
  `vektor_gedaechtnis.py`, `convert_jsonl.py`, `copy_corpus.py`.
- **Kernmodule** (nicht berührt, nur umbenannt wenn nötig):
  `ki.py`, `ki_engine.py`, `ki_engine_torch.py`, `bilder.py`, `pc_steuerung.py`, `gedaechtnis.py`,
  `sprach_ausgabe.py`, `sprach_transformer.py`, `tokenizer.py`, `vektor_gedaechtnis.py`, `tet_watcher.py`, `torch_transformer.py`.
- **Kernpakete** (unverändert):
  `core/`, `gesten/`, `sammler/`, `ui/`, `eval/`, `tests/`.
- **Temporäre Module** im `core/` entfernt: `core/_fix.py`, `core/_test_syntax.py`.

Alle `tools/`-Skripte wurden syntaktisch geprüft (`py_compile` grün). Die App-Startpunkte `ki.py`, `tet_watcher.py` sowie das Modul `train_torch.py` bleiben unverändert und funktionieren weiter.

## M6.4 – Sprachausgabe & Trainingsexport (empfangen)

- [x] `/sprich <text>` und `/vorlesen <text>` für lokale Sprachausgabe (Windows SAPI, asynchron) implementieren und in `/hilfe` dokumentieren.
- [x] `/lernen export-zum-training` einführen: freigegebene Korrekturbeispiele als separater Kandidatensatz für Training markieren.
- [x] Tests für Sprachausgabe und Lernzyklus-Export ergänzt (`py_compile` grün, handle_command-Stub-Prüfung grün).
- [ ] UI-Steuerung für Sprachausgabe (Kontrollkästchen, Indikator, Sprache) – nach Freigabe.

### M9 – Paketierung

PyInstaller oder gleichwertige Windows-Paketierung, Lizenzhinweise, Build- und Smoke-Tests. Kein Auto-Update.

Die installierbare Desktop-App startet im Normalbetrieb ohne sichtbares Konsolenfenster, enthält ein eigenes Icon sowie Startmenü- und Desktop-Verknüpfungen und lässt sich an die Taskleiste anheften. Update-Prüfungen informieren lediglich; Download und Installation erfolgen nur nach ausdrücklicher Bestätigung.

## 7. Einstellungen, Risiken und Nachweisregeln

`config/settings.json` ist die geplante zentrale Einstellungsdatei. `einstellungen.json` wird bei Migration als Backup behalten und nicht ohne Freigabe gelöscht. Spracherkennung und Clipboard-Sentry sind standardmäßig AUS. Sprachmodelle werden erst nach ausdrücklicher Freigabe heruntergeladen.

Dateioperationen arbeiten standardmäßig in einem eigenen geschützten Arbeitsbereich. Zugangsdaten, API-Schlüssel und andere Geheimnisse werden aus Gedächtnis und Protokollen ausgeschlossen; sensible Inhalte werden vor Protokollierung oder Ausgabe maskiert. Löschen, Verschieben, Prozessbeenden, Herunterfahren und andere riskante Aktionen verlangen Bestätigung und Undo; `allow_all_pc_actions` darf diese Schutzregel nie umgehen. Installationen, Updates und Modelländerungen erfordern ebenfalls ausdrückliche Zustimmung. Alle Verarbeitung bleibt lokal, abgesehen von ausdrücklich gestarteten Internetfunktionen; diese verwenden keine KI-Dienste.

Behauptungen zu FPS, Fehlerbehebung und Eval-Verbesserung erfordern reproduzierbaren Test oder Messwert; andernfalls ausdrücklich „ungeprüft“. Kein Live-Sammler-Lauf ohne Freigabe; ein freigegebener Lauf umfasst höchstens fünf Seiten.
 