# TET – lokaler KI-Arbeitsraum

TET ist ein lokaler Desktop- und Web-Arbeitsraum für Chat, Wissen, Textanalyse,
Modelle und kontrollierte PC-Aktionen. Daten und Modelle bleiben grundsätzlich
auf dem eigenen Rechner. TET verwendet standardmäßig keine Cloud-KI. Optionale
Online-Funktionen wie Websuche, Quellenabgleich und Update-Prüfung benötigen
eine Internetverbindung.

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Windows](https://img.shields.io/badge/Platform-Windows-0078D6?logo=microsoft&logoColor=white)
![Offline](https://img.shields.io/badge/Mode-Offline%20First-0F766E)

## Schnellstart

Voraussetzung: Python 3.10 oder neuer. Unter Windows im Projektordner:

```powershell
cd tet
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python start_tet.py
```

Alternativ startest du direkt die Desktop-Oberfläche:

```powershell
cd tet
python -m ui
```

Der Browser-Client kann lokal gestartet werden:

```powershell
cd tet
python -m pip install Flask Flask-Cors numpy
python web/run_web.py
```

Anschließend öffnest du `http://localhost:5000` im Browser. Der Webserver
lauscht standardmäßig nur auf dem lokalen Rechner. Die zusätzlichen Pakete
werden von der Web-API benötigt und sind nicht Teil der minimalen
Desktop-Abhängigkeiten.

## Funktionen

### Chat und Unterhaltungen

- Lokaler Chat mit Gesprächskontext, Erkennung einfacher Begrüßungen,
  Anschlussfragen und typischer Eingabearten.
- Chats werden lokal gespeichert. Gespeicherte Unterhaltungen lassen sich
  suchen, öffnen, umbenennen, anheften, Projekten oder Ordnern zuordnen,
  exportieren, importieren und löschen.
- Die letzte Chat-Änderung kann rückgängig gemacht werden.
- Eingaben lassen sich per Schnellbefehlsmenü vorbereiten. `Enter` sendet,
  `Shift+Enter` fügt eine neue Zeile ein.
- Antworten können auf unterstützten Systemen lokal vorgelesen werden.
  Windows-SAPI-Stimme, Sprechtempo und automatisches Vorlesen sind einstellbar.

### Text, Wissen und Gedächtnis

- **Textanalyse:** Sprache, Wörter, Sätze und geschätzte Lesezeit auswerten.
- **Zusammenfassung:** zentrale Sätze eines Textes herausstellen.
- **Sprache erkennen:** unter anderem Deutsch, Englisch und Französisch
  unterscheiden.
- **Zusammenhänge finden:** gemeinsame Schlüsselwörter zwischen Sätzen
  anzeigen.
- **Lokales Wissen:** bestätigte Lerninhalte anzeigen, korrigieren oder löschen.
- **Profil und Gedächtnis:** Profilangaben, Interessen, Fakten und Notizen
  lokal verwalten, bearbeiten, löschen und zurücksetzen; Änderungen können
  teilweise rückgängig gemacht werden.
- **Kontrollierter Lernzyklus:** Fehler und Korrekturen als Vorschläge erfassen,
  prüfen, freigeben oder ablehnen.
- **Lernregeln und Feedback:** lokale Regeln verwalten und Bewertungen zur
  Fehleranalyse hinterlegen.
- **Lokale Dateiansicht:** freigegebene Dateien auflisten und Inhalte
  abschnittsweise anzeigen. Die Weboberfläche bietet für unterstützte Dateien
  zusätzlich Bearbeitung und Speichern.

TETs eingebaute Textanalyse und das kleine RNN sind keine vollwertigen
Großsprachmodelle. Ergebnisse aus lokalen Mustern können unvollständig oder
fehlerhaft sein.

### Modelle und Training

- Lokale Modell-Auswahl und Statusanzeige; Aufgaben können je nach Installation
  dem passenden Modell zugeordnet werden.
- Zeichenbasiertes RNN und lokaler Sprachtransformer für Textfortsetzung.
- Optionales Training mit lokalen Daten. Die Desktop-Oberfläche zeigt laufende
  Jobs, Fortschritt, Kennzahlen und Protokoll; Trainingsjobs können gestoppt
  werden.
- Torch-Kandidatentraining in mehreren Größen. Kandidaten werden separat unter
  `engine_modelle/candidates` gespeichert und überschreiben keine aktivierten
  Originalgewichte.
- Zusätzliche Engine-Funktionen für synthetische Daten, einfache
  Reinforcement-Learning-Beispiele und Trainingspipelines.
- **Optionales Qwen2.5-0.5B-Instruct:** kann ausdrücklich heruntergeladen und
  lokal verwendet werden. TET lädt es aus dem lokalen Modellordner und führt
  beim Start keinen automatischen Cloud-Fallback aus.

Die verfügbaren Modelle und Trainingsmöglichkeiten hängen von installierten
Zusatzpaketen, vorhandenen Gewichten und der Hardware ab.

### Bilder, Code und Daten

- Beschreibungen erzeugen lokale, thematische SVG-Vektorgrafiken. Bilder lassen
  sich in der Galerie ansehen, herunterladen oder – auf unterstützten Systemen –
  extern öffnen. Dies ist kein fotorealistisches Bildmodell.
- Optionales, separat gestartetes GAN-Training verwendet Bilder aus einem
  lokalen Ordner.
- **Code lokal suchen:** durchsucht den eigenen Code-Datenbestand nach Begriffen
  und zeigt passende lokale Ausschnitte.
- **Datenwerkzeuge:** Status und Statistiken anzeigen, unterstützte Archive
  komprimieren oder entpacken und den Daten-Cache leeren.
- **Whitelist-Datensammler:** freigegebene Quellen können nach Prüfung der
  Robots-Regeln, mit begrenzter Abrufzahl, Timeout und Host-Rate-Limit gesammelt
  werden. Ein Kontakt im User-Agent ist erforderlich. Status und Abbruch laufen
  über Chat-Befehle; gesammelte Daten bleiben lokal.
- **Offenbarung / Datenbestand:** freigegebene lokale Dateien und Datenquellen
  in einer übersichtlichen Ansicht durchsuchen.

### Wissensgraph und Deck

- Der **Wissensgraph** organisiert Notizen in Clustern und verbindet sie mit
  beschrifteten Beziehungen. Notizen können Tags und Favoriten erhalten,
  bearbeitet, dupliziert oder gelöscht werden.
- Suche, Filter, automatische Anordnung, Zoom, Statistiken,
  Verwaisten-Ansicht und Sicherungen helfen bei der Pflege des Graphen.
- Das **Deck** bietet eine frei bewegliche Kartenfläche mit Inline-Editor,
  Aufräumen und Szenensteuerung.
- Eine Kamera für Handgesten ist standardmäßig ausgeschaltet und wird nur
  nach bewusster Aktivierung verwendet. Der Maus-Fallback bleibt verfügbar.
  Gesten steuern nur die Deck-Ansicht, keine PC-Aktionen.

### Kontrollierte PC-Steuerung

TET bietet feste, eingeschränkte Aktionen wie Systeminformationen anzeigen,
freigegebene Programme oder Webseiten öffnen und lokale Dateien im erlaubten
Bereich anzeigen. Weitere bestätigungspflichtige Funktionen können – abhängig
von Plattform und optionalen Paketen – Bildschirmaktionen unterstützen.

- Beliebige Shell-Befehle werden nicht ausgeführt.
- Pfade und Programme sind durch Freigaben begrenzt.
- Riskante Aktionen benötigen eine ausdrückliche Bestätigung.
- Ein Not-Aus kann PC-Aktionen blockieren; das Aufheben erfordert eine
  Bestätigung.
- PC-Aktionen werden lokal protokolliert.

### Übersicht, Einstellungen und Weboberfläche

Desktop und Browseroberfläche bieten Chat, Übersicht/Dashboard,
Modelltraining, Profil und Gedächtnis, lokalen Datenbestand, Bilder,
Wissensgraph, Deck und Einstellungen. Das Dashboard zeigt – soweit verfügbar –
Modell- und Aufgabenstatus sowie Systemressourcen.

Einstellungen umfassen automatische Textauswertung, automatisches Vorlesen,
Stimme und Sprechtempo, PC-Sicherheitsoptionen, dunkles oder helles Farbschema,
Schriftgröße sowie Hintergrund- und Akzentfarbe. Offline-Spracherkennung ist
derzeit nicht verfügbar.

## Befehle

Gib `/hilfe` im Chat ein, um eine Übersicht zentraler Befehle anzuzeigen.
Häufig verwendete Beispiele:

```text
/status
/analyse <text>
/zusammenfassung <text>
/sprache <text>
/zusammenhang <text>
/generiere <text>
/transformer <text>
/bild <beschreibung>
/modell status
/gedaechtnis liste
/dateien liste
/daten status
/code suche <begriff>
/sammler starten
/sammler status
/sammler stoppen <task-id>
/pc hilfe
/speichern <name>
/gespeichert
/laden <name>
suche <begriff>
```

Die genaue Befehlsauswahl hängt von der installierten Version und den
verfügbaren Komponenten ab. Schnellaktionen sind auch über das `+`-Menü im
Chat erreichbar.

## Speicherung und Datenschutz

- Im Quellcodebetrieb liegen Daten im Projekt-Arbeitsverzeichnis.
- Im installierten Windows-Build verwendet TET standardmäßig
  `%LOCALAPPDATA%\TET`. Der Speicherort kann über `--data-dir` oder
  `TET_DATA_DIR` überschrieben werden; `--portable` aktiviert den portablen
  Speicher neben der Anwendung.
- Vorhandene lokale Daten werden bei Bedarf migriert. Bereits vorhandene
  Dateien am Ziel werden nicht überschrieben.
- Persönliche Daten und Modellgewichte werden nicht in den Windows-Build
  eingebettet. Die Deinstallation löscht den Benutzerdatenordner nicht
  automatisch.
- Websuche, Quellenabgleich und Update-Prüfung benötigen Internetzugang.
  Optionale externe Quellen werden nur für die entsprechende Funktion
  angesprochen.

Im Menü **Datei → Datenordner öffnen** lässt sich der aktive Datenordner
anzeigen. Unter **Hilfe → Über TET** findest du Versions- und Speicherhinweise.

## Optionale Komponenten

### Qwen lokal verwenden

Qwen ist ein zusätzliches Modell und wird nicht automatisch installiert.
Ausführliche Installations- und Auswahlschritte stehen in der
[Projektanleitung](tet/README.md#optional-qwen25-05b-instruct). Die Gewichte
werden separat lokal gespeichert und nicht in die Anwendung eingebaut.

### Windows-Build

Für einen portablen Build installierst du im Ordner `tet` die Build-Abhängigkeiten
und startest PyInstaller:

```powershell
python -m pip install -r requirements-build.txt
python -m PyInstaller --clean --noconfirm tet_gui.spec
```

Das Release-Skript und die Schritte für Installer und signierte Releases sind in
der [Projektanleitung](tet/README.md#windows-release) dokumentiert.

## Entwicklung und Tests

Aus dem Ordner `tet`:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest tests/ -q
```

Weitere Prüfläufe und technische Details stehen unter [`tet/docs/`](tet/docs/).

## Projektübersicht

```text
.
├── README.md
├── tet/
│   ├── start_tet.py       # Startoptionen und Desktop-Einstieg
│   ├── ui/                # PySide6-Desktopoberfläche
│   ├── web/               # Flask-API und Browseroberfläche
│   ├── core/              # Chat, Modelle, Gedächtnis, Sicherheit und Daten
│   ├── tools/             # lokale Hilfswerkzeuge
│   ├── gesten/            # Gesten-Engine und Deck
│   ├── tests/             # automatisierte Tests
│   └── docs/              # Produkt- und Entwicklerdokumentation
└── pyproject.toml
```
