# TET â€“ Implementation Plan v2

> Aktualisiert am 12.10.2026 gemÃ¤ÃŸ Freigabe mit Korrekturen.

---

## Architektur-Entscheidungen (beantwortet)

| Nr. | Entscheidung |
|-----|-------------|
| 1 | **Launcher**: Globaler Hotkey `Strg+Alt+T` (Standard, einstellbar). Registriert per `RegisterHotKey` (Win32, kein Tastatur-Hook). `"tet"`-Tippfolge optional, Standard AUS, Ringpuffer (3 Zeichen) nur im RAM. |
| 2 | **Start**: Nur Launcher + Tray. Hauptfenster per Klick/Hotkey. Einstellung `hauptfenster_beim_start` = AUS. |
| 3 | **Quellen**: 5 Wikipedia-Artikel bleiben als Pipeline-Test. Danach nur freie Quellen (s. Quellenvorschlag unten). FÃ¼r groÃŸe Mengen: Wikimedia-Dumps statt Scraping. |
| 4 | **Kamera**: Privacy-by-Default. Nie automatisch, nur nach Klick "Kamera aktivieren". Indikator + Stopp sichtbar, Kamera aus beim Deck-SchlieÃŸen. |
| 5 | **Fremdmodell**: Nur Schnittstelle `ModelBackend` (AUS). Kein llama-cpp-python/ONNX jetzt. |

---

## Quellenvorschlag (max. 30 Seiten, zur BestÃ¤tigung)

Alle frei lizenziert (CC BY-SA oder gleichwertig):

| # | Quelle | Kategorie | Lizenz |
|---|--------|-----------|--------|
| 1â€“5 | *Bestehende 5 Wikipedia-Artikel* (KI, ML, NN, Python, Transformer) | ki / programmierung | CC BY-SA 4.0 |
| 6 | de.wikipedia.org/wiki/Deep_Learning | ki | CC BY-SA 4.0 |
| 7 | de.wikipedia.org/wiki/Reinforcement_Learning | ki | CC BY-SA 4.0 |
| 8 | de.wikipedia.org/wiki/Natural_Language_Processing | ki | CC BY-SA 4.0 |
| 9 | de.wikipedia.org/wiki/Convolutional_Neural_Network | ki | CC BY-SA 4.0 |
| 10 | de.wikipedia.org/wiki/Generative_Adversarial_Network | ki | CC BY-SA 4.0 |
| 11 | de.wikipedia.org/wiki/Computerlinguistik | ki | CC BY-SA 4.0 |
| 12 | de.wikipedia.org/wiki/Informatik | allgemein | CC BY-SA 4.0 |
| 13 | de.wikipedia.org/wiki/Betriebssystem | allgemein | CC BY-SA 4.0 |
| 14 | de.wikipedia.org/wiki/Algorithmus | allgemein | CC BY-SA 4.0 |
| 15 | de.wikipedia.org/wiki/Datenbank | allgemein | CC BY-SA 4.0 |
| 16 | de.wikipedia.org/wiki/Kryptographie | allgemein | CC BY-SA 4.0 |
| 17 | de.wikipedia.org/wiki/Internet | allgemein | CC BY-SA 4.0 |
| 18 | de.wikibooks.org/wiki/Python_unter_Linux:_EinfÃ¼hrung | programmierung | CC BY-SA 3.0 |
| 19 | de.wikibooks.org/wiki/Computergrafik | programmierung | CC BY-SA 3.0 |
| 20 | docs.python.org/3/tutorial/index.html | programmierung | PSF-Lizenz |
| 21 | docs.python.org/3/library/pathlib.html | programmierung | PSF-Lizenz |
| 22 | docs.python.org/3/library/json.html | programmierung | PSF-Lizenz |
| 23 | docs.python.org/3/library/unittest.html | programmierung | PSF-Lizenz |
| 24 | developer.mozilla.org/de/docs/Web/HTML | web | CC BY-SA 2.5 |
| 25 | developer.mozilla.org/de/docs/Web/CSS | web | CC BY-SA 2.5 |
| 26 | developer.mozilla.org/de/docs/Web/JavaScript/Guide | web | CC BY-SA 2.5 |
| 27 | de.wikipedia.org/wiki/Sonnensystem | naturwissenschaft | CC BY-SA 4.0 |
| 28 | de.wikipedia.org/wiki/DesoxyribonukleinsÃ¤ure | naturwissenschaft | CC BY-SA 4.0 |
| 29 | de.wikipedia.org/wiki/RelativitÃ¤tstheorie | naturwissenschaft | CC BY-SA 4.0 |
| 30 | de.wikipedia.org/wiki/Photosynthese | naturwissenschaft | CC BY-SA 4.0 |

---

## Meilensteine (neue Reihenfolge)

### M1 â€“ Kern âœ… (abgeschlossen, NachprÃ¼fung Punkt 2 offen)

`tet_core`, `TaskManager`, `SecurityManager`, `ThemeTokens`. Committed in `05be671`.

**NachprÃ¼fung (Punkt 2) â€“ Tasks:**

| # | Task | Status |
|---|------|--------|
| 2.1 | Test: `tet_core.handle_command("/pc lÃ¶schen datei.txt")` fragt bei `allow_all=True` trotzdem nach â€“ der echte Pfad Ã¼ber `pc_steuerung.py` wird durchlaufen. | offen |
| 2.2 | KlÃ¤rung des alten Tests `test_erlaubnis_einstellung_ueberspringt_bestaetigung_nicht_notaus`: Er testet `pc_steuerung._confirm_or_deny`, die bei `allow_all=True` **alle** Aktionen durchlÃ¤sst (auch destruktive). Das widerspricht der Sicherheitsregel. Der Test muss so angepasst werden, dass er das neue korrekte Verhalten prÃ¼ft: `allow_all=True` + destruktiv â†’ trotzdem BestÃ¤tigung nÃ¶tig. BegrÃ¼ndung: Die Projektregel sagt explizit "allow_all_pc_actions darf das nie umgehen" fÃ¼r LÃ¶schen, Verschieben, Beenden, Herunterfahren. | offen |
| 2.3 | `pc_steuerung._confirm_or_deny` anpassen: destruktive Aktionen brauchen auch bei `allow_all=True` BestÃ¤tigung. Dazu die destruktive Erkennung aus `core/security.py` wiederverwenden oder lokal prÃ¼fen. | offen |
| 2.4 | `pc_steuerung.py` soll `allow_all_pc_actions` kÃ¼nftig **nicht mehr selbst lesen**, sondern nur Ã¼ber `core/security`. (Teilschritt â€“ vollstÃ¤ndige Migration in M3 Einstellungen). | offen |
| 2.5 | Hotfix `oberflaeche.py`: `btn_open_image`-Zugriff absichern (nur `hasattr`-Guard, sonst nichts Ã¤ndern). | offen |
| 2.6 | Walkthrough M1 korrigieren: "Chat bleibt beim Training bedienbar" gilt fÃ¼r den Kern (TaskManager), nicht fÃ¼r die alte `oberflaeche.py`. | offen |

---

### M2 â€“ Sammler (in Arbeit)

| # | Task | Status |
|---|------|--------|
| 2a | **robots.txt selbst laden**: `urllib.request` mit TET-User-Agent und 10s Timeout, dann `rp.parse(zeilen)`. 404 = erlaubt, 401/403 = gesperrt, Netzwerkfehler = Quelle Ã¼berspringen (nicht dauerhaft cachen). Cache mit 24h Ablauf. Log-Meldungen zum tatsÃ¤chlichen Verhalten. | offen |
| 2b | **User-Agent im Wikimedia-Format**: `"TET/1.0 (KONTAKT) Python-urllib/3.13"`. KONTAKT aus `config/settings.json` Feld `sammler_kontakt`. Leer â†’ Sammler startet nicht, Fehlermeldung. | offen |
| 2c | **Redirects**: Nur innerhalb desselben Hosts. Hostwechsel â†’ Abbruch oder robots.txt + Rate-Limit neu prÃ¼fen. `is_url_allowed_by_whitelist` tatsÃ¤chlich verwenden. | offen |
| 2d | **Sprachfilter**: PrÃ¼fen, welche Werte `detect_language` liefert. `is_quality_content` anpassen. Test mit echten deutschen und englischen SÃ¤tzen. | offen |
| 2e | **Dedup-Hashes in finally speichern**. Pro Eintrag zusÃ¤tzlich `lizenz`-Feld (aus `sources.json`, z.B. `"CC BY-SA 4.0"`). | offen |
| 2f | **Indexer**: Gesammelte EintrÃ¤ge ins Vektor-GedÃ¤chtnis Ã¼ber Ã¶ffentliche Methode statt `_datei_signatur`. Test: TET beantwortet Frage zu gesammeltem Absatz mit Quellenangabe. | offen |
| 2g | **`soup_training_corpus.txt` nicht mehr automatisch Ã¤ndern**. Schreibe `daten/gesammelt/korpus.txt`, Training-Option (Standard AUS). | offen |
| 2h | **`tests/test_sammler.py`**: Gemockte HTTP-Antworten â€“ robots verbietet, robots 403, Timeout, Rate-Limit (Fake-Uhr), Duplikate, QualitÃ¤tsfilter, Redirect Hostwechsel, Indexer-Integration. Kein echtes Netz. | offen |

---

### Eval v2 (vor M2-Abschluss, Punkt 3)

| # | Task | Status |
|---|------|--------|
| 3.1 | `eval/fragen_de_v2.json`: â‰¥150 FÃ¤lle in 6 Kategorien: Wissen wÃ¶rtlich, Wissen umformuliert, Wissen nur aus gesammelten Daten (zunÃ¤chst Test-Fixtures), Unbeantwortbar ("weiÃŸ ich nicht"), Smalltalk, Befehle. Pro Fall: erwartete StichwÃ¶rter + ob Quelle nÃ¶tig. | offen |
| 3.2 | `eval/run_eval.py` erweitern: Bericht pro Kategorie, getrennt nach Suche/Retrieval und Modellgenerierung. Perplexity auf Held-out-Text. | offen |
| 3.3 | `eval/baseline.json` unverÃ¤ndert lassen. Neue Baseline v2 messen und als `eval/baseline_v2.json` speichern. | offen |
| 3.4 | Erfolgskriterien als Fallzahlen pro Kategorie formulieren, nicht als Prozentpunkte auf 60 FÃ¤llen. | offen |

---

### M3 â€“ Neue OberflÃ¤che (PySide6)

| # | Task | Status |
|---|------|--------|
| 3.1 | Launcher + System-Tray (RegisterHotKey `Strg+Alt+T`) | offen |
| 3.2 | Hauptfenster: Chat mit Verlauf | offen |
| 3.3 | Denkschritte-Panel (thoughts aus CommandResult) | offen |
| 3.4 | Dashboard (TaskManager-Status, Sammler-Fortschritt) | offen |
| 3.5 | Einstellungen-Seite: Einzige Quelle `config/settings.json` (Migration von `einstellungen.json`) | offen |
| 3.6 | Angeschlossen an `tet_core.handle_command()` | offen |
| 3.7 | `"tet"`-Hotkey: Optional, Standard AUS, Ringpuffer im RAM | offen |
| 3.8 | Kamera-Deck: Privacy-by-Default, nur nach Klick, Indikator, Stopp sichtbar, aus beim SchlieÃŸen | offen |

> [!NOTE]
> `oberflaeche.py` (tkinter) bleibt als Fallback startbar.

---

### M4 â€“ KI-Verbesserungen

| # | Task | Status |
|---|------|--------|
| 4.1 | Eval v2 nutzen (Punkt 3 muss dafÃ¼r erledigt sein). | offen |
| 4.2 | Tokenizer-Abdeckung prÃ¼fen: BPE hat nur 647 Tokens. Bei wachsendem Korpus grÃ¶ÃŸeres Vokabular erwÃ¤gen, Vergleich per Eval. | offen |
| 4.3 | PrÃ¼fen, ob Val-Split beim Training wirklich ausgeschlossen war. | offen |
| 4.4 | PyTorch mit CUDA (Quadro T2000, 4 GB) als **Vorschlag** mit Vorher/Nachher-Messung. Installation erst nach TET-Benutzers OK. | offen |
| 4.5 | `ModelBackend`-Schnittstelle (AUS, nur Stub). | offen |

---

### M5 â€“ Gesten

| # | Task | Status |
|---|------|--------|
| 5.1 | MediaPipe-Handtracking, portiert von holo-gestures (MIT, Lizenzhinweis + Quelle). | offen |
| 5.2 | Kamera Privacy-by-Default (aus M3). | offen |
| 5.3 | Gesten dÃ¼rfen riskante PC-Aktionen nie direkt ausfÃ¼hren (Sicherheitsregel). | offen |
| 5.4 | FPS-Messung im Gesten-Meilenstein. "60 FPS" ist ein **Ziel**, kein Ergebnis â€“ wird hier gemessen und belegt. | offen |

---

### M6 â€“ Brahma-Funktionen

| # | Task | Status |
|---|------|--------|
| 6.1 | **Plugin-System mit Hooks**: Registrierung, Lifecycle, Sandbox. Plugins dÃ¼rfen riskante Aktionen nicht direkt ausfÃ¼hren. | offen |
| 6.2 | **Boot-Sentry**: System-Health-Check beim Start, Warnung bei Problemen. | offen |
| 6.3 | **Sprachsteuerung**: Wake-Word "TET", lokale Spracherkennung (Vosk o.Ã¤., keine Cloud). Sprachbefehle dÃ¼rfen riskante Aktionen nicht direkt ausfÃ¼hren. | offen |
| 6.4 | **Desktop-Organizer**: Dateien auf dem Desktop sortieren/aufrÃ¤umen nach Regeln. Nur nach BestÃ¤tigung auf freigegebene Ordner wirken. | offen |
| 6.5 | **Window Context**: Aktives Fenster erkennen und Kontext fÃ¼r TET-Antworten liefern. | offen |

> [!IMPORTANT]
> Ideen aus Brahma Echo: Nur Konzepte Ã¼bernehmen, Code selbst schreiben (source-available Lizenz). Beide Quellen in README nennen.

---

### M7 â€“ Paketierung

| # | Task | Status |
|---|------|--------|
| 7.1 | PyInstaller / cx_Freeze Build | offen |
| 7.2 | Installer (NSIS oder MSIX) | offen |
| 7.3 | Auto-Update-Mechanismus | offen |

---

## Einstellungen-Migration

- **Einzige Quelle**: `config/settings.json` (neu)
- **Migration**: `einstellungen.json` wird beim ersten Start gelesen und nach `config/settings.json` Ã¼berfÃ¼hrt
- **`pc_steuerung.py`** liest `allow_all_pc_actions` nicht mehr selbst, sondern nur Ã¼ber `core/security`
- Beginn in M1-NachprÃ¼fung (Punkt 2.4), vollstÃ¤ndig in M3

## Behauptungen belegen

- "60 FPS": Ziel â†’ gemessen in M5
- "Behoben" oder "besser": Nur mit Test oder Messwert, sonst "ungeprÃ¼ft"
- Eval-Verbesserungen als Fallzahlen, nicht als Â±% auf kleiner Stichprobe
