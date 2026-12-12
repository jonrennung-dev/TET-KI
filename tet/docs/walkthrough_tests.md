# Walkthrough – PC-Sicherheit und TaskManager-Tests

## Änderungen

- `tests/test_pc_steuerung.py` ergänzt 11 Tests über `pc_steuerung.execute()`. Die Fälle prüfen Prozessstarts nur mit gemocktem `subprocess.Popen`, Browseraufrufe nur mit gemocktem `webbrowser.open_new_tab` und begrenzen Settings sowie Audit-Logs auf `tmp_path`.
- `tests/test_task_manager.py` ergänzt 6 Tests für Workerfehler, unbekannte IDs, unabhängige Tasks, `stop_all()` inklusive Timeout und erneute Registrierung abgeschlossener Task-IDs. Synchronisierung verwendet `threading.Event` und Thread-Join statt `time.sleep()`.
- `pc_steuerung.execute()` bricht einen Workflow bei einer Ablehnung ab, startet keine Folgeschritte und protokolliert den Status als `abgebrochen`. Ein erfolgreicher Workflow läuft weiterhin vollständig.
- `TaskManager.stop_all()` respektiert die verbleibende Gesamtwartezeit und meldet einen noch lebenden Worker nicht mehr als `STOPPED`.
- `core/meta_learning.py` wurde aus den vorhandenen Methodenfragmenten strukturell wiederhergestellt; die Context-Inferenz pad/trunkiert State-Vektoren auf die erwartete Encoder-Eingabegröße. Die globalen NumPy-Zufallsseeds beim Erzeugen der Lernkomponenten wurden entfernt.
- Veraltete Top-Level-Imports des Vektor-Gedächtnisses wurden auf `tools.vektor_gedaechtnis` aktualisiert. Der Auto-Pilot fragt `learned_answer()` ab; `/sprich` und `/vorlesen` verwenden wieder denselben Sprachhandler.
- Deck-, Dashboard-, Sprach-, Retrieval- und unbekannte-Frage-Tests stimmen mit den tatsächlichen Schnittstellen überein. Lokale KI-Tests leiten Vektordateien nach `TemporaryDirectory` um und indexieren keine Nutzerdaten.
- `SimplePolicyLearner` erhält im Update-Test eine uniforme, feste Start-Policy, damit Bias-Änderungen nicht von zufälligen Startgewichten abhängen.
- Cache-Invalidierungstest schreibt nun nach der ersten Korpusabfrage eine Datei anderer Größe. Auf Windows können zwei unmittelbare gleich große Schreibvorgänge denselben `mtime_ns` liefern; der Cache-Vertrag verwendet Zeitstempel plus Größe.
- Bestehende Nutzerdaten und uncommittete Änderungen außerhalb dieser Änderung wurden nicht verändert.

## Testergebnisse

`python -m pytest -q tests/test_pc_steuerung.py tests/test_task_manager.py tests/test_meta_learning.py`:

```text
22 passed, 1 warning
```

Weitere fokussierte Läufe: `tests/test_eval_v2.py tests/test_m4_ki.py` – 30 passed; Deck plus zwei Core-Regressionen – 24 passed; `tests/test_meta_learning.py tests/test_autopilot.py tests/test_lokale_ki.py` – 44 passed, 6 Subtests.

Die Warnung stammt von `pyproject.toml`: installierte pytest-Version erkennt die Option `verbosity` nicht.

`python -m py_compile core/meta_learning.py` war erfolgreich. `python -m pytest --collect-only -q`:

```text
359 tests collected
```

Der finale vollständige Lauf `python -m pytest -q` endete mit:

```text
359 passed, 1 warning, 6 subtests passed
```

Der zwischenzeitliche Cache-Fehler war `tests/test_daten_routing.py::test_vektor_korpus_liest_gzip_wissen`: die geänderte Quelldatei hatte dieselbe Größe und wegen der Windows-Zeitstempelauflösung dieselbe `mtime_ns`. Das Fixture verwendet nun eine andere Größe; `tests/test_daten_routing.py` besteht mit 6 Tests. Die finale Suite besteht vollständig.

## Offene Punkte

- Die Warnung `Unknown config option: verbosity` stammt aus der installierten pytest-Version; die Änderung von `pyproject.toml` wurde nicht vorgenommen.