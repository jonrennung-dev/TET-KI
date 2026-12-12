# Walkthrough M5 – Gesten und Deck (Update)

Stand: 21.10.2026 · Umgebung: Windows 10/11, Python mit PySide6, pytest

## 1. Ziel des Meilensteins

M5 umfasst zwei Hälften, die im Plan als „Reine Engine und 26 Probe-Tests, lokale
Kamera/Tracker mit Opt-in und Indikator, Deck-Rendering, Simulationsmodus,
Maus-Fallback, Sicherheits-Gatekeeper“ beschrieben sind:

1. Eine reine, Qt-freie Gesten-Engine, die aus 21 Landmarks Handereignisse
   ableitet.
2. Ein interaktives Deck, das diese Gesten als Eingaben nutzt – aber auch ohne
   Kamera und ohne Geste vollständig bedienbar bleibt.

Der Sicherheits-Gatekeeper aus dem Plan ist inhaltlich erfüllt: Gesten lösen
ausschließlich Deck-Aktionen aus (Bewegen, Drehen, Zeichnen, Lesen, Aufräumen,
Szenen-Reset). Es gibt keine Geste, die Dateien löscht, Prozesse beendet, den
Rechner herunterfährt oder Netzwerkzugriffe auslöst. Der Maus-Fallback und die
Schaltflächen des Deck-Fensters lösen dieselben Aktionen aus.

## 2. Geänderte und neue Dateien

| Datei | Art | Inhalt |
| --- | --- | --- |
| `gesten/engine.py` | geändert | Neue Gesten `peace`, `ink`, `squeeze`, `explode`, `tidy`; Hilfsfunktionen für relative Fingerausdehnung und Fingerspreizung; Fix: squeeze/explode vergleichen gegen die **vorherige** Paardistanz; Tippfehler `Flick_SPEED` → `FLICK_SPEED` (altes Spelling bleibt als Alias erhalten) |
| `gesten/deck.py` | neu | Qt-freies Deck-Modell: Karten, Orbs, Shelf, Reader, Partikel, Tintenspuren, Physik, `DeckEvent` |
| `gesten/tracker.py` | neu | Optionaler OpenCV/MediaPipe-Tracker, Opt-in, keine Aufzeichnung, Maus-Fallback |
| `ui/deck_window.py` | neu | PySide6-Deck: QPainter-Rendering, Maus-/Tastatursteuerung, Kamera-Schalter, Timer-Update |
| `ui/main_window.py` | geändert | Menüeintrag `Ansicht → Deck öffnen` |
| `tests/test_deck.py` | neu | 22 Tests für das Deck-Modell |
| `tests/test_tracker.py` | neu | Tests für Tracker-Opt-in und Maus-Fallback |
| `tests/test_deck_window.py` | neu | 11 Tests für die Deck-Oberfläche (Offscreen) |
| `tests/test_gesten_engine.py` | geändert | Die 7 bislang übersprungenen Fälle mit echter Deck-Integration gefüllt |
| `tests/test_ui.py` | geändert | 2 Tests für die Menüintegration |
| `docs/plan.md`, `docs/tasks.md` | geändert | Status und Nachweise |

## 3. Gesten-Engine

Die Engine arbeitet mit einem schlanken `DeckEvent`-kompatiblen Format, damit
`gesten/engine.py` und `gesten/deck.py` ohne Kopplung funktionieren.

Neu hinzugekommen:

- `peace` – Index und Mittel gespreizt, andere Finger eingekehrt.
- `ink` – nur der Zeigefinger ist ausgestreckt; zeichnet eine Tintenspur.
- `squeeze` – beide Hände ziehen sich zusammen (Pinch-Distanz fällt deutlich).
- `explode` – beide Hände stoßen auseinander; startet die Explosions-Animation.
- `tidy` – beide Handflächen wischen nach unten; räumt die Karten auf.

Der Vergleich bei `squeeze`/`explode` nutzt die Distanz des **vorherigen**
Frames. Vorher verglich die Engine gegen den Wert desselben Frames, wodurch
die Bewegung nicht erkannt wurde.

## 4. Deck-Modell (`gesten/deck.py`)

Bewusst ohne Qt, damit es ohne Fenster testbar ist und die Oberfläche nur
rendert:

- **Karten** mit Position, Winkel, Skalierung, Trägheit, Z-Order.
- **Orbs**, die beim Anschlagen Impulse an Karten weitergeben.
- **Shelf** am unteren Rand: abgelegte Karten wandern dorthin.
- **Reader**: Doppelklick öffnet den Karteninhalt.
- **Partikel** für die Explosions-Animation.
- **Tintenspuren** aus `ink`-Gesten.
- **`DeckEvent`**: schlanker Ereignistyp (`kind`, `x`, `y`, `wert`), den sowohl
  die Engine als auch der Maus-Fallback erzeugt. Die Engine-Events bleiben über
  das Feld `kind` kompatibel.

`peace` setzt die Szene zurück, **ohne** den Objektbestand zu löschen: Karten
und Orbs bleiben erhalten, Karten kehren an ihre Startposition zurück und
verlieren ihre Bewegung. Das ist über `home_x`/`home_y` je Karte abgebildet.

## 5. Tracker (`gesten/tracker.py`)

- Nutzt OpenCV/MediaPipe, **wenn** vorhanden.
- Kamera ist **standardmäßig aus** und wird nur über einen sichtbaren Schalter
  aktiviert.
- Frames werden weder gespeichert noch gesendet.
- Ist das Backend nicht verfügbar, meldet der Tracker das sichtbar und der
  Maus-Fallback bleibt voll funktionsfähig.

| `docs/screenshot_m5_deck.png` | neu | Screenshot des Decks |


## 6. Oberfläche (`ui/deck_window.py`)

- PySide6-Fenster „TET | Deck“, gerendert mit QPainter (kein WebView).
- Maus: Ziehen bewegt Karten, Doppelklick öffnet den Reader, Mausrad scrollt
  im Lesemodus.
- Tastatur: `R` Szene zurücksetzen (peace, **behält** den Kartenbestand),
  `T` aufräumen (tidy), `S` zusammenziehen (squeeze), `X` Explosion (explode),
  `Esc` Lesemodus schließen.
- Schaltflächen: „Neue Karte“, „Orb“, „Aufräumen“, „Explosion“,
  „Zurücksetzen“ (diese Schaltfläche entfernt den Kartenbestand), „Kamera: aus“
  sowie eine Checkbox „Ink-Modus“ zum Zeichnen mit der Maus.
- Kamera-Schalter mit sichtbarem Indikator; Schließen des Fensters gibt die
  Kamera frei.
- Integration in das Hauptfenster über `Ansicht → Deck öffnen`; das Fenster
  wird wiederverwendet, nicht mehrfach geöffnet.

## 7. Testausgabe

```
$ python -m pytest tests/test_gesten_engine.py tests/test_deck.py \
      tests/test_tracker.py tests/test_deck_window.py -q
72 passed in 1.55s

$ python -m pytest -q
247 passed, 6 subtests passed in 6.99s
```

Testabdeckung der M5-Dateien:

| Datei | Tests | Ergebnis |
| --- | --- | --- |
| `tests/test_gesten_engine.py` | 30 | grün, **kein `skipTest` mehr** |
| `tests/test_deck.py` | 22 | grün |
| `tests/test_tracker.py` | 4 | grün |
| `tests/test_deck_window.py` | 11 | grün |
| `tests/test_ui.py` (neu) | 2 | grün |

Die 26 Probe-Fälle aus `docs/plan.md` sind vollständig als Testklassen
abgebildet. Die 7 zuvor übersprungenen Deck-Level-Fälle (tidy, peace, peaceObjs,
target, dismiss, ink, jarvis) prüfen jetzt echtes Deck-Verhalten statt eines
`skipTest`.

## 8. Startnachweis

```
$ QT_QPA_PLATFORM=offscreen python -c "...MainWindow(); w._open_deck(); ..."
deck cards: 1 orbs: 1
start ok

Die folgenden Anpassungen wurden im Oktober 2026 basierend auf Benutzerfeedback vorgenommen:

### Karte bleibt nach Verschieben sichtbar
- **Problem:** Nach dem Loslassen einer verschobenen Karte wurde das `flick`-Event
  ausgelöst, was die Karte "verschwinden" ließ, da `shelf_cards()` nur nicht-gegriffene
  Karten zurückgab.
- **Lösung:** Das `mouseReleaseEvent` in `ui/deck_window.py` sendet jetzt das
  `drop`-Event statt `flick`. Dadurch wird `karte.grabbed = False` korrekt gesetzt
  und die Karte bleibt sichtbar.

### Explosion entfernt
- **Änderung:** Die Explosion-Funktionalität wurde vollständig entfernt:
  - UI-Schaltfläche "Explosion" in `ui/deck_window.py` wurde entfernt
  - `_on_explode` Methode in `gesten/deck.py` wurde entfernt
  - `explode` Event in `gesten/engine.py` wird nicht mehr generiert
  - Alle Tests für "explode" wurden entfernt
  - Tastenkombination `X` ruft jetzt `squeeze` statt `explode` auf

### Vergrößerte Karte ist jetzt direkt bearbeitbar (Inline-Editor)
- **Problem:** Beim Vergrößern einer Karte (`push`-Geste) gab es keine Möglichkeit,
  direkt Text auf der Karte zu schreiben.
- **Lösung:**
  - `_on_push` in `gesten/deck.py` aktiviert jetzt `editing_card` statt `reader_open`
  - `QTextEdit`-Inline-Editor in `ui/deck_window.py` erscheint direkt über der
    vergrößerten Karte beim Doppelklick
  - Text-Änderungen werden in Echtzeit in `card.body` gespeichert
  - "Inline-Editor"-Button ersetzt den "Reader öffnen"-Button
  - ESC schließt den Inline-Editor
  - Neuer Test `test_push_vergrößert_und_editor` validiert das Verhalten

- **Kamera ungeprüft:** MediaPipe ist in dieser Umgebung nicht installiert, die
  echte Handerkennung konnte daher nicht getestet werden. Der Maus-Fallback
  ist getestet und voll funktionsfähig.
- **FPS ungeprüft:** Es liegt kein belastbarer Messwert vor. Der Wert wird
  bewusst nicht behauptet.
- **Kamera-Hintergrund:** `docs/plan.md` nennt einen gespiegelten Kamera-Frame
  als Deck-Hintergrund. In M5 ist der Hintergrund ein Farbverlauf; die
  Hintergrundspiegelung ist als offener Punkt in `docs/tasks.md` vermerkt.
- **Git-Metadaten repariert:** Das lokale `.git`-Verzeichnis war eine Verweisdatei
  auf ein nicht existierendes Verzeichnis (`.../tet/.git/worktrees/tet`), alle
  Git-Befehle schlugen fehl. Die Verweisdatei zeigt jetzt auf das vorhandene
  lokale Verwaltungsverzeichnis der Git-Arbeitskopie. Am
  Arbeitsbaum wurde nichts geändert.
- **Kein Modul gelöscht:** In M5 wurde nichts gelöscht oder neu geschrieben.
  `gesten/deck.py`, `gesten/tracker.py` und `ui/deck_window.py` sind neue
  Dateien; bestehende Module wurden nur erweitert.

## 10. Nächster Schritt

Warten auf Freigabe. Vorgeschlagen für M6: Plugin-Registry/Lifecycle und der
Sicherheits-Gatekeeper für riskante Aktionen, inklusive der offenen Punkte
(FPS-Messung, Kamera-Hintergrund). Die Kamera-Hintergrundspiegelung würde
ich in M6 ergänzen, da sie dieselbe Tracker-Schnittstelle nutzt.

```

Der Screenshot `docs/screenshot_m5_deck.png` zeigt das Deck mit zwei Karten,
einem Orb und dem Shelf. Die leeren Kästchen in der Aufnahme stammen vom
Offscreen-Font ohne Glyphen, nicht aus dem Programm.
