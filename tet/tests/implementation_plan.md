# Implementierungsplan â€“ TET Desktop & Next-Gen KI

TET (unsere lokale KI: eigenes RNN, PyTorch-Transformer, Engine in [ki_engine.py](file:///<Projektverzeichnis>/ki_engine.py)) wird zu einer modernen, nativen Windows-Desktop-App in **PySide6** ausgebaut. Das System vereint die bewÃ¤hrten Funktionen der bestehenden App mit einem schwebenden Launcher und Denkschritten (inspiriert von Brahma Echo), nativer Gestensteuerung im Raum (inspiriert von holo-gestures) und einer sauberen, automatisierten Daten- und Lern-Pipeline.

---

## User Review Required

> [!IMPORTANT]
> **Kernvorgaben strikt gewahrt:**
> 1. **Kein Webserver / kein Browser / kein QtWebEngine**: Alles lÃ¤uft in einem einzigen nativen Windows-Prozess mit PySide6 Widgets und QOpenGLWidget fÃ¼r das Gesten-Deck.
> 2. **TET als Gehirn**: Jede Textantwort stammt aus TETs Modellen und lokalem Wissen. Fremdmodelle bleiben als rein optionales Backend standardmÃ¤ÃŸig **AUS**.
> 3. **Sicherheit & Undo**: Destruktive Aktionen (LÃ¶schen, Verschieben, Prozesse beenden) erfordern **immer** BestÃ¤tigung + Undo â€“ `allow_all_pc_actions` darf dies nicht umgehen.
> 4. **Alte UI bleibt lauffÃ¤hig**: [oberflaeche.py](file:///<Projektverzeichnis>/oberflaeche.py) bleibt unverÃ¤ndert als Fallback startbar.
> 5. **Lizenzen**: HOLO ist MIT (Portierung mit Lizenzhinweis); Brahma Echo hat eine eigene Source-Available-Lizenz (nur Ideen Ã¼bernehmen, Code eigenstÃ¤ndig schreiben). Beide werden in der README gewÃ¼rdigt.

---

## 1. Bestandsaufnahme & Baseline-Messung

### 1.1 Hardware & Systemumgebung
- **Betriebssystem**: Windows 11 Pro (Build 10.0.26100)
- **CPU**: Intel Core i9-10885H @ 2.40 GHz (8 physische Kerne, 16 logische Prozessoren)
- **RAM**: 32,0 GB physischer Speicher
- **GPU**: Intel UHD Graphics + NVIDIA Quadro T2000 with Max-Q Design (Turing Mobile, 4 GB VRAM)
- **Python**: 3.13.7 (Global und in `.venv` / `.venv-1`)
- **PyTorch**: 2.14.0 (CPU-Modus aktiv)
- **BibliotheksprÃ¼fung fÃ¼r Python 3.13**:
  - `PySide6` (6.12.0): Vorkompilierte Windows-Wheels verfÃ¼gbar (`pyside6-6.12.0-cp310-abi3-win_amd64.whl`).
  - `opencv-python` (5.0.0.93): Vorkompilierte Windows-Wheels verfÃ¼gbar (`cp37-abi3-win_amd64.whl`).
  - `mediapipe` (1.1.0): Vorkompilierte Windows-Wheels verfÃ¼gbar (`mediapipe-1.1.0-py3-none-win_amd64.whl`).
  Alle drei Kernpakete lassen sich ohne C++-Compiler direkt in Python 3.13 installieren.

### 1.2 Module, Modelle & Datenbestand
- **Bibliotheksfreiheit von [ki_engine.py](file:///<Projektverzeichnis>/ki_engine.py)**:
  `ki_engine.py` nutzt **reines Python** (Standardbibliothek `json`, `math`, `random`, `struct`, `urllib`). Kein NumPy, kein PyTorch.
- **Modell-Dateien**:
  - `engine_modelle/tet_medium.pt`: 135,7 MB (33,9M Parameter, PyTorch Transformer mit RoPE, SwiGLU, KV-Cache)
  - `engine_modelle/tet_small.pt`: 25,9 MB (6,5M Parameter)
  - `engine_modelle/tet_nano.pt`: 4,56 MB (2M Parameter)
  - `modell.json`: 8,14 MB (Legacy Zeichen-RNN, reines Python)
  - `engine_modelle/sprach_transformer.json`: 2,35 MB (reiner Python Transformer)
  - `gan_mischung_v2/diskriminator.pt`: 11,5 MB (GAN fÃ¼r Bildgenerierung)
- **Datenmengen**:
  - `wissen.txt`: 175,5 KB (ca. 2.208 Zeilen Faktenwissen)
  - `soup_training_corpus.txt`: 237,4 KB
  - `bpe_vocab.json`: 12,7 KB (BPE-Vokabular mit 647 Tokens)
  - `code_daten/`: 36 Quellcodedateien in 16 Programmiersprachen (Python, C++, Rust, TS, Go etc.)
  - `gelernt.txt`: 4,1 KB (durch Websuche gelerntes Wissen)
  - `gedaechtnis.json`: 0,7 KB (persÃ¶nliches Nutzerprofil & Fakten)

### 1.3 Baseline-Messergebnisse ([eval/baseline.json](file:///<Projektverzeichnis>/eval/baseline.json))
Erstellt mit 60 TestfÃ¤llen ([eval/fragen_de.json](file:///<Projektverzeichnis>/eval/fragen_de.json)) Ã¼ber [eval/run_eval.py](file:///<Projektverzeichnis>/eval/run_eval.py):
- **Gesamt-Trefferquote**: **93,33 %** (56 von 60 Treffern)
  - *Wissen* (25 TestfÃ¤lle): **92,0 %** (23/25), Ã˜ Antwortzeit: **13,3 ms**
  - *Smalltalk* (15 TestfÃ¤lle): **93,33 %** (14/15), Ã˜ Antwortzeit: **0,41 ms**
  - *Befehle* (20 TestfÃ¤lle): **95,0 %** (19/20), Ã˜ Antwortzeit: **1.719,5 ms**
- **Antwortzeiten**:
  - Median: **1,14 ms** (Vektor-GedÃ¤chtnis & Smalltalk extrem schnell)
  - Durchschnitt: **578,8 ms** (beeinflusst durch Textgenerierung / `/transformer`)
  - P95: **111,8 ms**
- **Validierungsverlust (TET-Transformer `tet_medium.pt`)**:
  - Validierungsverlust: **1,4792**
  - Perplexity: **4,39**
  - Evaluierte Tokens: **16.640** auf 20 % Validierungssplit von `wissen.txt`

### 1.4 Analyse der bekannten Fehler der alten OberflÃ¤che ([oberflaeche.py](file:///<Projektverzeichnis>/oberflaeche.py))
1. **`AttributeError: btn_open_image` (Zeile 2250)**:
   `self.btn_open_image` existiert im Widget-Baum nicht. Nach Bildgenerierungsbefehlen stÃ¼rzt `_on_command_finished` ab, wodurch `auto_save_current_chat()` und `refresh_chat_list()` nicht mehr ausgefÃ¼hrt werden.
   *LÃ¶sung*: In der neuen Architektur meldet `tet_core` Bilder strukturiert als Event zurÃ¼ck; die UI bindet den Image-Viewer sauber an.
2. **`_is_busy` und geteiltes `_training_stop`-Event (Zeilen 69, 1363, 1751, 2074)**:
   WÃ¤hrend eines Trainings wird der gesamte Chat blockiert. Zudem teilen sich Background-Texttraining, GAN-Training und Transformer-Training dasselbe Event `self._training_stop`. Ein Stoppen eines Trainings bricht versehentlich alle ab.
   *LÃ¶sung*: EinfÃ¼hrung eines separaten `TaskManager` fÃ¼r Hintergrundjobs, der Jobs unabhÃ¤ngig startet, Ã¼berwacht und stoppt. Der Chat bleibt wÃ¤hrend Trainings voll ansprechbar.
3. **Leere Indikator-Stubs (Zeilen 2014â€“2021)**:
   `set_status`, `start_thinking_indicator` und `stop_thinking_indicator` sind leere `return`-Funktionen.
   *LÃ¶sung*: Echter Denkschritt-Stream ("TET denkt...") im UI, gespeist von Zwischenschritten aus `tet_core`.
4. **Toter Code fÃ¼r Dialoge (Zeilen 180, 1944)**:
   `open_settings_dialog` und `open_profile_dialog` werden nirgends aufgerufen, da die App stattdessen In-Place-Panels nutzt.
   *LÃ¶sung*: Saubere Bereinigung und Integration im neuen `QStackedWidget`.
5. **Theme per rekursivem Farb-Austausch (`apply_theme_colors`, Zeilen 123â€“163)**:
   Iteriert Ã¼ber `winfo_children()` und Ã¼berschreibt Widget-Attribute per String-Matching.
   *LÃ¶sung*: Zentrales Token-Designsystem (`ThemeManager`) mit CSS/QSS-Variablen. Akzent- und Hintergrundfarben bleiben dynamisch anpassbar.
6. **Wirkungslose Einstellungen**:
   - `build_automatic_report` wird berechnet, der `automatic`-Parameter in `_on_command_finished` jedoch verworfen.
   - `auto_speak` wird in den Einstellungen gespeichert, aber nirgends ausgewertet.
   - `allow_all_pc_actions` wird in `oberflaeche.py` nur gespeichert, aber in [pc_steuerung.py](file:///<Projektverzeichnis>/pc_steuerung.py#L192) ungeprÃ¼ft ausgewertet, was die BestÃ¤tigung auch fÃ¼r riskante Aktionen umgehen wÃ¼rde.
   *LÃ¶sung*: `tet_core` wertet Einstellungen zentral aus: `auto_tools` steuert echte Auswertungs-Badges; `auto_speak` triggert die Sprachausgabe; Sicherheitsrichtlinie erzwingt BestÃ¤tigung fÃ¼r riskante Aktionen bedingungslos.

---

## 2. Zielarchitektur, Ordnerstruktur und Datenfluss

### 2.1 Datenfluss-Diagramm
Alles lÃ¤uft in einem einzigen nativen Windows-Prozess:

```mermaid
graph TD
    subgraph UI_Layer [Native PySide6 BenutzeroberflÃ¤che]
        Launcher[Schwebender Launcher & Tray]
        MainWindow[Hauptfenster: Chat, Dashboard, Deck, Settings]
        GestenDeck[Gesten-Deck: QOpenGLWidget / QPainter]
        DenkAnzeige[Denkschritte & Status]
    end

    subgraph Core_Layer [TET Core & Orchestrierung]
        TetCore["tet_core.handle_command(text, context)"]
        TaskManager[TaskManager: UnabhÃ¤ngige Hintergrundjobs]
        SecurityLayer[Sicherheits- & BestÃ¤tigungs-Gatekeeper + Undo]
    end

    subgraph Intelligence_Layer [TET Lokale KI-Engine]
        IntentClassifier[Intent-Klassifikator]
        HybridRetrieval[Vektor-GedÃ¤chtnis & TF-IDF / SubwÃ¶rter]
        TetTransformer["TETTransformer (PyTorch 33.9M)"]
        PureEngine["ki_engine.py / EigeneKI (Legacy)"]
    end

    subgraph Gesture_Pipeline [Gesten-Subsystem]
        CamThread[Kamera-Thread OpenCV DShow]
        LandmarkWorker[MediaPipe HandLandmarker Worker]
        GestureEngine[Gesten-Engine: pure Python + One-Euro]
    end

    subgraph Data_Pipeline [Wissens- & Lern-Pipeline]
        Collector[Datensammler: Whitelist, Robots, Rate-Limit]
        Deduplicator[SÃ¤uberung & Deduplikation]
        Storage[wissen.txt, gelernt.txt, daten/gesammelt/]
    end

    %% Verbindungen
    Launcher --> TetCore
    MainWindow --> TetCore
    TetCore --> DenkAnzeige
    TetCore --> SecurityLayer
    SecurityLayer --> IntentClassifier
    IntentClassifier --> HybridRetrieval
    IntentClassifier --> TetTransformer
    IntentClassifier --> PureEngine
    
    CamThread --> LandmarkWorker
    LandmarkWorker --> GestureEngine
    GestureEngine --> GestenDeck
    GestureEngine -. Harmloser Aufruf .-> TetCore

    Collector --> Deduplicator
    Deduplicator --> Storage
    Storage --> HybridRetrieval
    TaskManager --> Collector
```

### 2.2 Geplante Ordnerstruktur

```text
<Projektverzeichnis>\
â”œâ”€â”€ core/                       # TET-Kern (UI-unabhÃ¤ngig)
â”‚   â”œâ”€â”€ __init__.py
â”‚   â”œâ”€â”€ tet_core.py             # Zentraler Einstiegspunkt: handle_command()
â”‚   â”œâ”€â”€ task_manager.py         # Job-Verwaltung mit Start/Stop/Status
â”‚   â”œâ”€â”€ security.py             # BestÃ¤tigung, Undo-Stack, Not-Aus, Whitelist
â”‚   â””â”€â”€ theme.py                # Design-Tokens & Farb-Management
â”œâ”€â”€ ui/                         # Native PySide6 OberflÃ¤che
â”‚   â”œâ”€â”€ __init__.py
â”‚   â”œâ”€â”€ app.py                  # QApplication Lifecycle
â”‚   â”œâ”€â”€ launcher.py             # Schwebender Launcher mit Edge-Snapping & Tray
â”‚   â”œâ”€â”€ main_window.py          # Dashboard, Chat, Training, GedÃ¤chtnis, Einstellungen
â”‚   â”œâ”€â”€ thought_widget.py       # Sichtbare "Denkschritte"
â”‚   â””â”€â”€ styles.py               # Zentrale QSS-Stylesheets mit Token-Interpolation
â”œâ”€â”€ gesten/                     # Gestensteuerung (HOLO-Port)
â”‚   â”œâ”€â”€ __init__.py
â”‚   â”œâ”€â”€ engine.py               # Reine Python-Gestenlogik, 21 Landmarks, One-Euro
â”‚   â”œâ”€â”€ tracker.py              # QThread: OpenCV DirectShow + MediaPipe
â”‚   â”œâ”€â”€ deck.py                 # PySide6 Gesten-Deck Widget (Orbs, Karten, Physik)
â”‚   â””â”€â”€ adapter.py              # Bindeglied: Orbs/Karten <-> TET-Datenquellen
â”œâ”€â”€ sammler/                    # Datensammlung & Lernkorpus
â”‚   â”œâ”€â”€ __init__.py
â”‚   â”œâ”€â”€ pipeline.py             # Fetch, Clean, Deduplicate, Store
â”‚   â”œâ”€â”€ robots.py               # Robots.txt & Rate-Limiter
â”‚   â””â”€â”€ indexer.py              # Einspeisung in Vektor-GedÃ¤chtnis & Trainingskorpus
â”œâ”€â”€ config/                     # Zentrale Konfiguration
â”‚   â”œâ”€â”€ sources.json            # Whitelist fÃ¼r Datensammlung
â”‚   â”œâ”€â”€ gestures.json           # Schwellwerte & erlaubte Gestenaktionen
â”‚   â”œâ”€â”€ learned_rules.json      # Gelernte Verhaltensregeln
â”‚   â””â”€â”€ settings.json           # App-Einstellungen
â”œâ”€â”€ eval/                       # Evaluation & Messungen
â”‚   â”œâ”€â”€ fragen_de.json          # Feste Testsuite
â”‚   â”œâ”€â”€ run_eval.py             # Messskript
â”‚   â””â”€â”€ baseline.json           # Gespeicherte MessstÃ¤nde
â”œâ”€â”€ models/                     # Lokale Modelldateien
â”‚   â””â”€â”€ hand_landmarker.task    # MediaPipe HandLandmarker Modell (Apache-2.0)
â”œâ”€â”€ oberflaeche.py              # Alte Tkinter-App (bleibt als Fallback unberÃ¼hrt)
â”œâ”€â”€ ki.py, ki_engine.py, ...    # Bestehende Module (erweitert, nicht gebrochen)
â””â”€â”€ tests/                      # Pytest-Testsuite
```

---

## 3. UI-Entscheidung & Komponenten

### 3.1 Framework: PySide6
- **BegrÃ¼ndung**: Offizielles Qt-Binding von The Qt Company, nahtlos mit Python 3.13 auf Windows kompatibel, hervorragende Performance, native Windows-Integration (DPI-Awareness, DirectShow, OpenGL).
- **Kein Browser / Kein QtWebEngine**: Reines Widget- und QPainter/OpenGL-Rendering.

### 3.2 UI-Komponenten
1. **Schwebender Launcher (`LauncherWindow`)**:
   - Schlanke Pille am oberen oder seitlichen Bildschirmrand.
   - **Edge-Snapping**: Rastet sanft an den BildschirmrÃ¤ndern ein.
   - **Always-on-Top**: Per Klick oder Shortcut (`Strg+Leertaste` oder Tastaturfolge `tet`) fokussierbar.
   - **System Tray**: LÃ¤uft minimiert im Hintergrund, mit Tray-MenÃ¼ fÃ¼r Schnellstart und Not-Aus.
2. **Hauptfenster (`TETMainWindow`)**:
   - `QStackedWidget` mit Seiten:
     - **Dashboard**: Modellstatus (RNN, Transformer, Parameter, VRAM/RAM), System-Statistiken, Schnellaktionen.
     - **Chat**: Rollenbasiertes Layout, Auto-Scroll, Tastatur-Shortcuts, "+" SchnellbefehlsmenÃ¼.
     - **Denkschritte**: Einklappbare Kette der Denk- und Arbeitsschritte aus `tet_core` ("Klassifiziere...", "Semantische Suche in wissen.txt...", "Synthetisiere Antwort...").
     - **Training**: Live-Kurven fÃ¼r Epochen, Loss und Perplexity, getrennt steuerbar fÃ¼r Text und Bild-GAN.
     - **Daten & Offenbarung**: Holografische Deck-Ansicht + klassische Tabellen-Fallbackliste fÃ¼r den Datenbestand.
     - **GedÃ¤chtnis & Profil**: Fakten ansehen, korrigieren, lÃ¶schen mit Undo.
     - **Einstellungen**: Design-Farben (Hintergrund, Akzent), SchriftgrÃ¶ÃŸen, Auto-Auswertung, Auto-Speak, Sicherheit.
3. **Zentrales Token-Designsystem (`ThemeManager`)**:
   - Keine Ad-hoc-Farbwerte. Definierte Tokens: `--bg-primary`, `--bg-surface`, `--accent`, `--accent-hover`, `--text-primary`, `--text-muted`, `--border`.
   - Live-Umschaltung ohne Neustart.
4. **Entscheidung Gesten-Deck Rendering**:
   - **Wahl: `QOpenGLWidget` (mit QPainter im paintGL)**.
   - *BegrÃ¼ndung*: Liefert hardwarebeschleunigtes Blending fÃ¼r das gespiegelte Kamera-Frame, Karten-Schatten, Glow-Effekte und Partikel. Auf der Quadro T2000 / Intel UHD werden damit stabile 60 FPS erreicht, ohne QML-Overhead oder Qt Quick 3D AbhÃ¤ngigkeiten.

---

## 4. Datensammler & Kontinuierliches Lernen

### 4.1 Pipeline-Architektur
1. **Whitelist (`config/sources.json`)**:
   Nur explizit freigegebene Domains und Feeds dÃ¼rfen abgefragt werden.
2. **Robots.txt & HÃ¶flichkeit**:
   - `urllib.robotparser` prÃ¼ft Berechtigung vor jedem Abruf.
   - Rate-Limit: Mindestens 2,0 Sekunden Pause pro Domain.
   - Timeout: 10 Sekunden pro HTTP-Anfrage.
   - User-Agent: `TET-Knowledge-Bot/1.0 (+local-desktop-assistant)`.
3. **SÃ¤uberung & Filterung**:
   - HTML zu Klartext via `html.parser` (keine externen Webserver-Bibliotheken).
   - Extraktion von Haupttexten; Entfernung von MenÃ¼s, Cookies und Werbung.
   - Sprachfilterung: `detect_language()` stellt deutsche oder englische Relevanz sicher.
4. **Deduplikation & Speicherung**:
   - SHA-256-Hash pro Satz und Absatz.
   - Speicherung in `daten/gesammelt/` mit Metadaten: `{"quelle": url, "datum": timestamp, "text": inhalt}`.
5. **Nutzbarkeit fÃ¼r TET**:
   - **Retrieval**: Wird direkt vom Vektor-GedÃ¤chtnis (`vektor_gedaechtnis.py`) als Wissensquelle indiziert.
   - **Trainingskorpus**: Automatisches AnhÃ¤ngen an `soup_training_corpus.txt` fÃ¼r die nÃ¤chste Trainingsrunde.

---

## 5. KI-Verbesserungen von TET

| MaÃŸnahme | Umsetzung | Erwarteter Effekt | Messmethode |
|---|---|---|---|
| **Hybrides Retrieval** | Kombination aus TF-IDF/Subwort-Vektoren ([vektor_gedaechtnis.py](file:///<Projektverzeichnis>/vektor_gedaechtnis.py)) und Keyword-Matching Ã¼ber `wissen.txt`, `gelernt.txt` und gesammelte Daten | Antworten finden auch bei verÃ¤nderten Wortformen zielsicher den richtigen Fakt | Trefferquote in [eval/fragen_de.json](file:///<Projektverzeichnis>/eval/fragen_de.json) steigt von 93,3 % auf >96 % |
| **Retrieval-Augmented Generation (RAG)** | Relevante Fakten werden strukturiert vor den Prompt gesetzt; `TETTransformer` formuliert eine flÃ¼ssige Antwort | FlÃ¼ssige, grammatikalisch stimmige SÃ¤tze statt reiner Faktenfetzen | Menschliche Lesbarkeit + Eval-PlausibilitÃ¤t |
| **Transparente Quellenangaben** | Antwort annotiert genutzte Dokumente/Dateizeilen (z. B. `[Quelle: wissen.txt]`) | Volle Nachvollziehbarkeit, kein Halluzinieren | Vorhandensein des Quellen-Tags in generierten Antworten |
| **Automatischer Checkpoint-Vergleich** | Nach TrainingslÃ¤ufen wird automatisch [eval/run_eval.py](file:///<Projektverzeichnis>/eval/run_eval.py) ausgefÃ¼hrt | Nur Modelle mit geringerem Validierungsverlust werden aktiv geschaltet | Val-Loss (< 1,47) und Perplexity (< 4,3) |
| **Dynamische Lernregeln (`config/learned_rules.json`)** | Nutzeranweisungen (z. B. "Antworte prÃ¤gnant") flieÃŸen in die Prompt-Struktur ein | Personalisierte Antworten ohne Umprogrammieren | Testfall-Validierung spezifischer Regeln |
| **Fremdmodell-Schnittstelle (Optional)** | Abstrakte Backend-Schnittstelle `ModelBackend`; standardmÃ¤ÃŸig **AUS** | FlexibilitÃ¤t fÃ¼r spÃ¤tere Freigabe | Nur nach Freigabe im Plan |

---

## 6. Brahma-Echo-Funktionen: Bewertung & PrioritÃ¤t

| Funktion | Idee aus Brahma Echo | Umsetzung mit TET | Aufwand | Nutzen (1â€“5) | Risiko / Sicherheit |
|---|---|---|---|---|---|
| **Schwebender Launcher** | Edge-snapping Capsule, always-on-top, Schnellsuche | PySide6 Widget mit QPropertyAnimation & QSystemTrayIcon | **M** | **5** | Gering (reines UI) |
| **Sichtbare Denkschritte** | "Thinking Stream" mit Schritten bis zur Antwort | `tet_core` yieldet Zwischenschritte an UI-Badge | **S** | **5** | Keine |
| **System Diagnostics** | Monitoring von CPU, RAM, Akku, Festplatte | PySide6 Dashboard-Karten via `psutil` / Windows CIM | **S** | **4** | Keine |
| **Clipboard Sentry** | Zwischenablage-Ãœberwachung mit AktionsvorschlÃ¤gen | `QClipboard.dataChanged` mit Opt-in in Einstellungen; fragt vor Aktion | **S** | **3** | Gering (keine Speicherung sensibler Daten) |
| **Auto-Heal / Self-Patching** | Automatische Fehlerbehebung bei Crashes | Watchdog fÃ¤ngt Exceptions, erstellt Git-Branch + Diff-Vorschau; **nur mit NutzerbestÃ¤tigung und Rollback** | **L** | **4** | Mittel (darf nie ungefragt patchen) |
| **Desktop Organizer** | Unordnung auf dem Desktop automatisch aufrÃ¤umen | Plugin in `pc_steuerung.py` mit Diff-Vorschau und Undo | **M** | **3** | Mittel (LÃ¶schen/Verschieben nur nach BestÃ¤tigung) |
| **Window Context** | Aktiven Fenstertitel fÃ¼r gezielten Kontext nutzen | `win32gui.GetWindowText` fÃ¼r Kontext-Erkennung, keine Screenshot-Speicherung | **M** | **3** | Gering |
| **Playwright Browser MCP** | Headless Browser-Automatisierung | StandardmÃ¤ÃŸig **AUS**, nur als optionales Plugin | **L** | **2** | Hoch (Webseiten-Aktionen) |
| **Google Workspace / Cloud** | Gmail/Drive/Kalender Anbindung | EntfÃ¤llt (Widerspricht TETs Offline-IdentitÃ¤t) | **L** | **1** | Hoch (Cloud-Authentifizierung) |

---

## 7. Native Gestensteuerung (HOLO-Port)

### 7.1 Gesten-Architektur
- **`gesten/engine.py`**:
  - Reines Python, unabhÃ¤ngig von OpenCV und PySide6.
  - Verarbeitet pro Hand 21 Landmark-Punkte `(x, y, z)` mit Zeitstempel.
  - Implementiert den **One-Euro-Filter** (Casiez et al.) zur RauschunterdrÃ¼ckung bei feinen Bewegungen und Latenzminimierung bei schnellen Gesten.
  - Hand-IdentitÃ¤ts-Tracking Ã¼ber minimale Palm-Distanz (`assign_hands`), um Slot-Swapping zu verhindern.
  - Portiert alle Schwellwerte aus `holo.html`:
    - `PINCH_IN = 0.30`, `PINCH_OUT = 0.42`, `PINCH_EARN = 2` (Frames)
    - `AMP = 1.45` (zentraler Greifradius fÃ¼r den gesamten Bildschirm)
    - `SPAN_MIN = 0.025` (Ausblenden von Hintergrund-Phantomen)
- **`gesten/tracker.py`**:
  - `QThread` Worker-Thread fÃ¼r Kamera & MediaPipe.
  - Kamera-Capture via `cv2.VideoCapture(0, cv2.CAP_DSHOW)` unter Windows fÃ¼r minimale Latenz.
  - MediaPipe `HandLandmarker` mit lokalem Modell [models/hand_landmarker.task](file:///<Projektverzeichnis>/models/hand_landmarker.task) (Apache-2.0).
  - Frame-Dropping: Wenn der UI-Thread beschÃ¤ftigt ist, wird der Ã¤ltere Frame verworfen, um Lags zu verhindern.
- **`gesten/deck.py`**:
  - PySide6 `QOpenGLWidget` mit Physik-Engine (TrÃ¤gheit, Federn, Wurfgeschwindigkeit).
  - Darstellung von Orbs (TET-Kategorien) und Karten (Fakten/Dateien).
  - Shelf am rechten Rand zum Andocken von Karten.
  - Reader-Modus fÃ¼r Kartendetails.
  - `--sim` Simulationsmodus (synthetische Handbewegungen) & Maus-Fallback (keine Kamera erforderlich).
- **Portierung der 26 TestfÃ¤lle aus `holo.html?probe=1`**:
  VollstÃ¤ndige Implementierung als automatisierte Unit-Tests in `tests/test_gesten_engine.py`:
  1. `gates` (Pinch-, Faust- und HandflÃ¤chen-Schwellwerte)
  2. `openOrb` (Antippen Ã¶ffnet Orb und fÃ¤chert Karten auf)
  3. `grab` (Pinch greift Karte)
  4. `drag` (Ziehen bewegt Karte)
  5. `flick` (Schneller Wurf verleiht Geschwindigkeit)
  6. `dock` (Ziehen an den rechten Rand dockt an)
  7. `zoom` (Zwei-Hand-Pinch zoomt die Szene)
  8. `pull` (Kraft-Zug-Geste)
  9. `clap` (Klatschen / AufrÃ¤umen)
  10. `open` (Antippen Ã¶ffnet Reader)
  11. `close` (Pinch schlieÃŸt Reader)
  12. `spin` (Handdrehung rotiert Objekt)
  13. `target` (Z-Order: oberste Karte gewinnt Treffer)
  14. `dismiss` (Wegschnippen lÃ¤sst Karte verdampfen)
  15. `stretch` (Zwei-Hand-Aufziehen Ã¶ffnet Karte groÃŸ)
  16. `ink` (Zeigefinger zeichnet Licht im Raum)
  17. `push` (Repulsor-Geste stÃ¶ÃŸt Objekte weg)
  18. `scroll` (HandflÃ¤chen-Wischen scrollt Reader)
  19. `squeeze` (ZusammendrÃ¼cken fasst Karte per TET zusammen und liest vor)
  20. `jarvis` (JARVIS-Modus kommentiert mit TETs Stimme)
  21. `tidy` (Beide HandflÃ¤chen wischen nach unten zum AufrÃ¤umen)
  22. `peace` (Peace-Zeichen âœŒ setzt Szene zurÃ¼ck)
  23. `peaceObjs` (Objektbestand bleibt nach Peace erhalten)
  24. `explode` (Modell auseinanderziehen)
  25. `ghostnan` (Doppelte Hand-Erkennung erzeugt kein NaN)
  26. `noframeerr` (Fehlerfreie AusfÃ¼hrung der Frame-Loop)
- **Sicherheits-Gatekeeper fÃ¼r Gesten**:
  - Gesten dÃ¼rfen **ausschlieÃŸlich** Lese- und Ansichtsaktionen auslÃ¶sen (Ansicht wechseln, Karte Ã¶ffnen, zusammenfassen, vorlesen, resetten).
  - Riskante PC-Aktionen (LÃ¶schen, Verschieben, Herunterfahren) sind in `config/gestures.json` strikt **verboten**.
  - Sichtbarer Kamera-Indikator (grÃ¼ner Punkt) und physischer Stop-Button im UI.
  - Kamerabilder werden zu keinem Zeitpunkt persistent gespeichert oder Ã¼ber das Netzwerk versendet.

---

## 8. Meilenstein-Plan (M1 â€“ M7)

### Meilenstein 1 (M1): Kern-Architektur, TaskManager & Bereinigung
- **Ziel**: Saubere Trennung von UI und Kern; Behebung alter Fehler; TaskManager; Git-Checkpoint.
- **Dateien**: `core/tet_core.py`, `core/task_manager.py`, `core/security.py`, `tests/test_tet_core.py`.
- **Tests**: Pytest-Tests fÃ¼r `handle_command`, Job-Lifecycle im TaskManager, Not-Aus-Schutz.
- **Akzeptanzkriterien**: Alle Altfeld-Befehle laufen Ã¼ber `tet_core`; `_is_busy` blockiert nicht mehr; Trainingsjobs stoppen unabhÃ¤ngig; 100 % bestehende Tests grÃ¼n.

### Meilenstein 2 (M2): Kontinuierlicher Datensammler & Lernkorpus
- **Ziel**: Automatische, saubere Datensammlung mit Whitelist und Retrieval-Integration.
- **Dateien**: `sammler/pipeline.py`, `sammler/robots.py`, `sammler/indexer.py`, `config/sources.json`, `tests/test_sammler.py`.
- **Tests**: Pytest-Tests fÃ¼r Robots-Parsing, Rate-Limiting, Deduplikation und Vektor-Index-Update.
- **Akzeptanzkriterien**: Crawler hÃ¤lt 2s Rate-Limit ein; neue Daten flieÃŸen nachweisbar in das Vektor-GedÃ¤chtnis ein.

### Meilenstein 3 (M3): KI-Verbesserungen von TET & Eval-Steigerung
- **Ziel**: RAG, Quellenangaben, dynamische Lernregeln und messbare QualitÃ¤tssteigerung.
- **Dateien**: `core/tet_core.py`, `config/learned_rules.json`, `eval/run_eval.py`.
- **Tests**: Automatische Eval-Messung gegen [eval/baseline.json](file:///<Projektverzeichnis>/eval/baseline.json).
- **Akzeptanzkriterien**: Trefferquote steigt von 93,3 % auf mindestens 96,0 %; Antworten enthalten Quellenangaben; Validierungsverlust sinkt oder bleibt stabil (< 1,48).

### Meilenstein 4 (M4): Native PySide6 Desktop-App (Launcher & Dashboard)
- **Ziel**: VollstÃ¤ndige native Windows-Desktop-OberflÃ¤che mit Brahma-Echo Ã„sthetik.
- **Dateien**: `ui/launcher.py`, `ui/main_window.py`, `ui/thought_widget.py`, `ui/styles.py`.
- **Tests**: GUI-Unit-Tests (PySide6 QTest), Start- und InteraktionsprÃ¼fung.
- **Akzeptanzkriterien**: Launcher dockt an RÃ¤ndern ein; Denkschritte werden live gestreamt; alle 14 Hauptfunktionen der alten App sind im Dashboard/Chat erreichbar; [oberflaeche.py](file:///<Projektverzeichnis>/oberflaeche.py) bleibt parallel startbar.

### Meilenstein 5 (M5): Native Gesten-Engine & HOLO-Deck
- **Ziel**: Gestensteuerung im Raum mit PySide6 QOpenGLWidget und 26 Probe-Tests.
- **Dateien**: `gesten/engine.py`, `gesten/tracker.py`, `gesten/deck.py`, `gesten/adapter.py`, `models/hand_landmarker.task`, `tests/test_gesten_engine.py`.
- **Tests**: Portierte 26 TestfÃ¤lle laufen in Pytest mit synthetischen Landmarks durch (26/26 PASS).
- **Akzeptanzkriterien**: Mindestens 30 FPS bei aktivem Tracking auf der Hardware; Squeeze-Geste fasst Karte zusammen und liest vor; Maus-Fallback funktioniert reibungslos.

### Meilenstein 6 (M6): Brahma-Echo Desktop-Integration & Selbstheilung
- **Ziel**: System-Diagnostics, Clipboard-Sentry, Auto-Heal mit Diff-Vorschau.
- **Dateien**: `core/diagnostics.py`, `core/auto_heal.py`, `ui/diff_dialog.py`, `tests/test_auto_heal.py`.
- **Tests**: Simulierte Exceptions und Verifikation des Diff-/Rollback-Mechanismus.
- **Akzeptanzkriterien**: CPU/RAM-Karten im Dashboard; Auto-Heal verlangt zwingend Nutzerfreigabe vor jedem Patch; Undo stellt Ausgangszustand wieder her.

### Meilenstein 7 (M7, Optional): Polish & Windows-Paketierung
- **Ziel**: Standalone Windows-Executable oder sauberer Starter (`tet.bat`), Dokumentation.
- **Dateien**: `README.md`, `THIRD_PARTY_NOTICES.md`, `build_exe.py`.
- **Tests**: Smoke-Test auf sauberem System ohne Python im globalen PATH.
- **Akzeptanzkriterien**: Startet per Doppelklick in unter 3 Sekunden.

---

## 9. Risiken & Offene Fragen

### 9.1 Risiken & Mitigationen
1. **PyTorch CPU-Latenz bei groÃŸen Transformer-Antworten**:
   *Mitigation*: Streaming-Generierung (`stream_generate`) zeigt erste Tokens nach < 100 ms an; `tet_medium.pt` ist auf 33,9M Parameter optimiert; Vorberechnung im KV-Cache.
2. **Kamera- und MediaPipe-Performance**:
   *Mitigation*: DirectShow (`CAP_DSHOW`) unter Windows; Frame-Dropping im Tracker-Thread; QOpenGLWidget fÃ¼r hardwarebeschleunigtes Blending.
3. **Selbstheilung modifiziert versehentlich kritischen Code**:
   *Mitigation*: Strenges Git-Checkpointing; Diff-Dialog mit Syntax-Check vor jeder Ã„nderung; bedingungsloses Rollback bei Fehlern.

---

## Open Questions

> [!IMPORTANT]
> Bitte prÃ¼fe folgende 5 Fragen vor Beginn der Umsetzung:

1. **Launcher-Aktivierung**:
   Soll der schwebende Launcher standardmÃ¤ÃŸig per globalem Hotkey (z. B. `Strg+Leertaste`) oder weiterhin primÃ¤r Ã¼ber die getippte Tastenfolge `tet` aufgerufen werden?
2. **Standard-Startansicht**:
   MÃ¶chtest du beim Starten der App direkt den schwebenden Launcher auf dem Desktop sehen (mit Klick zum Ã–ffnen des Hauptfensters) oder soll sich das Hauptfenster (Chat/Dashboard) sofort Ã¶ffnen?
3. **Datensammler-Quellen**:
   Gibt es bestimmte Webseiten oder RSS-Feeds (z. B. deutsche Wikipedia-Zusammenfassungen, Tech-News, Dokumentationen), die als erste Standard-EintrÃ¤ge in `config/sources.json` aufgenommen werden sollen?
4. **Gesten-Kamera-Start**:
   Soll die Kamera-Erkennung fÃ¼r das Gesten-Deck automatisch beim Ã–ffnen des Decks starten oder immer erst nach manuellem Klick auf "Kamera aktivieren" (Privacy-by-Default)?
5. **Erstes Fremdmodell-Backend**:
   FÃ¼r das spÃ¤tere optionale Backend (standardmÃ¤ÃŸig AUS): Bevorzugst du dafÃ¼r spÃ¤ter GGUF-Modelle via `llama-cpp-python` oder reines PyTorch/ONNX?

---

## Verification Plan

### Automated Tests
- Feste Evaluation:
  ```powershell
  .venv\Scripts\python.exe eval\run_eval.py
  ```
  Erwartetes Ergebnis: Trefferquote >= 93,3 %, Val-Loss <= 1,48.
- Pytest Unit- & Integrationstests:
  ```powershell
  .venv\Scripts\python.exe -m pytest -v
  ```
  Erwartetes Ergebnis: Alle 19 bestehenden Tests + alle neuen Tests grÃ¼n.
- Gesten-Probe-Tests:
  ```powershell
  .venv\Scripts\python.exe -m pytest tests/test_gesten_engine.py -v
  ```
  Erwartetes Ergebnis: 26 von 26 portierten HOLO-TestfÃ¤llen bestanden.

### Manual Verification
1. Start der PySide6 App: Launcher erscheint, Edge-Snapping an den RÃ¤ndern testen.
2. Chat testen: "Was ist ein neuronales Netz?" -> Sichtbare Denkschritte laufen durch, formatierte Antwort erscheint mit Quellenangabe.
3. Gesten-Deck: `--sim` starten, Orbs und Karten greifen, Reader Ã¶ffnen, Squeeze testen.
4. Alte Tkinter-App starten: `python oberflaeche.py` startet weiterhin fehlerfrei als Fallback.
