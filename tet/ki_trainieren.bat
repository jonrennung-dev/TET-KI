@echo off
setlocal
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1

rem Trainiert die lokale KI per Doppelklick:
rem   1. RNN (Basis-Zeichenmodell)
rem   2. Sprachtransformer (100% reines Python, bibliotheksfrei, BPE)
rem   3. Grosses Modell (optional, nutzt Beschleunigung wenn verfuegbar)

cd /d "%~dp0"

set "PY_CMD=.venv\Scripts\python.exe"
if not exist "%PY_CMD%" (
    set "PY_CMD=python"
)

echo ============================================
echo  1/3: RNN trainieren (Basis-Zeichenmodell)
echo ============================================
if exist "code_daten" (
    %PY_CMD% -X utf8 ki.py train-code code_daten
) else (
    %PY_CMD% -X utf8 ki.py train
)
if errorlevel 1 echo [Warnung] RNN-Training hat mit einem Fehler geendet.

echo.
echo ============================================
echo  2/3: Sprachtransformer trainieren
echo       (100%% unabhaengig, bibliotheksfrei, BPE)
echo ============================================
%PY_CMD% -X utf8 ki.py sprach-train
if errorlevel 1 echo [Warnung] Sprachtransformer-Training hat mit einem Fehler geendet.

echo.
echo ============================================
echo  3/3: Grosses Modell trainieren
echo       (Optional: nutzt Beschleunigung wenn verfuegbar)
echo ============================================
%PY_CMD% -c "import torch" >nul 2>&1
if not errorlevel 1 (
    echo [Info] Trainings-Beschleunigung verfuegbar - trainiere grosses Modell...
    %PY_CMD% -X utf8 train_torch.py --size small --epochs 20
    if errorlevel 1 echo [Hinweis] Erweitertes Training beendet.
) else (
    echo [Info] PyTorch nicht vorhanden - Schritt wird uebersprungen.
    echo        TET bleibt 100%% autark und laeuft mit den lokalen Modellen!
)

echo.
echo ============================================
echo  Fertig! Gespeicherte Modelle bereit.
echo  Starte Oberflaeche...
echo ============================================
%PY_CMD% -X utf8 start_tet.py
pause


