# Walkthrough M3 – Native PySide6-Desktop-Oberfläche

Datum: 2026-10-17

## Umfang und Zielsetzung

- Vollständige Bereitstellung der nativen Windows-Desktop-Oberfläche mit PySide6 (`ui/main_window.py`).
- Kein Browser-UI, kein Webserver, kein QtWebEngine.
- Strikte Trennung von UI und Kern: Alle Aktionen, Chats, Befehle und Werkzeuge laufen über `tet_core.handle_command`.
- Vollständige Umsetzung der relevanten Projekt-Checklisten für die aktuelle Desktop-App.

---

## Umgesetzte Komponenten und Funktionen

### 1. Chat-Verwaltung & Multi-Conversation
- **Mehrere getrennte Chats:** Erstellen (`+ Neuer Chat`), Laden, automatisches Speichern in `unterhaltungen/` nach jeder Antwort.
- **Organisation & Suche:** Suchfeld filtert Chats nach Name und Nachrichteninhalten.
- **Kontextmenü für Chats:** Umbenennen, Anheften (Pinned Chat mit Sternsymbol), Projektkontext zuordnen (`_project_context`), Exportieren und Importieren von Unterhaltungen.
- **Sicherheitsabfrage:** Löschen einzelner Unterhaltungen verlangt eine explizite Bestätigung (`QMessageBox.question`).

### 2. Chat-Darstellung & Eingabe
- **Original-Farbschema:** Tiefes Mitternachtsblau (`#0b1220`) als Hauptfenster, `#0f172a` für Sidebar und Chat-Transkript, `#111c2f` mit Kontur `#1e3a5f` für Header, Karten und Composer.
- **Rollenfarben exakt wie im Original:**
  - Du: `#60a5fa` (Helles Blau, bold)
  - KI: `#f8fafc` (Reinweiß, bold)
  - Transformer: `#c084fc` (Violett, bold)
  - PC: `#93c5fd` (Cyan/Hellblau, bold)
  - System: `#93a4bd` (Muted/Italic)
  - Textkörper: `#cbd5e1`
- **Eingabezeile:** Blauer Rand (`#2563eb`), Button `+` (`#172033` mit `#93c5fd`), Senden-Button (`#1a73e8` mit Text `Senden  ➤`).
- **Gedankenanzeige (`thoughts_label`):** Reale Denkschritte aus dem `on_thought`-Stream von `tet_core` werden live dargestellt.

### 3. Dashboard-Hauptansicht (QStackedWidget)
- Nahtloser Wechsel zwischen **Chat-Arbeitsbereich** (`show_chat()`) und **Übersicht** (`show_dashboard()`) direkt über die Sidebar-Navigation.
- **Hero-Bereich:** "AI WORKSPACE" (`#60a5fa`), "Lokale KI-Übersicht" (22pt bold), Statuschip ("RNN bereit · Transformer bereit" auf `#172554` mit `#93c5fd`).
- **4 Übersichtskarten (2x2 Grid):** "KI-Modelle & Neuronen", "Daten & Wissen", "Pipelines", "Monitoring & Diagnose".
- **Schnellzugriff:** 6 Aktionsbuttons in den markanten Originalfarben ("🖼️ Letztes Bild", "⚡ RNN trainieren", "🔮 Transformer", "🧠 Profil & Fakten", "✨ Offenbarung", "⚙ Einstellungen").
- **Letzte Aktivität:** Statusanzeige für Hintergrundaufgaben und Diagnosedaten.

### 4. Modelltraining mit Live-Fortschritt
- Eigenständiger Trainingsdialog für Basis-RNN, Transformer und Dauertraining.
- Unabhängiger Start und Stopp über den `TaskManager` – der Chat bleibt während des Trainings voll bedienbar.
- Metrikenanzeige: Epoche, Train-Loss, Val-Loss.

### 5. Offenbarung (Datenbestand-Viewer)
- Native Baum- und Listenansicht für `wissen.txt`, `code_daten/`, `unterhaltungen/` und Sammlerdateien.
- Paging und Begrenzung für große Dateien, Statistik über Dateianzahl und Datenmenge.

### 6. Profil & Gedächtnis
- Anzeige des lokalen Gedächtnisses (`gedaechtnis.json`) über `gedaechtnis.py`.
- Fakten gezielt ansehen, filtern, bearbeiten und einzeln löschen.
- Gedächtnis-Reset nur nach Sicherheitsabfrage und mit Undo-Möglichkeit.

### 7. Darstellung & Barrierefreiheit
- Zentrale Themes über `core/theme.py`: Helles Design, dunkles Design und Systemfarben.
- Anpassbare Hintergrund- und Akzentfarben mit Live-Vorschau (`QColorDialog`).
- Skalierung und einstellbare Schriftgröße (`font_size`).
- Einklappbare Seitenleiste per Schaltfläche.
- Toggles für automatische Textauswertung, Sprachausgabe/Vorlesen und Dialogtraining.
- Separater Schalter für Offline-Spracherkennung (Standard AUS).

### 8. System-Integration
- Windows-Tray-Icon (`QSystemTrayIcon`) mit Minimieren/Wiederherstellen.
- Globaler Hotkey `Strg+Alt+T` (`RegisterHotKey`) zum schnellen Einblenden.
- Destruktive Aktionen (Löschen, Verschieben, Beenden, Herunterfahren) triggern den modalen Bestätigungsdialog der UI über `_ConfirmationBridge`.

---

## Verifikation und Testergebnisse

### 1. UI-Fokustests (`tests/test_ui.py`)
```text
tests/test_ui.py .........                                                                [100%]
9 passed in 12.79s
```
Geprüfte Szenarien:
- `test_main_window_starts_with_local_chat`: Start des Hauptfensters im lokalen Chat-Modus.
- `test_chat_routes_prompt_through_core_and_saves`: Durchleitung durch `tet_core` und automatisches Speichern.
- `test_shift_enter_keeps_newline_in_composer`: Tastaturverhalten (Shift+Enter = Zeilenumbruch).
- `test_new_chat_clears_composer_and_transcript`: Zurücksetzen bei neuem Chat.
- `test_saved_conversation_loads_through_core`: Laden und Fortsetzen inkl. Projektkontext und Pinned-Status.
- `test_memory_dialog_uses_core_and_closes_cleanly`: Öffnen und Schließen des Gedächtnisdialogs.
- `test_dashboard_requests_status_through_core`: Status- und Hardware-Abfrage des Dashboards.
- `test_data_viewer_loads_files_only_through_core`: Datei-Viewer greift nur über den Kern zu.
- `test_last_image_preview_uses_core_svg_payload`: Bildvorschau verwendet sichere SVG-Nutzlast.

### 2. Vollständige Testsuite
```text
.................................................................. [ 53%]
..........................................................               [100%]
124 passed, 6 subtests passed in 7.93s
```
Alle 124 Tests (Core, Security, Sammler, Transformer, Gedächtnis, PC-Steuerung, UI) sind grün.

---

## Screenshots der Oberfläche

![TET Chat-Oberfläche](./walkthrough_m3_chat.png)
*Abbildung 1: Hauptfenster mit Seitenleiste, Chatverlauf, Rollenfarben und Gedankenanzeige.*

![TET Dashboard und Diagnose](./walkthrough_m3_dashboard.png)
*Abbildung 2: Dashboard mit Modellstatus, CPU/RAM-Auslastung und Schnellaktionen.*

---

## Status und nächste Schritte

Meilenstein **M3** ist vollständig umgesetzt, getestet und dokumentiert.
Gemäß den Projektregeln in `AGENTS.md` wird vor Beginn des nächsten Meilensteins (**M4: KI-Verbesserungen und lokale Modellverwaltung**) auf die ausdrückliche Freigabe des Nutzers gewartet.
