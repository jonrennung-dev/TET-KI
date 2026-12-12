# Trainingsdaten – Sprachübersicht

Dieses Dokument gibt einen Überblick über die Sprachen der im Projekt ``TET`` verwendeten Trainingsdaten.

## Verzeichnis ``daten/gesammelt/``

| Datei | Größe | Sprache | Bemerkungen |
|---|---|---|---|
| ``wissen_gesammelt.jsonl`` | ca. 172 Zeilen | **Deutsch** | Enthält Wikipedia‑Extraktionen zum Thema Künstliche Intelligenz. Bereits in deutscher Sprache vorhanden. |
| ``mein_allrounder_mix.jsonl`` | ca. 300 MB | **Englisch** | Prompts und Completions zu ML‑Themen (SVM, Neuronalen Netzen, Feature‑Importance etc.). Keine Übersetzung vorgesehen. |
| ``mein_allrounder_mix_corpus.txt`` | ca. 300 MB | **Englisch** | Allgemeiner englischer Text‑Corpus. Keine Übersetzung vorgesehen. |

## Sprachkennzeichnung in der Code‑Logik

Die Lade‑Module in ``tools/korpus_laden.py`` und ``tools/korpus_bereinigen.py`` arbeiten derzeit primär mit deutschen Datensätzen (z. B. Wikipedia‑Artikel). Für die englischen Dateien ``mein_allrounder_mix*.jsonl`` und ``mein_allrounder_mix_corpus.txt`` gibt es keine automatische Spracherkennung oder Übersetzung – die Dateien werden als binäre Rohdaten geladen bzw. bei der Bereinigung nicht verarbeitet.

Falls in Zukunft eine Sprachtrennung notwendig wird, kann dies durch Ergänzung der Metadaten oder durch Anpassung der Lade‑Funktionen erfolgen – jedoch ohne Einsatz externer KI‑Dienste (siehe ``AGENTS.md``).

## Regeln (AGENTS.md)

- **Keine externen KIs** (Cloud oder lokal) für Übersetzung einsetzen.
- **Keine API‑Keys** oder Konten nach außen.
- Neue Abhängigkeiten nur mit Begründung in ``requirements.txt`` und nach Prüfung.

## Vorgehensweise bei Änderungen

1. **Dateien beibehalten** – Die englischen Corpus‑Dateien bleiben unverändert erhalten.
2. **Dokumentation aktualisieren** – Bei Änderungen an der Sprachlogik wird diese Datei (`docs/daten_sprachen.md`) entsprechend angepasst.
3. **Keine automatische Übersetzung** – Eine nachträgliche maschinelle Übersetzung ist aus regulatorischen Gründen ausgeschlossen.

*Stand: 31.10.2026*