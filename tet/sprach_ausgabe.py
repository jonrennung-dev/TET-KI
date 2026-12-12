"""Lokale Offline-Sprachausgabe (Text-to-Speech / TTS) für Windows.

Nutzt die integrierte Windows Speech API (SAPI) vollständig lokal und offline
ohne Cloud-Dienst oder Drittbibliotheken. Läuft asynchron im Hintergrund,
sodass die Benutzeroberfläche flüssig bleibt.
"""

import re
import subprocess
import sys
import threading
from typing import Optional

_aktueller_prozess: Optional[subprocess.Popen] = None
_prozess_lock = threading.Lock()


def bereinige_fuer_sprache(text: str) -> str:
    """Entfernt Markdown, Codeblöcke und Sonderzeichen für flüssiges Vorlesen."""
    # Code-Blöcke ``` ... ``` entfernen
    text = re.sub(r"```[\s\S]*?```", " [Code-Abschnitt übersprungen] ", text)
    # Inline-Code `...`
    text = re.sub(r"`([^`]+)`", r"\1", text)
    # Markdown-Links [Text](URL) -> Text
    text = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", text)
    # Aufzählungszeichen und Sonderzeichen glätten
    text = text.replace("•", "").replace("★", "").replace("💬", "").replace("🤖", "").replace("👤", "").replace("⚡", "")
    # URLs entfernen
    text = re.sub(r"https?://\S+", "Webadresse", text)
    # Mehrfache Leerzeichen und Zeilenumbrüche glätten
    text = re.sub(r"\s+", " ", text).strip()
    return text


def stoppe_sprache():
    """Bricht die aktuelle Sprachausgabe sofort ab."""
    global _aktueller_prozess
    with _prozess_lock:
        if _aktueller_prozess is not None and _aktueller_prozess.poll() is None:
            try:
                _aktueller_prozess.terminate()
            except OSError:
                pass
            _aktueller_prozess = None


_cache_stimmen: list[dict] = []


def ermittle_verfuegbare_stimmen() -> list[dict]:
    """Ermittelt alle lokal installierten Windows-SAPI-Stimmen."""
    global _cache_stimmen
    if _cache_stimmen:
        return list(_cache_stimmen)
    if sys.platform != "win32":
        return []

    ps_script = (
        "Add-Type -AssemblyName System.Speech; "
        "$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "foreach ($voice in $synth.GetInstalledVoices()) { "
        "  $info = $voice.VoiceInfo; "
        "  Write-Output ($info.Name + ';;;' + $info.Culture.Name + ';;;' + $info.Gender); "
        "}"
    )
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=6,
        )
        stimmen = []
        for line in proc.stdout.strip().splitlines():
            line = line.strip()
            if not line or ";;;" not in line:
                continue
            teile = line.split(";;;")
            if len(teile) >= 2:
                stimmen.append({
                    "name": teile[0].strip(),
                    "kultur": teile[1].strip(),
                    "geschlecht": teile[2].strip() if len(teile) > 2 else "Unbekannt",
                })
        _cache_stimmen = stimmen
        return list(_cache_stimmen)
    except Exception:
        return []


def _speech_worker(
    sauberer_text: str,
    stimme: Optional[str] = None,
    rate: int = 0,
    lautstaerke: int = 100,
):
    global _aktueller_prozess
    if not sauberer_text:
        return

    stoppe_sprache()

    rate = max(-10, min(10, int(rate)))
    lautstaerke = max(0, min(100, int(lautstaerke)))

    ps_lines = [
        "Add-Type -AssemblyName System.Speech;",
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;",
        f"$s.Rate = {rate};",
        f"$s.Volume = {lautstaerke};",
    ]
    if stimme:
        sicher_stimme = re.sub(r'["\';$`]', '', stimme).strip()
        if sicher_stimme:
            ps_lines.append(f"try {{ $s.SelectVoice('{sicher_stimme}') }} catch {{ }};")
    ps_lines.append("$s.Speak([Console]::In.ReadToEnd())")
    ps_command = " ".join(ps_lines)

    try:
        proc = subprocess.Popen(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_command],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        with _prozess_lock:
            _aktueller_prozess = proc
        proc.communicate(input=sauberer_text.encode("utf-8"))
    except Exception:
        pass
    finally:
        with _prozess_lock:
            if _aktueller_prozess == proc:
                _aktueller_prozess = None


def vorlesen(
    text: str,
    asynchron: bool = True,
    stimme: Optional[str] = None,
    rate: int = 0,
    lautstaerke: int = 100,
):
    """Liest einen Text über die Lautsprecher vor."""
    if sys.platform != "win32":
        return

    sauberer_text = bereinige_fuer_sprache(text)
    if not sauberer_text:
        return

    if asynchron:
        thread = threading.Thread(
            target=_speech_worker,
            args=(sauberer_text, stimme, rate, lautstaerke),
            daemon=True,
        )
        thread.start()
    else:
        _speech_worker(sauberer_text, stimme, rate, lautstaerke)


def ist_sprachausgabe_aktiv() -> bool:
    """Gibt True zurück, wenn gerade gesprochen wird."""
    with _prozess_lock:
        return _aktueller_prozess is not None and _aktueller_prozess.poll() is None


if __name__ == "__main__":
    print("Teste lokale Sprachausgabe...")
    stimmen = ermittle_verfuegbare_stimmen()
    print(f"Gefundene Stimmen: {stimmen}")
    vorlesen("Hallo! Ich bin deine lokale KI und kann jetzt flüssig sprechen.", asynchron=False)
    print("Sprachausgabe abgeschlossen.")

