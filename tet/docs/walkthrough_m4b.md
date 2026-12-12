# Walkthrough M4b – Daten-Engine (Massenstatistik, Komprimierung, Cache)

Datum: 2026-10-21
Meilenstein: M4b laut `docs/tasks.md`. Nichts wurde gelöscht oder ersetzt.
Alle Angaben unten sind durch ausgeführte Tests bzw. Messungen belegt.

## 1. Neue Module

- `core/daten_engine.py`: Massenstatistik (streaming, 1 MiB Blöcke, parallel bis 8 Worker), gzip-Komprimierung/-Entpacken, tar.gz-Ordnerarchiv mit Pfadausbruch-Prüfung, JSON-Cache mit atomarem Schreiben (`os.replace`), Quell-Signaturen, SHA-256-Fingerabdrücke, flaches Ordnerkopieren.
- `core/daten_befehle.py`: Routinen für `/daten status|statistik|komprimieren|entpacken|cache`. `zielpfad()` lehnt absolute Pfade, Laufwerksbuchstaben und `..`-Sprünge außerhalb des Projektordners ab.
- `tools/benchmark_daten_engine.py`: Durchsatz-, Speicher- und Komprimierungsmessung.
- `tools/make_screenshots.py`: Screenshots der Oberfläche (Hauptfenster, Daten-Menü).

## 2. Integration

- `core/tet_core.py`: `/daten` (und `/daten ...`) werden an `daten_befehle.ausfuehren()` delegiert; die Oberfläche ruft weiterhin nur `tet_core.handle_command()`.
- `ui/main_window.py`: neue Schnellbefehl-Gruppe „Daten“ (Datenstatus, Statistik, Komprimieren, Entpacken, Cache leeren). Der Zugriff auf das Bilder-Menü erfolgt jetzt über den Namen statt über einen festen Index – die neue Gruppe hätte den Index sonst verschoben.
- `vektor_gedaechtnis.py`: liest `wissen.txt`/`gelernt.txt` gzip-fähig und nutzt den lokalen Cache (Schlüssel aus den Signaturen aller Quellen).

## 3. Fehlerbehebungen

- `core/daten_engine.py`: `sammle_dateien()` lieferte `None` statt der Trefferliste (fehlendes `return`). gefunden und behoben; Test `test_sammle_dateien_ignoriert_gesperrte_typen`.
- `core/daten_engine.py`: `tar.extractall()` ohne Filter erzeugt ab Python 3.14 eine Deprecation-Warnung; jetzt wird `filter="data"` genutzt (Fallback für ältere Python-Versionen).
- `core/security.py` + `pc_steuerung.py`: ein Workflow bündelte mehrere Aktionen und lief bei `allow_all_pc_actions=true` **ohne** Bestätigung durch. `confirm_action()` kennt jetzt `force=True`; der Workflow-Zweig benutzt es, sodass ein Workflow immer bestätigt werden muss. Der bestehende Test `test_workflow_ohne_bestaetigung_wird_abgelehnt` war dadurch rot.

## 4. Tests (alle grün)

```
python -m pytest -q
196 passed, 7 skipped, 6 subtests passed in 16.99s
```

Neue Testdateien:

- `tests/test_daten_engine.py` (12 Tests): Statistik (mit/ohne abschließenden Umbruch, leere Datei, Abgleich mit klassischer Zeilenzählung), Aggregation, gesperrte Dateitypen, gzip-Rundlauf, kein Überschreiben, gzip-kapselndes Lesen, defektes gzip, Standardbibliothek-Kompatibilität.
- `tests/test_daten_befehle.py` (13 Tests): tar.gz-Rundlauf, abgelehnter Pfadausbruch, defektes Archiv, leerer Ordner, Cache-Rundtrip, Cache-Invalidierung, Cache über Neustart, kaputte Cache-Datei, Fingerabdruck, Kopieren mit/ohne Überschreiben, Pfadablehnung (absolut, `..`), unbekannter Befehl, Statusausgabe.
- `tests/test_daten_routing.py` (6 Tests): Routing über `handle_command`, unbekannter Befehl, abgelehnter Fremdpfad, Statistik über `handle_command`, Vektor-Korpus mit Cache-Nutzung und -Invalidierung, Vektor-Korpus aus gzip-Datei.

Zusätzlich geprüft: `python -m py_compile` über alle geänderten Module, Start der PySide6-Oberfläche (Fenster wird aufgebaut), Import von `core.daten_engine`, `core.tet_core`, `core.daten_befehle`.

## 5. Messwerte (Benchmark, 200 Dateien, 6,2 MiB Text)

| Kennzahl | Wert |
|---|---|
| Statistik (parallel) | 0,67 s ≈ 9,2 MiB/s |
| Spitzen-Speicher (20 Dateien) | 6,2 MiB |
| gzip Einzeldatei | 31,1 KiB → 4,0 KiB (87,0 % Ersparnis) |
| tar.gz Ordner | 200 Dateien → 776,7 KiB in 1,14 s |
| Entpacken | 1,17 s |
| Cache-Signatur | ≈ 100 µs pro Aufruf |
| Einzelstatistik | 3,4 ms (klassische Zählung 0,7 ms) |

Hinweis: Die Engine zählt Wörter in einem Durchgang und ist damit **langsamer** als eine reine Zeilenzählung, liefert aber zusätzlich Wörter- und Zeichenzahlen. Ein zählender Regex-Ansatz wurde getestet, war langsamer (5,1 ms statt 3,4 ms) und brachte keinen messbaren Speichergewinn – daher verworfen.

## 6. Screenshots

- `docs/screenshots/hauptfenster.png` – Hauptfenster der neuen Oberfläche.
- `docs/screenshots/menue_daten.png` – neue Schnellbefehl-Gruppe „Daten“.

## 7. Offen / nächste Schritte

- Die Engine-Funktionen auf unterster Ebene (`stat_einer_datei`, `komprimiere_quelle` …) nehmen weiterhin beliebige Pfade entgegen. Die Beschränkung auf den Projektordner liegt in der Befehlsschicht (`daten_befehle.zielpfad`). Ein Sicherheitsnetz auf Engine-Ebene ist noch offen.
- `docs/plan.md` und `docs/tasks.md` wurden um M5 ergänzt.
