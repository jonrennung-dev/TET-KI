# TET

TET ist ein lokaler Desktop-Assistent mit transparenten Text- und JSON-Daten. Er verwendet **keine Cloud-KI**; optional kann Qwen2.5-0.5B-Instruct ausdrücklich als lokales Textgenerierungsmodell ausgewählt werden. Wissen, Chats und Einstellungen bleiben auf dem eigenen Gerät.

## Schnellstart

Voraussetzung ist Python 3.10 oder neuer. Unter Windows:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python start_tet.py
```

Der leere Chat bietet direkte Startaktionen für Hilfe, Textanalyse und
Zusammenfassung. Unter **Hilfe → Über TET** findest du die Produktversion sowie
Hinweise zu lokal gespeicherten Gesprächen und benötigter Internetverbindung.

## Start

Im aktivierten virtuellen Environment:

```powershell
python ki.py train
python ki.py chat
```

## Tests

Entwicklungs- und Laufzeitabhängigkeiten installierst du im Projektverzeichnis mit:

```powershell
python -m pip install -r requirements-dev.txt
```

Die Tests startest du ebenfalls aus dem Projektverzeichnis:

```powershell
python -m pytest tests/ -q
```

## Windows-Release

Erstelle den portablen Desktop-Build auf Windows im Projektverzeichnis:

```powershell
python -m pip install -r requirements-build.txt
python -m PyInstaller --clean --noconfirm tet_gui.spec
```

Oder mit dem automatisierten Release-Skript:

```powershell
build_windows_release.bat
```

Die App liegt danach unter `dist/TET/TET.exe`. Der Build enthält nur die
Tokenizer- und Sprachtransformer-Ressourcen. Persönliches Wissen, Einstellungen,
Chatverläufe und trainierte Checkpoints werden nicht mit ausgeliefert. Im
installierten Build liegen sie unter `%LOCALAPPDATA%\TET`; vorhandene lokale
Nutzerdaten werden beim ersten Start kopiert, vorhandene Zieldateien bleiben
unangetastet. Im Quellcodebetrieb bleiben die bisherigen Projektpfade erhalten.
Der Ordner lässt sich über **Datei → Datenordner öffnen** erreichen und wird bei
der Deinstallation nicht automatisch gelöscht.

Für die Produkt-Release-Automation im Projekt ist zusätzlich das Python-Skript
`build_windows_release.py` vorhanden. Es richtet eine Release-Umgebung ein,
installiert die nötigen Pakete und startet den PyInstaller-Workflow reproduzierbar.

Der Windows-Release-Builder erstellt zusätzlich mit **Inno Setup 6** den
installierbaren `TET-Setup-<Version>.exe` unter `dist/windows_release/`.
Inno Setup muss lokal installiert sein. Offizielle, signierte Releases werden
bei einem Push eines passenden `vX.Y.Z`-Tags durch
`.github/workflows/windows-release.yml` gebaut und auf GitHub veröffentlicht.
Die Projektversion in `pyproject.toml` muss dem Tag entsprechen.

Für die Veröffentlichung müssen im GitHub-Repository die Secrets
`WINDOWS_CERTIFICATE_PFX` (Base64-kodiertes PFX) und
`WINDOWS_CERTIFICATE_PASSWORD` sowie die Repository-Variable
`WINDOWS_PUBLISHER` (exakter Subject der Signatur, etwa `CN=...`) hinterlegt
sein. Ohne diese Angaben wird kein offizielles Release erstellt. Die
Updater-Prüfung läuft beim Programmstart und danach täglich; Installation und
Start des signaturgeprüften Installers erfordern eine Bestätigung.
Der Workflow veröffentlicht auf GitHub Releases. Eine Microsoft-Store-Einreichung
ist nicht Teil davon und benötigt zusätzlich eine Partner-Center-Publisher-ID
und Store-Zugangsdaten.

## Evaluation

Die lokale Evaluation v2 startest du im Projektverzeichnis mit:

```powershell
python eval/run_eval.py --v2
```

Jeder Lauf wird als neue Datei unter `eval/laeufe/` gespeichert; vorhandene Baselines bleiben unverändert. Eine neue Baseline wird nur mit `--als-baseline` angelegt und niemals überschrieben. Für den Validierungsverlust benötigt die Auswertung zusätzlich PyTorch und ein lokales Modell unter `engine_modelle/`.

Während der Chat läuft, erkennt die globale Tastaturüberwachung die Folge `tet` auch in anderen Fenstern, zum Beispiel in einer YouTube-Suche, und startet dann die Desktop-Oberfläche.

Die Überwachung funktioniert auch ohne laufenden Chat. Starte dafür `tet_watcher.bat` per Doppelklick und lasse das Fenster geöffnet. Mit `Strg+C` oder dem Schließen des Fensters wird die Überwachung beendet.

Für dauerhaftes lokales Training mit dem erweiterten Korpus:

```powershell
.venv\Scripts\python.exe ki.py train-dauerhaft code_daten 1 0 5
```

Die KI trainiert dabei fortlaufend in Durchläufen, speichert nach jedem Durchlauf `modell.json` und liest neue Inhalte beim nächsten Durchlauf ein. `Strg+C` beendet das Dauertraining sauber. Die letzten drei Werte sind Epochen pro Durchlauf, erlaubte Fehler und Pause in Sekunden.

Text direkt mit dem trainierten neuronalen RNN fortsetzen:

```powershell
python ki.py generate "Die KI" 120 0.7
```

Die Desktop-Oberfläche startest du so:

```powershell
python -m ui
```

Das Modelltraining startet nur nach ausdrücklicher Auswahl über **Modelltraining**. Es schreibt einen neuen Kandidaten nach `engine_modelle/candidates/`; vorhandene Modellgewichte werden nicht überschrieben.

Die Oberfläche bietet:
- **`+` Schnellbefehl-Button**: Direkt neben dem Eingabefeld öffnet der `+`-Knopf ein übersichtliches Menü mit allen verfügbaren Befehlen (Textanalyse, neuronale Netze, Bilder, PC & Suche). Ein Klick setzt den Startbefehl direkt in das Textfeld ein.
- **Automatisches Speichern**: Jeder Chat wird fortlaufend mit passendem Thema in `unterhaltungen/` gespeichert – kein manuelles `/speichern` mehr nötig.
- **Chat-Dashboard (Sidebar)**: Alle gespeicherten Chats werden links mit Titel und Datum angezeigt. Klickst du auf einen früheren Chat, wird der komplette Verlauf geladen und du schreibst nahtlos genau da weiter, wo du aufgehört hast.
- **`+ Neuer Chat`**: Startet jederzeit per Klick eine frische Konversation.
- **Echten Chat-Verlauf**: Übersichtliche Rollenfarben (Du, KI, PC, System), automatisches Mitscrollen und Tastaturbedienung (`Enter` zum Absenden, `Shift+Enter` für neue Zeile).
- **Flüssiges Arbeiten**: Alle Befehle, Bildgenerierungen und Websuchen laufen im Hintergrund ohne Einfrieren des Fensters.
- **Automatische Textauswertung**: Beim Absenden einer normalen Nachricht laufen Analyse, Zusammenfassung, Spracherkennung, Zusammenhangssuche, Frageprüfung und RNN-Fortsetzung unsichtbar im Hintergrund. Der Modus kann per Kontrollkästchen ausgeschaltet werden.
- **Bilder direkt anzeigen**: Erstellte thematische Vektorgrafiken können direkt per Knopfdruck geöffnet werden.
- **Modell trainieren**: Das Basismodell und der Sprachtransformer können direkt per Klick in der GUI trainiert werden.

In den Einstellungen können Dialogtraining und das automatische Erlauben kontrollierter PC-Aktionen aktiviert werden. Auch bei aktivierter Erlaubnis bleiben Not-Aus, Pfad-Allowlist, erlaubte Programme und der Geheimnisfilter wirksam; beliebige Shell-Befehle werden weiterhin nicht ausgeführt.

TET erkennt lokale Eingaben automatisch als **Befehl**, **Frage**, **Smalltalk** oder **Aussage**. Befehle werden zuerst an die kontrollierte PC-Steuerung gegeben, Smalltalk wie „Hallo“ oder „Danke“ direkt beantwortet, und Fragen laufen über das lokale Wissen beziehungsweise die bestätigte Lernfunktion.

Im Chat und der GUI stehen lokale Text- und Modellbefehle zur Verfügung:

```text
/hilfe                               - Alle Befehle auflisten
/analyse Ein deutscher Beispieltext. - Analyse mit Zeichen, Wörtern, Sätzen & Lesezeit
/sprache This is an English sentence.
/zusammenfassung Der erste Satz erklärt das Thema. Der zweite Satz nennt ein Ergebnis.
/zusammenhang Die KI verarbeitet Text. Der Text wird danach zusammengefasst.
/generiere Die Zukunft der Technik  - Text mit dem neuronalen RNN fortsetzen
```

Das vorhandene neuronale RNN erzeugt gelernte Zeichenfolgen und beantwortet Fragen aus dem lokalen Wissen. Die zusätzlichen Textfunktionen arbeiten offline mit Wörtern und Sätzen; sie sind keine vollwertige Transformer-Sprach-KI.

### Optional: Qwen2.5-0.5B-Instruct

Qwen kann als lokales Textgenerierungsmodell neben den TET-Modellen verwendet werden. PyTorch muss passend zu CPU oder GPU installiert sein. Führe die folgenden Befehle im TET-Projektordner aus, in dem `runtime_paths.py` liegt. Installiere dort die optionalen Pakete und lade die Gewichte ausdrücklich in den lokalen Modellordner:

```powershell
Set-Location .\tet
python -m pip install -r requirements-qwen.txt
python -c "from huggingface_hub import snapshot_download; from runtime_paths import user_data_path; snapshot_download(repo_id='Qwen/Qwen2.5-0.5B-Instruct', local_dir=str(user_data_path('engine_modelle', 'Qwen2.5-0.5B-Instruct')))"
```

Starte TET anschließend neu und wähle **Qwen2.5-0.5B-Instruct** im Modellmenü oder mit `/modell setzen qwen2.5-0.5b-instruct`. TET lädt Qwen nur aus diesem lokalen Ordner (`local_files_only`); beim Start gibt es keinen Download und keinen Cloud-Fallback. Bei normalen Fragen nutzt TET zuerst passende lokale Wissensquellen und antwortet mit Qwen, wenn kein Treffer vorliegt. Für passende Aufgaben kann Qwen außerdem einen einzelnen TET-Befehl vorschlagen. TET prüft ihn und fragt vor der Ausführung nach; PC-Sicherheitsregeln bleiben aktiv. Qwen kann keine Shell-Befehle ausführen, Schutzfreigaben ändern oder PC-Workflows bündeln.

Für eine Qwen-fähige Windows-EXE müssen `requirements-qwen.txt` und `requirements-build.txt` in derselben Python-Umgebung installiert sein, bevor PyInstaller gestartet wird. Die Modellgewichte werden nicht in die EXE eingebettet; sie müssen im TET-Datenordner oder im benachbarten `engine_modelle`-Ordner liegen.

`train` liest `wissen.txt`, trainiert ein kleines Zeichen-fuer-Zeichen-RNN und speichert `modell.json`. `chat` startet danach den Offline-Chat im Terminal.

## Gesten und Deck

Die Gesten-Engine (`gesten/engine.py`) ist rein in Python geschrieben und
arbeitet auf 21 Landmarks pro Hand. Sie ist vom Fenster unabhängig und
dadurch ohne Kamera testbar.

Das **Deck** (`gesten/deck.py` + `ui/deck_window.py`) ist eine interaktive
Fläche mit Karten, Orbs, Shelf am unteren Rand, Lesemodus, Tintenspuren und
Partikeln. Es öffnet sich im Hauptfenster über **Ansicht → Deck öffnen**.

Bedienung ohne Kamera (Maus-Fallback, immer verfügbar):

| Eingabe | Wirkung |
| --- | --- |
| Ziehen | Karte greifen und bewegen |
| Doppelklick | Karte im Lesemodus öffnen |
| Mausrad | Lesemodus scrollen |
| `R` | Szene zurücksetzen (Kartenbestand bleibt) |
| `T` | Aufräumen |
| `S` | Karten zusammenziehen |
| `X` | Explosion |
| `Esc` | Lesemodus schließen |

Gesten: **peace** (Szene zurücksetzen), **ink** (Zeigefinger zeichnet),
**squeeze** (beide Hände zusammen), **explode** (beide Hände auseinander),
**tidy** (beide Handflächen nach unten wischen).

**Datenschutz:** Die Kamera ist standardmäßig **aus** und wird nur über den
sichtbaren Schalter „Kamera: an“ aktiviert. Einzelbilder werden weder
gespeichert noch gesendet. Ist MediaPipe nicht installiert, meldet das
Fenster das sichtbar und der Maus-Fallback bleibt voll funktionsfähig.
Gesten und Maus lösen ausschließlich Aktionen **innerhalb** des Decks aus –
niemals System- oder PC-Aktionen.

Details: `docs/walkthrough_m5.md`.

## Eigenes Wissen

Ersetze oder erweitere `wissen.txt` mit deinen eigenen Beispielen. Je abwechslungsreicher und groesser der Text ist, desto besser werden die Muster. Nach jeder Aenderung erneut trainieren.

Das Modell ist absichtlich klein und lehrreich. Es ist keine konkurrenzfaehige Grosssprach-KI, sondern ein vollstaendig lokales Grundmodell, dessen Lernen und Gewichte nachvollziehbar im Quelltext stehen.

## Mit Programmiercode trainieren

Du kannst einen Ordner mit lokalem Code einlesen:

```powershell
python ki.py train-code C:\Pfad\zu\deinem\projekt
python ki.py chat
```

Fuer einen grossen Korpus kannst du die Trainingsdauer selbst waehlen. Wenige Epochen sind zum Testen schneller:

```powershell
python ki.py train-code code_daten 3
```
Das Training stoppt automatisch, sobald höchstens 100 falsche Zeichen-Vorhersagen übrig sind, oder spätestens nach 50 Epochen. Beide Werte können angegeben werden:

```powershell
python ki.py train-code code_daten 50 100
```

Dialoge aus `gespraeche.txt` werden standardmäßig nicht als verlässliches Trainingswissen verwendet. Wenn du sie bewusst als Muster einbeziehen möchtest, hänge `--mit-dialogen` an den Trainingsbefehl an:

```powershell
python ki.py train-code code_daten 5 3000 --mit-dialogen
```

Die angezeigte Zahl `Fehler` zählt falsche Vorhersagen im Trainingskorpus. Sie ist nicht mit Compilerfehlern gleichzusetzen.

Ein weiterer Trainingslauf mit demselben Datensatz setzt `modell.json` fort. Die Fehlerzahl muss dabei nicht in jeder Epoche sinken; bei diesem kleinen Modell kann sie schwanken. Wenn sich das Vokabular ändert, beginnt automatisch ein neues Modell.

Unterstuetzt werden unter anderem Python, JavaScript, TypeScript, Java, C/C++, C#, Go, Rust, PHP, Ruby, Swift, Kotlin, SQL, HTML, CSS, JSON und PowerShell. Die Dateien werden nur lokal gelesen. Das Modell lernt dabei vor allem Zeichen- und Syntaxmuster; es ersetzt kein grosses Fachmodell und garantiert keine korrekten Programme.

Ein eigener Start-Datensatz mit einfachen und fortgeschrittenen Beispielen liegt bereits in `code_daten`. Trainiere ihn so:

```powershell
python ki.py train-code code_daten
```

## PC-Steuerung

Im Chat gibt es sichere feste PC-Befehle. Beliebige Shell-Befehle werden nicht ausgeführt. Datei- und Ordnerbefehle funktionieren nur innerhalb des Workspace:

```text
/pc hilfe
/pc apps
/pc starte notepad
/pc starte rechner
/pc starte paint
/pc starte cmd
/pc starte taskmgr
/pc starte operagx
/pc web https://www.python.org
/pc neuer-tab https://github.com
/pc explorer
/pc systeminfo
/pc zeige wissen.txt
/pc oeffne code_daten
/pc bild ein_wald.svg
/pc suche flugzeug
/pc sicherheit status
/pc sicherheit widerrufen
/pc sicherheit freigeben
/pc ui status
/pc ui screenshot bildschirm.png
/pc ui klick 500 300
/pc ui schreibe Hallo
/pc plan Öffne GitHub
/pc trockenlauf Starte Rechner
/pc workflow /pc starte rechner; /pc ui status
/pc fenster Rechner fokussiere
/pc protokoll
```

Riskante PC-Aktionen benötigen immer eine ausdrückliche Bestätigung. Ohne Bestätigungsdialog werden sie abgelehnt. Alle `/pc`-Aufrufe werden als JSON-Zeilen in `pc_aktionen.log` protokolliert. `sicherheit widerrufen` aktiviert den Not-Aus und blockiert riskante Aktionen sofort; `sicherheit freigeben` hebt den Block wieder auf, lässt die Bestätigungspflicht aber aktiv.

Zusätzliche Ordner und Programme müssen ausdrücklich in `einstellungen.json` freigegeben werden. Beispiel:

```json
"pc_allowed_paths": ["<Lokaler TET-Datenordner>"],
"pc_allowed_apps": {"vscode": "<Lokaler Pfad zu Code.exe>"}
```

Diese Freigaben erweitern nur die Allowlist. Sie aktivieren keinen beliebigen Shell-Zugriff und lesen keine Passwörter oder anderen Geheimnisse aus.

`/pc apps` listet die Programme aus den Windows-Startmenüs sowie die fest konfigurierten Apps auf. Mit `/pc starte <name>` kann eine gefundene App nach Bestätigung gestartet werden. TET führt dabei keine frei eingegebenen Befehlszeilen aus und steuert keine App-Inhalte automatisch.

Mit `/pc ui` kann TET nach Bestätigung die Mausposition und Bildschirmgröße anzeigen, einen Screenshot in einem freigegebenen Ordner speichern, an Bildschirmkoordinaten klicken oder unkritischen Text eingeben. Passwort-, Token- und andere erkennbare Geheimnis-Eingaben werden blockiert. Für diese Funktionen wird `pyautogui` benötigt.

Natürliche Anweisungen wie `Öffne GitHub`, `Starte Rechner`, `Klicke 500 300` oder `Schreibe Hallo` werden in erlaubte `/pc`-Aktionen übersetzt. `/pc plan` zeigt die geplanten Schritte, `/pc trockenlauf` führt sie nicht aus, und `/pc workflow` führt eine bestätigte Schrittfolge aus. Fenster können über einen Titel fokussiert, minimiert oder geschlossen werden; dafür wird `pygetwindow` benötigt. `/pc protokoll` zeigt höchstens die letzten 20 Audit-Einträge.

Auch natürliche Suchbefehle funktionieren, zum Beispiel `suche flugzeug` oder `google flugzeug`. Ein einzelnes Wort wird nicht automatisch als Websuche interpretiert.

Bei einer unbekannten Frage fragt die KI zuerst, ob sie das Thema mit zwei Quellen prüfen und lernen soll. Erst eine Antwort wie `ja` startet die Suche.

Das gelernte Wissen wird im Speicher zwischengespeichert und nach jeder Änderung automatisch neu eingelesen. Dadurch bleiben Antworten schnell und neue Themen werden trotzdem ohne Neustart verfügbar.

## Unterhaltungen speichern

Im Chat kannst du Verläufe lokal speichern und später wieder laden:

```text
/speichern mein_projekt
/gespeichert
/laden mein_projekt
```

Die Dateien liegen im Ordner `unterhaltungen` und verlassen den Computer nicht.

## Bilder erstellen

Die lokale KI kann aus Beschreibungen eigene SVG-Bilder erzeugen:

```text
/bild ein rotes Flugzeug über Bergen
erstelle ein bild von einem Wald bei Nacht
zeichne einen Roboter
```

Die fertigen Dateien liegen im Ordner `bilder`. Das ist eine lokale, deterministische SVG-Vektorgrafik-Funktion und kein fotorealistisches Bildmodell.

## Eigenes GAN trainieren

Für ein echtes, selbst programmiertes Bildmodell gibt es zusätzlich `gan_bilder.py`. Es trainiert ausschließlich mit Bildern aus deinem lokalen Ordner und benötigt keine Cloud und kein Ollama.

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-gan.txt
mkdir bild_daten\bilder
# Frauenbilder in bild_daten\frauen legen
.venv\Scripts\python.exe gan_bilder.py train bild_daten --epochs 1000 --batch-size 1 --output gan_text_ergebnisse
.venv\Scripts\python.exe gan_bilder.py generate gan_text_ergebnisse\generator.pt bilder\frauen_gan.png --text frauen --factor 0.0
```

Das Bildnetzwerk kann ebenfalls dauerhaft trainieren:

```powershell
.venv\Scripts\python.exe gan_bilder.py train-dauerhaft bild_daten --batch-size 1 --output gan_text_ergebnisse
```

Dabei lernen Generator und Diskriminator im selben Prozess ohne Wartezeit zwischen den Epochen weiter. Nach jeder Epoche werden `generator.pt`, `diskriminator.pt`, die Optimizer-Zustände und ein Vorschaubild gespeichert. Wenn du den Befehl erneut startest, wird der letzte Checkpoint geladen und ab der nächsten Epoche fortgesetzt. Mit `Strg+C` beendest du den Prozess; der letzte abgeschlossene Checkpoint bleibt erhalten. Alte Checkpoints aus der früheren 64x64-Architektur sind nicht kompatibel und starten einmalig neu.

Das GAN erzeugt 512x512-Pixel-Bilder aus dem, was es aus deinem Bildordner gelernt hat. Der Parameter `--text frauen` wählt die Kategorie des Unterordners. Lege weitere Kategorien in eigene Unterordner, zum Beispiel `bild_daten\flugzeuge`. Für fotorealistische Ergebnisse brauchst du viele ähnliche Trainingsbilder, meist mehrere hundert bis tausend. Mit wenigen Bildern entstehen oft abstrakte oder fehlerhafte Bilder. Die hohe Auflösung benötigt deutlich mehr Rechenzeit und Speicher.

Das ist ein neues text-konditioniertes Modell. Alte Checkpoints aus `gan_ergebnisse` passen nicht dazu; trainiere mit einem neuen Ausgabeordner wie `gan_text_ergebnisse`.

## Mit dir lernen

Jede Unterhaltung wird zusätzlich als lokales Trainingsbeispiel in `gespraeche.txt` gespeichert. Nach Gesprächen kannst du das Modell mit deinem Wissen und den Dialogen neu trainieren:

```powershell
python ki.py train-code code_daten 5 3000
```

So lernt die KI deinen Schreibstil und wiederkehrende Antwortmuster. Sie wird dadurch nicht zu ChatGPT: Das kleine Modell kann keine menschliche Bedeutung zuverlässig verstehen und erzeugt weiterhin nur lokale Muster.

Antworten aus geprüftem Wissen werden jetzt automatisch sprachlich geglättet: mit vollständigen Sätzen, klarer Einleitung und Hinweis auf den Quellenabgleich.

Die Unterhaltung erkennt außerdem Begrüßungen, Dank und Anschlussfragen wie `mehr dazu`, `warum?` oder `gib mir ein Beispiel`. Das aktuelle Thema bleibt während des Chats im Gesprächskontext.

Vor jeder Antwort prüft die KI kurz Gesprächskontext und lokales Wissen. Sie zeigt dabei nur einen Status an und gibt keine internen Gedankengänge aus.

Bei jeder Suche versucht die KI zusätzlich, das Thema mit zwei Quellen (Wikipedia und DuckDuckGo Instant Answers) zu prüfen und nur dann in `gelernt.txt` lokal zu speichern. Beim nächsten Training wird dieses Wissen mittrainiert:

```powershell
python ki.py train-code code_daten 5 100
```

Dafür muss beim Suchen eine Internetverbindung bestehen. Wenn nur eine Quelle antwortet, wird nichts als geprüft gespeichert. Die Texte werden nicht an einen KI-Dienst gesendet.

Bekannte Webseiten können direkt genannt werden: `chatgbt`, `chatgpt`, `öffne chatgpt`, `google`, `bing`, `github`, `stackoverflow`, `npm`, `pypi`, `youtube`, `twitch`, `reddit`, `instagram`, `facebook`, `tiktok`, `x` oder `wikipedia`. Die Adresse wird aus einer festen sicheren Liste geöffnet.

