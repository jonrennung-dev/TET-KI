"""TET Core: Das zentrale Gehirn und der universelle Orchestrator.

Trennt Logik vollständig von der Oberfläche.
Die UI ruft ausschließlich tet_core.handle_command(text, ...) auf.
"""

from __future__ import annotations

import json
import logging
import os
import queue
import re
import shlex
import sys
import subprocess
import threading
import time
from datetime import datetime
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from bilder import IMAGE_DIR, create_image, open_image
from ki import (
    DATA_STORAGE,
    CONVERSATIONS_DIR,
    IMAGE_COMMAND_PREFIXES,
    analyze_text,
    classify_intent,
    conversational_response,
    conversation_path,
    detect_language,
    find_connections,
    format_response,
    generate_text as ki_generate_text,
    learned_answer,
    list_conversations,
    load_conversation,
    save_conversation,
    smalltalk_response,
    sprach_generate,
    summarize_text,
    text_command,
    qwen_tool_decision as ki_qwen_tool_decision,
)
from pc_steuerung import execute as execute_pc_command, known_site_url, normalize_natural_command
from core import lernregeln
from core import lernzyklus
from core import modelle as modell_verwaltung
from core import rea_tool
from core.meta_learning import create_meta_rl_instance
from core.settings_service import read_settings
from core.security import GLOBAL_SECURITY, SecurityManager
from core.task_manager import GLOBAL_TASK_MANAGER, TaskStatus
from sammler.pipeline import load_configured_sources
from ki_engine import (
    Activation,
    Curriculum,
    GridWorld,
    Linear,
    LiveInput,
    QAgent,
    Sequential,
    SyntheticData,
    TrainingPipeline,
)
# Local offline speech output (Windows SAPI, no external libs)
from sprach_ausgabe import vorlesen, ist_sprachausgabe_aktiv, stoppe_sprache, ermittle_verfuegbare_stimmen

# TET Second Brain – Graph-Suche & -Bearbeitung
from core import graph_storage
from core.graph_model import Card, Link, Cluster, GraphState
from runtime_paths import user_data_path
from typing import Any

# TETTransformer wird lazy importiert (wie in ki.py), damit tet_core ohne torch startet
_TET_TRANSFORMER = None
_TET_MODEL_PATH = user_data_path("engine_modelle", "tet_nano.pt")

logger = logging.getLogger("tet.core")

# Meta-Learning Instanz für hybrides Lernen
meta_rl = create_meta_rl_instance()

_CPU_COUNTERS: tuple[int, int] | None = None
CHAT_UNDO_SECURITY = SecurityManager()
MEMORY_UNDO_SECURITY = SecurityManager()
SETTINGS_FILE = user_data_path("einstellungen.json")
APP_SETTINGS_FILE = user_data_path("config", "settings.json")
UI_SETTING_KEYS = {
    "auto_tools",
    "auto_speak",
    "speech_recognition_enabled",
    "allow_all_pc_actions",
    "font_size",
    "background_color",
    "accent_color",
    "theme_mode",
    "sammler_kontakt",
    "tts_voice",
    "tts_rate",
}
QWEN_TOOL_COMMANDS = {
    "/analyse", "/bild", "/chat", "/code", "/daten", "/dateien", "/gedaechtnis",
    "/generiere", "/graph", "/hilfe", "/laden", "/modell", "/pc", "/profil",
    "/regel", "/speichern", "/sprachtransformer", "/sprache", "/sprich", "/status",
    "/suche", "/zusammenfassung", "/zusammenhang", "/transformer", "/training",
    "/unterhaltungen", "/vorlesen",
}


def _validate_qwen_tool_command(command: str) -> str | None:
    if not isinstance(command, str) or not command or len(command) > 500:
        return None
    command = command.strip()
    if not command.startswith("/") or "\n" in command or "\r" in command:
        return None
    parts = command.split(maxsplit=2)
    if parts[0].casefold() not in QWEN_TOOL_COMMANDS:
        return None
    if parts[0].casefold() == "/pc":
        action = parts[1].casefold() if len(parts) > 1 else ""
        if action in {"open", "start", "search"} and len(parts) == 3:
            action = {"open": "starte", "start": "starte", "search": "suche"}[action]
            command = f"/pc {action} {parts[2]}"
        elif action == "oeffne" and len(parts) == 3 and not Path(parts[2]).expanduser().exists():
            command = f"/pc starte {parts[2]}"
            action = "starte"
        if action in {"workflow", "notaus", "not-aus", "sicherheit"} or ";" in command:
            return None
    return command
CODE_DIR = user_data_path("code_daten")
DATA_VIEW_ROOTS = (
    user_data_path("wissen.txt"),
    user_data_path("gelernt.txt"),
    user_data_path("code_daten"),
    user_data_path("unterhaltungen"),
    user_data_path("daten", "gesammelt"),
)
CODE_EXTENSIONS = {
    ".py", ".js", ".ts", ".java", ".c", ".h", ".cpp", ".cs",
    ".go", ".rs", ".md", ".txt", ".json", ".html", ".css", ".sql",
}


def _try_auto_pilot(
    cleaned: str,
    thoughts: list[str],
    confirm_callback: Callable[[str, str], bool] | None,
) -> "CommandResult | None":
    from core.intent import recognize_intent
    if cleaned.startswith("/"):
        return None
    intent = recognize_intent(cleaned)
    if intent.name == "leer" or intent.confidence < 0.60:
        return None
    e = intent.entities
    if intent.name == "smalltalk":
        resp = smalltalk_response(cleaned)
        if resp:
            return CommandResult(
                text=resp,
                sender="KI",
                tag="ki",
                thoughts=thoughts + ["Auto-Pilot: Smalltalk erkannt und beantwortet."],
            )
        return None
    if intent.name == "frage_wissen":
        frage = e.get("frage", cleaned)
        antwort = learned_answer(frage)
        if antwort:
            return CommandResult(text=antwort, sender="KI", tag="ki", thoughts=thoughts + ["Auto-Pilot: Wissensfrage beantwortet."])
        if modell_verwaltung.lese_override() == modell_verwaltung.QWEN_ID:
            return None
        return CommandResult(text=f"Ich habe eine Frage erkannt: '{frage}'. Keine lokale Antwort gefunden. Soll ich sie mit dem Sprachtransformer generieren? (Antworte: 'schreibe einen Text über {frage}')", sender="System", tag="system", thoughts=thoughts + ["Auto-Pilot: Wissensfrage, keine lokale Antwort."])
    if intent.name == "text_generiere":
        if modell_verwaltung.lese_override() == modell_verwaltung.QWEN_ID:
            return None
        thema = e.get("thema", cleaned)
        task_id = f"text_gen_{time.time_ns()}"

        def run_text_gen(stop_event, update_progress):
            try:
                generiert = sprach_generate(thema, length=120)
                update_progress({"task_result": generiert, "nachricht": "Fertig"})
            except Exception as exc:
                update_progress({"task_error": str(exc), "nachricht": "Fehler"})

        GLOBAL_TASK_MANAGER.register_task(task_id, f"Textgenerierung: {thema[:40]}", run_text_gen)
        GLOBAL_TASK_MANAGER.start_task(task_id)
        return CommandResult(
            text=f"Textgenerierung für '{thema}' läuft im Hintergrund (Task: {task_id}). Nutze '/status' für den Fortschritt.",
            sender="System",
            tag="system",
            thoughts=thoughts + [f"Auto-Pilot: Textgenerierung für '{thema}' als Hintergrundtask gestartet."],
            metadata={"task_id": task_id},
        )
    if intent.name == "bild_erstelle":
        prompt = e.get("prompt", cleaned)
        task_id = f"bild_{time.time_ns()}"

        def run_bild(stop_event, update_progress):
            try:
                res = create_image(prompt)
                update_progress({"task_result": res, "nachricht": "Fertig"})
            except OSError as err:
                update_progress({"task_error": str(err), "nachricht": "Fehler"})

        GLOBAL_TASK_MANAGER.register_task(task_id, f"Bild: {prompt[:40]}", run_bild)
        GLOBAL_TASK_MANAGER.start_task(task_id)
        return CommandResult(
            text=f"Bilderstellung für '{prompt}' läuft im Hintergrund (Task: {task_id}). Nutze '/status' für den Fortschritt.",
            sender="System",
            tag="system",
            thoughts=thoughts + [f"Auto-Pilot: Bild für '{prompt}' als Hintergrundtask gestartet."],
            metadata={"task_id": task_id},
        )
    if intent.name == "code_generiere":
        prompt = e.get("prompt", cleaned)
        return CommandResult(text=f"Ich habe einen Code-Wunsch erkannt: '{prompt}'. Nutze '/code {prompt}'.", sender="System", tag="system", thoughts=thoughts)
    if intent.name in {"pc_starte_app", "pc_suche", "web_oeffne"}:
        if confirm_callback is None:
            ziel = e.get("app") or e.get("query") or e.get("site") or cleaned
            return CommandResult(text=f"Ich habe eine PC-Aktion erkannt ({intent.name}), aber keine Bestätigungsmöglichkeit. Nutze z. B. '/pc starte {ziel}'.", sender="System", tag="system", thoughts=thoughts)
        if intent.name == "pc_starte_app":
            pc_cmd = f"/pc starte {e['app']}"
        elif intent.name == "pc_suche":
            pc_cmd = f"/pc suche {e['query']}"
        else:
            pc_cmd = f"/pc öffne {e['site']}"
        try:
            response = execute_pc_command(pc_cmd, confirm=confirm_callback)
        except (OSError, UnicodeDecodeError) as err:
            response = f"PC-Fehler: {err}"
        return CommandResult(text=response, sender="PC", tag="pc", thoughts=thoughts + [f"Auto-Pilot: PC-Aktion '{intent.name}'."])
    if intent.name == "modell_trainiere":
        modell = e.get("modell", "rnn")
        return CommandResult(text=f"Ich habe erkannt, dass du {modell} trainieren möchtest. Nutze '/sprach-train' für den Transformer oder den Trainings-Button.", sender="System", tag="system", thoughts=thoughts + [f"Auto-Pilot: Trainingswunsch für '{modell}'."])

    # --- TET Second Brain (Graph) ---
    if intent.name == "graph_suche":
        query = e.get("query", cleaned)
        try:
            treffer = search_graph(query, limit=10)
            if not treffer:
                return CommandResult(text=f"Im TET-Graphen kein Treffer für '{query}' gefunden.", sender="KI", tag="ki", thoughts=thoughts + [f"Auto-Pilot: Graph-Suche '{query}' ohne Treffer."])
            antwort = f"Gefundene {len(treffer)} Treffer im TET-Graphen:\n\n"
            for i, t in enumerate(treffer, 1):
                if t["type"] == "card":
                    antwort += f"{i}. {t['title']}\n"
                    if t['body']:
                        antwort += f"   {t['body'][:200]}...\n"
                    antwort += f"   → Cluster: {t['cluster']}\n"
                    if t['tags']:
                        antwort += f"   Tags: {', '.join(t['tags'])}\n"
                    antwort += "\n"
                else:
                    antwort += f"{i}. {t['source']} ↔ {t['target']} ({t['relation']})\n"
            return CommandResult(text=antwort, sender="KI", tag="ki", thoughts=thoughts + [f"Auto-Pilot: Graph-Suche '{query}' mit {len(treffer)} Treffern."])
        except Exception as error:
            return CommandResult(text=f"Fehler bei der Graph-Suche: {error}", sender="System", tag="system", thoughts=thoughts + [f"Auto-Pilot: Graph-Suche-Fehler: {error}"])

    if intent.name == "graph_erstellen":
        titel = e.get("titel", cleaned)
        if not titel:
            return CommandResult(text="Bitte gib einen Titel für die neue Kartei an.", sender="System", tag="system", thoughts=thoughts + ["Auto-Pilot: graph_erstellen ohne Titel."])
        try:
            card = create_card(titel)
            return CommandResult(text=f"Kartei '{card.title}' im Graphen gespeichert (Cluster: {card.cluster_id}).", sender="KI", tag="ki", thoughts=thoughts + [f"Auto-Pilot: Graph-Kartei '{titel}' erstellt."], metadata={"card_id": card.id, "cluster": card.cluster_id})
        except Exception as error:
            return CommandResult(text=f"Fehler beim Erstellen der Kartei: {error}", sender="System", tag="system", thoughts=thoughts + [f"Auto-Pilot: graph_erstellen-Fehler: {error}"])

    if intent.name == "graph_linken":
        quelle = e.get("quelle", "")
        ziel = e.get("ziel", "")
        if not quelle or not ziel:
            return CommandResult(text="Bitte gib sowohl Quell- als auch Zielkartei an. Beispiel: 'Verbinde Kartei Python mit Kartei Datenbank'.", sender="System", tag="system", thoughts=thoughts + ["Auto-Pilot: graph_linken ohne Quell/Ziel."])
        try:
            # Suche nach passenden Karten-IDs über Titel
            state = graph_storage.load_graph_state()
            source_card = None
            target_card = None
            for card in state.cards.values():
                if card.title.casefold() == quelle.casefold():
                    source_card = card
                if card.title.casefold() == ziel.casefold():
                    target_card = card
            if not source_card:
                return CommandResult(text=f"Quellkartei '{quelle}' nicht im Graphen gefunden.", sender="System", tag="system", thoughts=thoughts + [f"Auto-Pilot: graph_linken Quelle '{quelle}' nicht gefunden."])
            if not target_card:
                return CommandResult(text=f"Zielkartei '{ziel}' nicht im Graphen gefunden.", sender="System", tag="system", thoughts=thoughts + [f"Auto-Pilot: graph_linken Ziel '{ziel}' nicht gefunden."])
            link = link_cards(source_card.id, target_card.id, "verwandt")
            return CommandResult(text=f"Verbindung erstellt: {source_card.title} ↔ {target_card.title} ({link.relation_type}).", sender="KI", tag="ki", thoughts=thoughts + [f"Auto-Pilot: Graph-Verbindung {source_card.title} → {target_card.title} erstellt."], metadata={"source_id": source_card.id, "target_id": target_card.id, "relation": link.relation_type})
        except Exception as error:
            return CommandResult(text=f"Fehler beim Erstellen der Verbindung: {error}", sender="System", tag="system", thoughts=thoughts + [f"Auto-Pilot: graph_linken-Fehler: {error}"])

    if intent.name == "graph_liste":
        try:
            state = graph_storage.load_graph_state()
            antwort = f"TET-Graph-Status:\n"
            antwort += f"Cluster: {len(state.clusters)}\n"
            antwort += f"Karten (Knoten): {len(state.cards)}\n"
            antwort += f"Verbindungen (Links): {len(state.links)}\n\n"
            if state.clusters:
                antwort += "Cluster:\n"
                for cid, cluster in state.clusters.items():
                    karten = state.cards_in_cluster(cid)
                    antwort += f"  • {cluster.name} ({len(karten)} Kartei)\n"
            if state.cards:
                antwort += "\nLetzte Karten:\n"
                for card in list(state.cards.values())[-5:]:
                    antwort += f"  • {card.title} (Cluster: {card.cluster_id or 'ohne'})\n"
            return CommandResult(text=antwort, sender="KI", tag="ki", thoughts=thoughts + ["Auto-Pilot: Graph-Liste abgerufen."])
        except Exception as error:
            return CommandResult(text=f"Fehler beim Laden des Graphen: {error}", sender="System", tag="system", thoughts=thoughts + [f"Auto-Pilot: graph_liste-Fehler: {error}"])

    if intent.confidence < 0.75:
        return CommandResult(text=f"Ich denke, du möchtest '{intent.name}', bin mir aber nicht sicher genug für automatische Ausführung. Bitte genauer formulieren oder Befehl nutzen.", sender="System", tag="system", thoughts=thoughts + [f"Auto-Pilot: Konfidenz {intent.confidence:.0%} zu niedrig."])
    return None


@dataclass
class CommandResult:
    text: str
    sender: str = "KI"
    tag: str = "ki"
    is_image: bool = False
    image_path: str | None = None
    report: str = ""
    thoughts: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


def load_settings() -> dict[str, Any]:
    """Lädt die aktuellen Einstellungen sicher mit zentraler Priorität."""
    defaults = {
        "auto_tools": True,
        "auto_speak": False,
        "speech_recognition_enabled": False,
        "allow_all_pc_actions": False,
        "auto_memory": True,
    }
    settings = read_settings(APP_SETTINGS_FILE, SETTINGS_FILE)
    defaults.update(settings)
    return defaults


def save_ui_settings(updates: dict[str, Any]) -> None:
    """Speichert ausschließlich bekannte Oberflächeneinstellungen."""
    if not isinstance(updates, dict) or set(updates) - UI_SETTING_KEYS:
        raise ValueError("Unbekannte Einstellungsschlüssel.")
    current: dict[str, Any] = {}
    if APP_SETTINGS_FILE.is_file():
        stored = json.loads(APP_SETTINGS_FILE.read_text(encoding="utf-8"))
        if not isinstance(stored, dict):
            raise ValueError("Die zentrale Einstellungsdatei enthält kein JSON-Objekt.")
        current = stored
    for key, value in updates.items():
        if key in {"auto_tools", "auto_speak", "speech_recognition_enabled", "allow_all_pc_actions"} and not isinstance(value, bool):
            raise ValueError(f"{key} muss ein boolescher Wert sein.")
        if key == "font_size" and (not isinstance(value, int) or not 8 <= value <= 24):
            raise ValueError("font_size muss zwischen 8 und 24 liegen.")
        if key in {"background_color", "accent_color"} and (
            not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value)
        ):
            raise ValueError(f"{key} muss eine Hex-Farbe sein.")
        if key == "theme_mode" and value not in {"dunkel", "hell"}:
            raise ValueError("theme_mode muss 'dunkel' oder 'hell' sein.")
        if key == "sammler_kontakt":
            if not isinstance(value, str):
                raise ValueError("sammler_kontakt muss eine Zeichenkette sein.")
            if value and any(char in value for char in "()\r\n"):
                raise ValueError("sammler_kontakt darf keine Klammern oder Zeilenumbrüche enthalten.")
        if key == "tts_voice" and not isinstance(value, str):
            raise ValueError("tts_voice muss eine Zeichenkette sein.")
        if key == "tts_rate" and (not isinstance(value, int) or not -10 <= value <= 10):
            raise ValueError("tts_rate muss eine Ganzzahl zwischen -10 und 10 sein.")
        current[key] = value

    APP_SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary_file = APP_SETTINGS_FILE.with_name(f".{APP_SETTINGS_FILE.name}.tmp")
    temporary_file.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary_file.replace(APP_SETTINGS_FILE)


def _load_chat_metadata() -> dict[str, dict[str, Any]]:
    metadata_file = CONVERSATIONS_DIR / ".meta.json"
    if not metadata_file.is_file():
        return {}
    try:
        metadata = json.loads(metadata_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return metadata if isinstance(metadata, dict) else {}


def _save_chat_metadata(metadata: dict[str, dict[str, Any]]) -> None:
    CONVERSATIONS_DIR.mkdir(parents=True, exist_ok=True)
    metadata_file = CONVERSATIONS_DIR / ".meta.json"
    temporary_file = CONVERSATIONS_DIR / ".meta.json.tmp"
    temporary_file.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary_file.replace(metadata_file)


def build_automatic_analysis_report(prompt: str) -> str:
    """Erstellt den kombinierten Textanalyse-Report für normale Nachrichten."""
    analysis = analyze_text(prompt)
    summary = summarize_text(prompt)
    language = detect_language(prompt)
    connections = find_connections(prompt)
    answer = learned_answer(prompt)

    lines = [
        f"Analyse: {analysis}",
        f"Zusammenfassung: {summary}",
        f"Sprache: {language}",
        f"Zusammenhang: {connections}",
        "Frageprüfung: " + (format_response(answer) if answer else "Kein geprüftes lokales Wissen gefunden."),
    ]
    aktive_regeln = lernregeln.lade_regeln()
    if aktive_regeln:
        lines.append("Lernregeln: " + "; ".join(str(regel.get("text", "")) for regel in aktive_regeln))
    return "\n".join(lines)


def _mask_memory_text(value: Any) -> str:
    text = str(value or "")
    return re.sub(
        r"(?i)(\b(?:passwort|password|kennwort|api[_ -]?key|token|secret)\b[\"']?\s*[:=]\s*[\"']?)([^\"'\s,}]+)",
        r"\1[maskiert]",
        text,
    )


def _run_torch_candidate_training(
    size: str,
    epochs: int,
    candidate_path: Path,
    stop_event: threading.Event,
    update_progress: Callable[[dict[str, Any]], None],
) -> None:
    update_progress({"candidate": str(candidate_path), "epoch": 0, "epochs": epochs})
    script_path = Path(__file__).resolve().parents[1] / "train_torch.py"
    command = [
        sys.executable,
        "-u",
        str(script_path),
        "--size",
        size,
        "--epochs",
        str(epochs),
        "--output",
        str(candidate_path),
    ]
    process = subprocess.Popen(
        command,
        cwd=Path.cwd(),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    lines: queue.Queue[str | None] = queue.Queue()

    def collect_output() -> None:
        assert process.stdout is not None
        for line in process.stdout:
            lines.put(line.rstrip())
        lines.put(None)

    reader = threading.Thread(target=collect_output, name="TET-Training-Log", daemon=True)
    reader.start()
    log_tail: list[str] = []
    output_closed = False
    while process.poll() is None or not output_closed:
        if stop_event.is_set() and process.poll() is None:
            process.terminate()
        try:
            line = lines.get(timeout=0.1)
        except queue.Empty:
            continue
        if line is None:
            output_closed = True
            continue
        log_tail.append(line)
        log_tail = log_tail[-30:]
        progress: dict[str, Any] = {"log": line, "log_tail": list(log_tail)}
        metric = re.search(r"(\d+)/(\d+)\s*\|\s*Loss:\s*([0-9.]+).*?\|\s*PPL:\s*([0-9.]+)", line)
        if metric:
            progress.update({
                "epoch": int(metric.group(1)),
                "epochs": int(metric.group(2)),
                "loss": float(metric.group(3)),
                "perplexity": float(metric.group(4)),
            })
        update_progress(progress)
    reader.join(timeout=1)
    if stop_event.is_set():
        return
    if process.returncode:
        raise RuntimeError("Training fehlgeschlagen: " + " | ".join(log_tail[-5:]))
    update_progress({"candidate": str(candidate_path), "status": "Kandidat gespeichert"})


def _collect_system_status() -> dict[str, Any]:
    global _CPU_COUNTERS
    cpu_percent = None
    memory = None
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            idle = wintypes.FILETIME()
            kernel = wintypes.FILETIME()
            user = wintypes.FILETIME()
            if ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
                to_int = lambda value: (value.dwHighDateTime << 32) | value.dwLowDateTime
                idle_value = to_int(idle)
                total_value = to_int(kernel) + to_int(user)
                if _CPU_COUNTERS:
                    idle_delta = idle_value - _CPU_COUNTERS[0]
                    total_delta = total_value - _CPU_COUNTERS[1]
                    if total_delta > 0:
                        cpu_percent = max(0.0, min(100.0, 100.0 * (total_delta - idle_delta) / total_delta))
                _CPU_COUNTERS = (idle_value, total_value)

            class MemoryStatus(ctypes.Structure):
                _fields_ = [
                    ("dwLength", wintypes.DWORD),
                    ("dwMemoryLoad", wintypes.DWORD),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            memory_status = MemoryStatus()
            memory_status.dwLength = ctypes.sizeof(MemoryStatus)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory_status)):
                memory = {
                    "percent": int(memory_status.dwMemoryLoad),
                    "total_gib": round(memory_status.ullTotalPhys / (1024 ** 3), 1),
                    "available_gib": round(memory_status.ullAvailPhys / (1024 ** 3), 1),
                }
        except (AttributeError, OSError, TypeError):
            pass

    torch = sys.modules.get("torch")
    gpu = "nicht abgefragt"
    if torch is not None:
        try:
            gpu = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "nicht verfügbar"
        except Exception:
            gpu = "Status nicht verfügbar"

    model_paths = {
        "Zeichen-RNN": user_data_path("modell.json"),
        "Sprachtransformer": user_data_path("engine_modelle", "sprach_transformer.json"),
        "Torch nano": user_data_path("engine_modelle", "tet_nano.pt"),
        "Torch small": user_data_path("engine_modelle", "tet_small.pt"),
        "Torch medium": user_data_path("engine_modelle", "tet_medium.pt"),
    }
    models = {
        name: {"vorhanden": path.is_file(), "bytes": path.stat().st_size if path.is_file() else 0}
        for name, path in model_paths.items()
    }
    return {
        "cpu_percent": cpu_percent,
        "cpu_count": os.cpu_count(),
        "memory": memory,
        "gpu": gpu,
        "models": models,
    }


def _collect_data_files() -> list[dict[str, Any]]:
    project_root = Path.cwd().resolve()
    allowed_extensions = CODE_EXTENSIONS | {".txt", ".md", ".json", ".html", ".css", ".sql"}
    entries = []
    for root in DATA_VIEW_ROOTS:
        root_path = (project_root / root).resolve()
        if root_path.is_file():
            candidates = [root_path]
        elif root_path.is_dir():
            candidates = root_path.rglob("*")
        else:
            continue
        for path in candidates:
            try:
                resolved = path.resolve()
                resolved.relative_to(project_root)
            except (OSError, ValueError):
                continue
            if not resolved.is_file() or resolved.suffix.casefold() not in allowed_extensions:
                continue
            if any(part.startswith(".") for part in resolved.relative_to(project_root).parts):
                continue
            size = resolved.stat().st_size
            if size > 1_048_576:
                continue
            entries.append({"path": resolved.relative_to(project_root).as_posix(), "bytes": size})
            if len(entries) >= 300:
                return entries
    return sorted(entries, key=lambda entry: entry["path"].casefold())


def _search_code_snippets(query: str, top_n: int = 3):
    query_words = re.findall(r"[a-zA-ZäöüÄÖÜß0-9_]+", query.casefold())
    candidates = []
    if CODE_DIR.is_dir():
        for file_path in CODE_DIR.rglob("*"):
            if not file_path.is_file() or file_path.suffix.casefold() not in CODE_EXTENSIONS:
                continue
            try:
                content = file_path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            content_words = set(re.findall(r"[a-zA-ZäöüÄÖÜß0-9_]+", content.casefold()))
            score = sum(3 for word in query_words if word in file_path.name.casefold())
            score += sum(1 for word in query_words if word in content_words)
            if score:
                candidates.append((score, file_path, content[:200].replace("\n", " ")))
    candidates.sort(key=lambda candidate: candidate[0], reverse=True)
    return candidates[:top_n]


def _handle_code_command(sub: str) -> str:
    """Verarbeitet /code Befehle modular."""
    if sub == "status":
        files = [p for p in CODE_DIR.rglob("*") if p.suffix.lower() in CODE_EXTENSIONS] if CODE_DIR.is_dir() else []
        return f"Code-Datenbestand: {len(files)} Quellcode-Dateien in {CODE_DIR}."
    if sub.startswith("suche "):
        term = sub[len("suche "):].strip()
        matches = _search_code_snippets(term, top_n=10)
        if matches:
            return f"Code-Suche: {len(matches)} lokale Treffer für '{term}':\n- " + "\n- ".join(
                path.name for _, path, _ in matches
            )
        return f"Code-Suche: Keine lokalen Treffer für '{term}'."
    if sub.startswith("generiere "):
        query = sub[len("generiere "):].strip()
        if not query:
            return "Verwendung: /code generiere <anforderung>"
        candidates = _search_code_snippets(query)
        if not candidates:
            return "Kein passendes lokales Codebeispiel gefunden. Nutze eine genauere Anforderung oder ergänze code_daten."
        return "\n---\n".join(
            f"Snippet {index} ({path.name}):\n{snippet}"
            for index, (_, path, snippet) in enumerate(candidates[:3], 1)
        )
    return "Code-Befehl verarbeitet: /code status | /code suche <begriff>"


def _handle_engine_command(prompt: str) -> str:
    """Verarbeitet /engine Befehle."""
    parts = prompt.split(maxsplit=2)
    action = parts[1].lower() if len(parts) > 1 else "hilfe"
    if action == "hilfe":
        return "/engine synth [anzahl] | /engine rl [episoden] | /engine train [epochen] | /engine web <url>"
    if action == "synth":
        count = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 10
        if count < 1:
            return "Die Anzahl muss mindestens 1 sein."
        inputs, targets = SyntheticData.arithmetic(count)
        generated = {
            "arithmetic": {"inputs": inputs, "targets": targets},
            "logic": SyntheticData.logic_puzzles(count),
            "grammar": SyntheticData.grammar(count),
        }
        destination = DATA_STORAGE / "synthetische_daten_gui.json"
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(json.dumps(generated, ensure_ascii=False), encoding="utf-8")
        except OSError as error:
            return f"Synthetische Daten konnten nicht gespeichert werden: {error}"
        return f"Engine-Daten erzeugt und gespeichert: {count} Beispiele je Kategorie in {destination}."
    if action == "rl":
        episodes = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 100
        if episodes < 1:
            return "Die Episodenanzahl muss mindestens 1 sein."
        agent = QAgent(seed=7)
        rewards = agent.train(GridWorld(), episodes=episodes)
        return f"RL abgeschlossen: {episodes} Episoden, {len(agent.values)} Q-Werte, letzte Belohnung: {rewards[-1]:.3f}"
    if action == "train":
        epochs = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 10
        if epochs < 1:
            return "Die Epochenanzahl muss mindestens 1 sein."
        inputs, targets = SyntheticData.arithmetic(100)
        model = Sequential(Linear(2, 8, seed=7), Activation("relu"), Linear(8, 1, seed=8))
        curriculum = Curriculum(["leicht", "mittel", "schwer"])
        staged_data = [SyntheticData.arithmetic(25, 7), SyntheticData.arithmetic(50, 8), SyntheticData.arithmetic(100, 9)]
        checkpoint = DATA_STORAGE / "gui_engine_checkpoint.json"
        try:
            pipeline = TrainingPipeline(model, checkpoint, curriculum, staged_data)
            resumed = pipeline.load()
            losses = pipeline.train(inputs, targets, epochs, batch_size=10)
        except Exception as error:
            logger.exception("Engine-Training fehlgeschlagen")
            _protokolliere_fehler_sicher("engine-training", str(error))
            return f"Engine-Training fehlgeschlagen: {error}"
        if not losses:
            return "Engine-Training wurde ohne Trainingsschritte beendet."
        state = "fortgesetzt" if resumed else "gestartet"
        return f"Engine-Training {state}: Epoche {pipeline.epoch}, Verlust {losses[-1]:.6f}, Stufe {curriculum.current}."
    if action == "web":
        if len(parts) < 3:
            return "Verwendung: /engine web <http(s)-URL>"
        url = parts[2].strip()
        try:
            parsed = urlparse(url)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
                return "Nur eine vollständige http(s)-URL ohne Zugangsdaten ist erlaubt."
            text = LiveInput.fetch_web_text(url, timeout=10)
        except Exception as error:
            return f"Webabruf fehlgeschlagen: {error}"
        if not text:
            return "Die Seite enthält keinen lesbaren Text."
        return text[:2000]
    return f"/engine {action} ist noch nicht verfügbar."


def _protokolliere_fehler_sicher(quelle: str, meldung: str) -> None:
    """Fehler für die lokale Fehleranalyse festhalten – ohne Modellgewichte zu verändern."""
    try:
        lernregeln.protokolliere_fehler(quelle, meldung)
    except Exception:
        pass


def _handle_modell_command(cleaned: str, confirm_callback, ctx: dict) -> tuple[str, dict]:
    """Verarbeitet /modell Befehle (M4b): Anzeige, Auswahl, Überschreibung, Installation."""
    teile = cleaned.split(maxsplit=1)
    unterbefehl = teile[1].strip() if len(teile) > 1 else "status"
    argument = unterbefehl.casefold()

    if argument in {"", "status"}:
        auswahl = modell_verwaltung.waehle_modell("standard")
        return modell_verwaltung.status_text(), {
            "modell": auswahl,
            "modell_override": modell_verwaltung.lese_override() or "",
        }
    if argument == "optionen":
        eintraege = modell_verwaltung.inventar()
        optionen = [{"wert": "", "name": "Automatisch (Standard)"}]
        optionen.extend(
            {"wert": eintrag.name.removeprefix("tet_").removesuffix(".pt"), "name": eintrag.name}
            for eintrag in eintraege
            if eintrag.art == "checkpoint" and eintrag.vorhanden
        )
        optionen.extend(
            {"wert": modell_verwaltung.QWEN_ID, "name": eintrag.name}
            for eintrag in eintraege
            if eintrag.art == "qwen" and eintrag.vorhanden
        )
        optionen.extend(
            {"wert": eintrag.name, "name": f"Profil: {eintrag.name.capitalize()}"}
            for eintrag in eintraege
            if eintrag.art == "rolle" and eintrag.vorhanden
        )
        override = modell_verwaltung.lese_override() or ""
        if override and all(option["wert"] != override for option in optionen):
            optionen.append({"wert": override, "name": f"{override} (nicht vorhanden)"})
        return "Modellauswahl geladen.", {"modell_optionen": optionen, "modell_override": override}
    if argument == "liste":
        return modell_verwaltung.inventar_text(), {}
    if argument.startswith("auto "):
        aufgabe = unterbefehl[len("auto "):].strip()
        auswahl = modell_verwaltung.waehle_modell(aufgabe)
        if auswahl["status"] == "gewaehlt":
            text = (
                f"Automatische Auswahl für '{aufgabe}': {auswahl['groesse']} "
                f"({auswahl['pfad']}) über Rolle {auswahl['rolle']}."
            )
        else:
            text = f"Automatische Auswahl für '{aufgabe}': keine – {auswahl['hinweis']}"
        return text, {"modell": auswahl}
    if argument.startswith("setzen "):
        wert = unterbefehl[len("setzen "):].strip()
        try:
            modell_verwaltung.schreibe_override(wert)
        except ValueError as error:
            return str(error), {}
        auswahl = modell_verwaltung.waehle_modell("standard")
        groesse = auswahl.get("groesse") or "kein Checkpoint"
        return f"Manuelle Überschreibung: {wert}. Aktive Wahl: {groesse}.", {"modell": auswahl}
    if argument in {"zurücksetzen", "zuruecksetzen", "reset", "entfernen", "löschen", "loeschen"}:
        modell_verwaltung.schreibe_override(None)
        auswahl = modell_verwaltung.waehle_modell("standard")
        groesse = auswahl.get("groesse") or "kein Checkpoint"
        return f"Überschreibung entfernt. Wieder automatische Auswahl: {groesse}.", {"modell": auswahl}
    if argument.startswith("laden "):
        teile_laden = unterbefehl[len("laden "):].split()
        quelldatei = teile_laden[0]
        zielname = teile_laden[1] if len(teile_laden) > 1 else None
        erlaubt, fehler = GLOBAL_SECURITY.confirm_action(
            "modell laden",
            f"TET Modell '{quelldatei}' nach engine_modelle installieren",
            confirm_callback=confirm_callback,
            source=ctx.get("source", "ui"),
        )
        if not erlaubt:
            return fehler or "Modell-Installation nicht bestätigt; nichts verändert.", {}
        return modell_verwaltung.installiere_modell(quelldatei, zielname), {}
    return (
        "Verwendung: /modell [status|liste|auto <aufgabe>|setzen <größe|rolle>|"
        "zurücksetzen|laden <pfad> [name]]",
        {},
    )


def _handle_regel_command(cleaned: str) -> str:
    """Verarbeitet /regel Befehle (M4): dynamische Lernregeln lokal verwalten."""
    argument = cleaned[len("/regel"):].strip()
    argument_cf = argument.casefold()
    if argument_cf in {"", "liste", "list", "zeigen"}:
        return lernregeln.regeln_als_text()
    for prefix in ("hinzufügen ", "hinzufuegen ", "neu ", "add "):
        if argument_cf.startswith(prefix):
            try:
                eintrag = lernregeln.lerne_regel(argument[len(prefix):].strip())
            except ValueError as error:
                return str(error)
            return f"Lernregel gespeichert: {eintrag['id']} – {eintrag['text']}"
    for prefix in ("entfernen ", "löschen ", "loeschen ", "remove "):
        if argument_cf.startswith(prefix):
            regel_id = argument[len(prefix):].strip()
            entfernt = lernregeln.entferne_regel(regel_id)
            if entfernt is None:
                return f"Keine Lernregel mit ID '{regel_id}' gefunden."
            return f"Lernregel entfernt: {entfernt['id']} – {entfernt['text']}"
    return "Verwendung: /regel [liste|hinzufügen <text>|entfernen <id>]"


def _handle_lernen_command(cleaned: str) -> str:
    """Verwaltet den kontrollierten Lernzyklus ohne automatische Gewichtsänderung."""
    argument = cleaned[len("/lernen"):].strip()
    lower_argument = argument.casefold()
    if lower_argument in {"", "status", "analyse"}:
        return lernzyklus.bericht_text()
    if lower_argument in {"pruefen", "prüfen", "liste"}:
        return lernzyklus.pruefuebersicht_text()
    if lower_argument in {"export-pruefen", "export-prüfen", "validieren"}:
        return lernzyklus.pruefbericht_export_text()
    if lower_argument.startswith("beispiel "):
        inhalt = argument[len("beispiel "):].strip()
        if "=>" not in inhalt:
            return "Verwendung: /lernen beispiel <fehler> => <korrektur>"
        fehler, korrektur = inhalt.split("=>", 1)
        try:
            eintrag = lernzyklus.speichere_korrektur(fehler, korrektur)
        except ValueError as error:
            return str(error)
        return f"Korrekturbeispiel {eintrag['id']} gespeichert und zur Prüfung vorgemerkt. Es wurde nichts trainiert."
    if lower_argument.startswith("freigeben "):
        beispiel_id = argument[len("freigeben "):].strip()
        try:
            eintrag = lernzyklus.pruefe_beispiel(beispiel_id, freigeben=True)
        except ValueError as error:
            return str(error)
        return f"Korrekturbeispiel {eintrag['id']} wurde freigegeben. Modell und Trainingskorpus blieben unverändert."
    if lower_argument.startswith("ablehnen "):
        inhalt = argument[len("ablehnen "):].strip()
        teile = inhalt.split(maxsplit=1)
        if not teile:
            return "Verwendung: /lernen ablehnen <id> [grund]"
        grund = teile[1] if len(teile) > 1 else ""
        try:
            eintrag = lernzyklus.pruefe_beispiel(teile[0], freigeben=False, grund=grund)
        except ValueError as error:
            return str(error)
        return f"Korrekturbeispiel {eintrag['id']} wurde abgelehnt. Modell und Trainingskorpus blieben unverändert."
    if lower_argument == "export":
        try:
            ergebnis = lernzyklus.exportiere_freigegebene()
        except ValueError as error:
            return str(error)
        return (
            f"{ergebnis['anzahl']} freigegebene Korrekturbeispiele wurden nach {ergebnis['datei']} exportiert. "
            "Die Datei ist nur eine getrennte Kandidatensammlung; es wurde nicht trainiert."
        )
    if lower_argument == "export-zum-training":
        try:
            ergebnis = lernzyklus.exportiere_freigegebene()
        except ValueError as error:
            return str(error)
        if ergebnis['anzahl'] == 0:
            return "Keine freigegebenen Korrekturbeispiele zum Training. Bitte /lernen pruefen + freigeben."
        return (
            f"{ergebnis['anzahl']} freigegebene Korrekturbeispiele sind bereit für das Training. "
            f"Exportdatei: {ergebnis['datei']}. "
            "Trenne diesen Kandidatensatz bewusst vom laufenden Training."
        )
    return (
        "Verwendung: /lernen [status|analyse|pruefen|beispiel <fehler> => <korrektur>|"
        "freigeben <id>|ablehnen <id> [grund]|export|export-pruefen|export-zum-training]"
    )


def _handle_bewertung_command(cleaned: str, messages: list) -> str:
    """Verarbeitet /bewertung Befehle (M4): Feedback und Fehleranalyse ohne Gewichtsänderung."""
    argument = cleaned[len("/bewertung"):].strip().casefold()
    if argument in {"", "status"}:
        return lernregeln.feedback_status_text()
    if argument in {"gut", "schlecht"}:
        letzte = next(
            (
                str(nachricht.get("text", ""))
                for nachricht in reversed(messages)
                if str(nachricht.get("rolle", "")).casefold() == "ki"
            ),
            "",
        )
        eintrag = lernregeln.protokolliere_feedback(argument, letzte)
        ausschnitt = eintrag["ausschnitt"][:80] or "(keine Nachricht vorhanden)"
        return f"Bewertung gespeichert: {argument}. Letzte KI-Antwort: {ausschnitt}"
    return "Verwendung: /bewertung [gut|schlecht|status]"


def handle_command(
    prompt: str,
    context: dict[str, Any] | None = None,
    on_thought: Callable[[str], None] | None = None,
    confirm_callback: Callable[[str, str], bool] | None = None,
) -> CommandResult:
    """Hauptschnittstelle von TET.
    
    Nimmt den Benutzereingabetext entgegen, führt Denkschritte aus,
    überprüft Sicherheitsregeln und gibt ein strukturiertes CommandResult zurück.
    """
    ctx = context or {}
    messages = ctx.get("messages", [])
    settings = load_settings()
    settings.update(ctx.get("settings", {}))

    thoughts: list[str] = []

    def think(step: str):
        thoughts.append(step)
        if on_thought:
            try:
                on_thought(step)
            except Exception:
                pass

    think("Eingabe erfassen & analysieren...")
    cleaned = prompt.strip()
    lower_prompt = cleaned.casefold()

    if not cleaned:
        return CommandResult(text="Bitte gib einen Text oder Befehl ein.", sender="System", tag="system", thoughts=thoughts)

    # Automatisches Langzeitgedächtnis (M4): nur für normale Nachrichten.
    # Geheimnisse werden in gedaechtnis.lerne_aus_nachricht vor der Aufnahme ausgeschlossen.
    if not cleaned.startswith("/") and settings.get("auto_memory", True):
        try:
            from gedaechtnis import lerne_aus_nachricht
            gelernt = lerne_aus_nachricht(cleaned)
        except Exception:
            gelernt = []
        if gelernt:
            think("Lokales Langzeitgedächtnis: " + "; ".join(gelernt))

    # AUTO-PILOT: Kein /-Befehl, aber erkanntes Intent -> automatische Ausführung
    auto_result = _try_auto_pilot(cleaned, thoughts, confirm_callback)
    if auto_result is not None:
        return auto_result

    if lower_prompt == "/einstellungen speichern":
        try:
            save_ui_settings(ctx.get("settings_updates", {}))
        except (OSError, ValueError) as error:
            return CommandResult(text=f"Einstellungen konnten nicht gespeichert werden: {error}", sender="System", tag="system", thoughts=thoughts)
        return CommandResult(text="Oberflächeneinstellungen gespeichert.", sender="System", tag="system", thoughts=thoughts)

    if lower_prompt in {"/status", "/status dashboard"}:
        tasks = list(ctx.get("tasks", []))
        tasks.extend(
            {
                "id": task.id,
                "name": task.name,
                "status": task.status.value,
                "progress": task.progress,
                "error": task.error,
            }
            for task in GLOBAL_TASK_MANAGER.list_tasks()
        )
        status = _collect_system_status()
        status["tasks"] = tasks
        return CommandResult(
            text="Lokaler Systemstatus erfasst.",
            sender="System",
            tag="system",
            thoughts=thoughts,
            metadata=status,
        )

    if lower_prompt in {"/dateien", "/dateien liste"}:
        entries = _collect_data_files()
        return CommandResult(
            text=f"{len(entries)} freigegebene lokale Dateien.",
            sender="System",
            tag="system",
            thoughts=thoughts,
            metadata={"files": entries},
        )
    if lower_prompt.startswith("/dateien lesen "):
        arguments = cleaned[len("/dateien lesen "):].strip()
        path_parts = arguments.rsplit(maxsplit=1)
        offset = 0
        if len(path_parts) == 2 and path_parts[1].isdigit():
            arguments, offset_text = path_parts
            offset = int(offset_text)
        relative_path = arguments
        requested = Path(relative_path)
        if requested.is_absolute():
            return CommandResult(text="Nur projektinterne relative Pfade sind zugelassen.", sender="System", tag="system", thoughts=thoughts)
        project_root = Path.cwd().resolve()
        try:
            target = (project_root / requested).resolve(strict=True)
            target.relative_to(project_root)
        except (OSError, ValueError):
            return CommandResult(text="Datei nicht gefunden oder außerhalb des Projektordners.", sender="System", tag="system", thoughts=thoughts)
        allowed = False
        for root in DATA_VIEW_ROOTS:
            allowed_root = (project_root / root).resolve()
            if target == allowed_root or (allowed_root.is_dir() and target.is_relative_to(allowed_root)):
                allowed = True
                break
        if not allowed or target.suffix.casefold() not in (CODE_EXTENSIONS | {".txt", ".md", ".json", ".html", ".css", ".sql"}):
            return CommandResult(text="Dieser Dateityp oder Pfad ist nicht für die Ansicht freigegeben.", sender="System", tag="system", thoughts=thoughts)
        try:
            if target.stat().st_size > 1_048_576:
                return CommandResult(text="Datei ist für die Vorschau zu groß (Limit: 1 MiB).", sender="System", tag="system", thoughts=thoughts)
            content = target.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            return CommandResult(text=f"Datei konnte nicht gelesen werden: {error}", sender="System", tag="system", thoughts=thoughts)
        content = _mask_memory_text(content)
        total_chars = len(content)
        page_size = 10_000
        offset = min(max(0, offset), total_chars)
        page = content[offset:offset + page_size]
        next_offset = offset + page_size if offset + page_size < total_chars else None
        return CommandResult(
            text=page,
            sender="System",
            tag="system",
            thoughts=thoughts,
            metadata={
                "path": target.relative_to(project_root).as_posix(),
                "content": page,
                "offset": offset,
                "next_offset": next_offset,
                "total_chars": total_chars,
            },
        )

    if lower_prompt == "/daten" or lower_prompt.startswith("/daten "):
        from core import daten_befehle
        ergebnis = daten_befehle.ausfuehren(cleaned, thoughts, confirm_callback, ctx)
        return CommandResult(
            text=ergebnis["text"],
            sender="System",
            tag="system",
            thoughts=ergebnis.get("thoughts", thoughts),
            metadata=ergebnis.get("metadata", {}),
        )

    if lower_prompt == "/training status":
        tasks = [
            {
                "id": task.id,
                "name": task.name,
                "status": task.status.value,
                "progress": task.progress,
                "error": task.error,
            }
            for task in GLOBAL_TASK_MANAGER.list_tasks()
            if task.id.startswith("torch_")
        ]
        return CommandResult(
            text=f"{len([task for task in tasks if task['status'] == TaskStatus.RUNNING.value])} Trainingsjobs laufen.",
            sender="System",
            tag="system",
            thoughts=thoughts,
            metadata={"tasks": tasks},
        )
    if lower_prompt == "/sammler status" or lower_prompt == "/collect status":
        tasks = [
            {
                "id": task.id,
                "name": task.name,
                "status": task.status.value,
                "progress": task.progress,
                "error": task.error,
            }
            for task in GLOBAL_TASK_MANAGER.list_tasks()
            if task.id.startswith("sammler_")
        ]
        laufend = [task for task in tasks if task["status"] == TaskStatus.RUNNING.value]
        return CommandResult(
            text=f"{len(laufend)} Sammelläufe aktiv. Quellen in config/sources.json: {len(load_configured_sources())}.",
            sender="System",
            tag="system",
            thoughts=thoughts,
            metadata={"tasks": tasks},
        )
    if lower_prompt.startswith("/sammler starten") or lower_prompt.startswith("/collect starten"):
        rest = cleaned.split(maxsplit=2)
        quellen_ids: list[str] | None = None
        if len(rest) > 2:
            roh = rest[2].strip()
            if roh and roh != "alle":
                quellen_ids = [teil.strip() for teil in roh.split(",") if teil.strip()]
        from sammler.pipeline import run_collection_cycle

        task_id = f"sammler_{time.time_ns()}"

        def run_sammler(stop_event, update_progress):
            ergebnis = run_collection_cycle(
                stop_event=stop_event,
                update_progress=update_progress,
                source_ids=quellen_ids,
            )
            update_progress({
                "nachricht": f"Sammellauf beendet: {ergebnis.get('status', 'unbekannt')}",
                "ergebnis": ergebnis,
            })
            return ergebnis

        GLOBAL_TASK_MANAGER.register_task(task_id, "TET Datensammlung", run_sammler)
        if not GLOBAL_TASK_MANAGER.start_task(task_id):
            return CommandResult(text="Der Sammellauf konnte nicht gestartet werden.", sender="System", tag="system", thoughts=thoughts)
        return CommandResult(
            text="Sammellauf gestartet. Fortschritt siehst du unter /sammler status.",
            sender="System",
            tag="system",
            thoughts=thoughts,
            metadata={"task_id": task_id},
        )
    if lower_prompt.startswith("/sammler stoppen "):
        task_id = cleaned.split(maxsplit=2)[2]
        if GLOBAL_TASK_MANAGER.stop_task(task_id, timeout=10.0):
            return CommandResult(text="Sammellauf gestoppt.", sender="System", tag="system", thoughts=thoughts)
        return CommandResult(text="Sammellauf nicht gefunden.", sender="System", tag="system", thoughts=thoughts)
    if lower_prompt.startswith("/training stoppen "):
        task_id = cleaned.split(maxsplit=2)[2]
        allowed, error = GLOBAL_SECURITY.confirm_action(
            "prozess beenden",
            f"TET Trainingsjob {task_id}",
            confirm_callback=confirm_callback,
            source=ctx.get("source", "ui"),
        )
        if not allowed:
            return CommandResult(text=error or "Training wurde nicht gestoppt.", sender="System", tag="system", thoughts=thoughts)
        stopped = GLOBAL_TASK_MANAGER.stop_task(task_id, timeout=10.0)
        text = "Training gestoppt." if stopped else "Training konnte nicht rechtzeitig gestoppt werden."
        return CommandResult(text=text, sender="System", tag="system", thoughts=thoughts)
    if lower_prompt.startswith("/training starten "):
        parts = cleaned.split()
        if len(parts) != 4 or parts[2] not in {"nano", "small", "medium", "large"} or not parts[3].isdigit():
            return CommandResult(text="Verwendung: /training starten <nano|small|medium|large> <epochen>", sender="System", tag="system", thoughts=thoughts)
        size, epochs = parts[2], int(parts[3])
        if not 1 <= epochs <= 100:
            return CommandResult(text="Die Epochenzahl muss zwischen 1 und 100 liegen.", sender="System", tag="system", thoughts=thoughts)
        try:
            from train_torch import resolve_training_paths

            output = user_data_path("engine_modelle", "candidates", f"tet_{size}_{time.time_ns()}.pt")
            _, candidate_path = resolve_training_paths(size=size, output=output)
            task_id = f"torch_{time.time_ns()}"

            def run_training(stop_event, update_progress):
                _run_torch_candidate_training(size, epochs, candidate_path, stop_event, update_progress)

            GLOBAL_TASK_MANAGER.register_task(task_id, f"TET {size} Kandidatentraining", run_training)
            if not GLOBAL_TASK_MANAGER.start_task(task_id):
                return CommandResult(text="Der Trainingsjob konnte nicht gestartet werden.", sender="System", tag="system", thoughts=thoughts)
        except Exception as error:
            return CommandResult(text=f"Training konnte nicht gestartet werden: {error}", sender="System", tag="system", thoughts=thoughts)
        return CommandResult(
            text=f"Kandidatentraining gestartet: {size}, {epochs} Epochen.",
            sender="System",
            tag="system",
            thoughts=thoughts,
            metadata={"task_id": task_id, "candidate_path": str(candidate_path)},
        )

    if lower_prompt.startswith("/frage "):
        frage_text = cleaned[len("/frage "):].strip()
        if not frage_text:
            return CommandResult(text="Bitte gib eine Frage nach /frage ein.", sender="System", tag="system", thoughts=thoughts)
        return CommandResult(text=_frage_mit_model(frage_text, thoughts), sender="KI", tag="ki", thoughts=thoughts)

    # TET Second Brain – Graph-Suche & -Bearbeitung
    if lower_prompt.startswith("/graph "):
        arg_parts = cleaned[len("/graph "):].strip().split(" ", 1)
        command = arg_parts[0].lower()
        argument = arg_parts[1].strip() if len(arg_parts) > 1 else ""

        if command in {"suche", "suche ", ":", "search"}:
            query = argument
            if not query:
                return CommandResult(text="Bitte gib eine Suchanfrage nach /graph suche <frage> ein.", sender="System", tag="system", thoughts=thoughts)
            try:
                treffer = search_graph(query, limit=10)
                if not treffer:
                    return CommandResult(
                        text="Im TET-Graphen kein Treffer für diese Anfrage gefunden.",
                        sender="System", tag="system", thoughts=thoughts,
                        metadata={"query": query, "hits": 0}
                    )
                antwort = f"Gefundene {len(treffer)} Treffer im TET-Graphen:\\n\\n"
                for i, t in enumerate(treffer, 1):
                    if t["type"] == "card":
                        antwort += f"{i}. {t['title']}\\n"
                        if t['body']:
                            antwort += f"   {t['body'][:200]}...\\n"
                        antwort += f"   → Cluster: {t['cluster']}"
                        if t['tags']:
                            antwort += f"   Tags: {', '.join(t['tags'])}"
                        antwort += "\\n\\n"
                    else:
                        antwort += f"{i}. {t['source']} ↔ {t['target']} ({t['relation']})\\n"
                return CommandResult(
                    text=antwort,
                    sender="KI", tag="ki", thoughts=thoughts,
                    metadata={"query": query, "hits": len(treffer)}
                )
            except Exception as error:
                return CommandResult(text=f"Fehler bei der Graph-Suche: {error}", sender="System", tag="system", thoughts=thoughts)

        if command in {"erstell", "erstelle", "neu", "hinzufuege", "hinzufugen"}:
            if not argument:
                return CommandResult(text="Verwendung: /graph erstelle <titel> [inhalt]", sender="System", tag="system", thoughts=thoughts)
            parts = argument.split(" ", 1)
            titel = parts[0]
            inhalt = parts[1] if len(parts) > 1 else ""
            try:
                card = create_card(titel, inhalt)
                return CommandResult(
                    text=f"Kartei '{card.title}' im Graphen gespeichert (Cluster: {card.cluster_id})",
                    sender="KI", tag="ki", thoughts=thoughts,
                    metadata={"card_id": card.id, "cluster": card.cluster_id}
                )
            except Exception as error:
                return CommandResult(text=f"Fehler beim Erstellen der Kartei: {error}", sender="System", tag="system", thoughts=thoughts)

        if command == "linken":
            parts = argument.split()
            if len(parts) < 2:
                return CommandResult(text="Verwendung: /graph linken <quell_karte> <ziel_karte> [typ]", sender="System", tag="system", thoughts=thoughts)
            source_id = parts[0]
            target_id = parts[1]
            relation_type = parts[2] if len(parts) > 2 else "verwandt"
            try:
                link = link_cards(source_id, target_id, relation_type)
                return CommandResult(
                    text=f"Verbindung erstellt: {link.source_id[:8]} ↔ {link.target_id[:8]} ({link.relation_type})",
                    sender="KI", tag="ki", thoughts=thoughts,
                    metadata={"source_id": source_id, "target_id": target_id, "relation": relation_type}
                )
            except Exception as error:
                return CommandResult(text=f"Fehler beim Erstellen der Verbindung: {error}", sender="System", tag="system", thoughts=thoughts)

    if lower_prompt.startswith("/rea"):
        parts = cleaned.split()
        if len(parts) < 2:
            return CommandResult(text="Verwendung: /rea <kommando> [argumente...]", sender="System", tag="system", thoughts=thoughts)
        rea_args = parts[1:]
        task_id = f"rea_{int(time.time_ns())}"
        try:
            if rea_tool.is_installed():
                if not rea_tool.is_built():
                    return CommandResult(text=rea_tool.build_hint(), sender="System", tag="system", thoughts=thoughts)
                def run_rea_wrapper(stop_event, update_progress):
                    rea_tool.run_rea(rea_args, stop_event=stop_event, update_progress=update_progress)

                GLOBAL_TASK_MANAGER.register_task(task_id, f"REA {rea_args[0]}", run_rea_wrapper)
                if not GLOBAL_TASK_MANAGER.start_task(task_id):
                    return CommandResult(text="REA-Task konnte nicht gestartet werden.", sender="System", tag="system", thoughts=thoughts)
                return CommandResult(text=f"REA gestartet: {' '.join(rea_args)} (ID: {task_id})", sender="System", tag="system", thoughts=thoughts)
            else:
                return CommandResult(text=f"REA-Script fehlt: {rea_tool.get_rea_bin()}", sender="System", tag="system", thoughts=thoughts)
        except Exception as error:
            return CommandResult(text=f"REA nicht startbar: {error}", sender="System", tag="system", thoughts=thoughts)

    if lower_prompt.startswith("/gedaechtnis"):
        import gedaechtnis

        if lower_prompt in {"/gedaechtnis", "/gedaechtnis liste"}:
            data = gedaechtnis.lade_gedaechtnis()
            facts = [
                {
                    "index": index,
                    "kategorie": str(item.get("kategorie", "allg")) if isinstance(item, dict) else "allg",
                    "text": _mask_memory_text(item.get("fakt", item.get("text", "")) if isinstance(item, dict) else item),
                    "zeit": str(item.get("zeit", "")) if isinstance(item, dict) else "",
                }
                for index, item in enumerate(data.get("fakten", []))
            ]
            notes = [
                {
                    "index": index,
                    "text": _mask_memory_text(item.get("text", "") if isinstance(item, dict) else item),
                    "zeit": str(item.get("zeit", "")) if isinstance(item, dict) else "",
                }
                for index, item in enumerate(data.get("notizen", []))
            ]
            profile = {
                key: [_mask_memory_text(value) for value in values]
                if isinstance(values, list)
                else _mask_memory_text(values)
                if isinstance(values, str)
                else values
                for key, values in data.get("profil", {}).items()
            }
            return CommandResult(
                text=f"Lokales Gedächtnis: {len(facts)} Fakten, {len(notes)} Notizen.",
                sender="System",
                tag="system",
                thoughts=thoughts,
                metadata={"profile": profile, "facts": facts, "notes": notes},
            )
        if lower_prompt == "/gedaechtnis undo":
            _, message = MEMORY_UNDO_SECURITY.execute_undo()
            return CommandResult(text=message, sender="System", tag="system", thoughts=thoughts)
        if lower_prompt == "/gedaechtnis zurücksetzen":
            allowed, error = GLOBAL_SECURITY.confirm_action(
                "löschen",
                "gesamtes lokales Gedächtnis",
                confirm_callback=confirm_callback,
                source=ctx.get("source", "ui"),
            )
            if not allowed:
                return CommandResult(text=error or "Gedächtnis-Reset wurde abgelehnt.", sender="System", tag="system", thoughts=thoughts)
            previous = gedaechtnis.lade_gedaechtnis()
            previous = json.loads(json.dumps(previous, ensure_ascii=False))
            try:
                gedaechtnis.speichere_gedaechtnis(gedaechtnis.standard_gedaechtnis())
            except OSError as error:
                return CommandResult(text=f"Gedächtnis konnte nicht zurückgesetzt werden: {error}", sender="System", tag="system", thoughts=thoughts)

            def restore_reset_memory() -> bool:
                gedaechtnis.speichere_gedaechtnis(previous)
                return True

            MEMORY_UNDO_SECURITY.record_undo("Gedächtnis zurückgesetzt", restore_reset_memory)
            return CommandResult(text="Gedächtnis zurückgesetzt.", sender="System", tag="system", thoughts=thoughts)

        parts = cleaned.split(maxsplit=4)
        if len(parts) >= 4 and parts[1] in {"fakt", "notiz"}:
            kind, operation = parts[1], parts[2]
            data = gedaechtnis.lade_gedaechtnis()
            collection_key = "fakten" if kind == "fakt" else "notizen"
            collection = data.get(collection_key, [])
            if operation == "bearbeiten" and len(parts) == 5:
                index_text, new_text = parts[3], parts[4].strip()
            elif operation == "löschen" and len(parts) == 4:
                index_text, new_text = parts[3], None
            else:
                return CommandResult(text="Verwendung: /gedaechtnis <fakt|notiz> <bearbeiten|löschen> <index> [text]", sender="System", tag="system", thoughts=thoughts)
            if not index_text.isdigit() or int(index_text) >= len(collection):
                return CommandResult(text="Dieser Gedächtniseintrag wurde nicht gefunden.", sender="System", tag="system", thoughts=thoughts)
            index = int(index_text)
            if new_text is not None and not new_text:
                return CommandResult(text="Der neue Text darf nicht leer sein.", sender="System", tag="system", thoughts=thoughts)
            allowed, error = GLOBAL_SECURITY.confirm_action(
                "löschen" if new_text is None else "bearbeiten",
                f"Gedächtnis {kind} {index}",
                confirm_callback=confirm_callback,
                source=ctx.get("source", "ui"),
            )
            if not allowed:
                return CommandResult(text=error or "Gedächtnisänderung wurde abgelehnt.", sender="System", tag="system", thoughts=thoughts)
            previous = json.loads(json.dumps(data, ensure_ascii=False))
            if new_text is None:
                collection.pop(index)
            elif kind == "fakt":
                item = collection[index]
                if isinstance(item, dict):
                    item["fakt"] = new_text
                else:
                    collection[index] = {"kategorie": "allg", "fakt": new_text, "zeit": ""}
            else:
                item = collection[index]
                if isinstance(item, dict):
                    item["text"] = new_text
                else:
                    collection[index] = {"text": new_text, "zeit": ""}
            try:
                gedaechtnis.speichere_gedaechtnis(data)
            except OSError as error:
                return CommandResult(text=f"Gedächtnis konnte nicht gespeichert werden: {error}", sender="System", tag="system", thoughts=thoughts)

            def restore_memory() -> bool:
                gedaechtnis.speichere_gedaechtnis(previous)
                return True

            MEMORY_UNDO_SECURITY.record_undo(f"Gedächtnis {kind} {index} geändert", restore_memory)
            action_text = "gelöscht" if new_text is None else "aktualisiert"
            return CommandResult(text=f"Gedächtniseintrag {action_text}.", sender="System", tag="system", thoughts=thoughts)
        return CommandResult(text="Verwendung: /gedaechtnis liste | /gedaechtnis fakt|notiz bearbeiten|löschen ... | /gedaechtnis undo", sender="System", tag="system", thoughts=thoughts)

    # Automatische Textanalyse vorberechnen, falls gewünscht
    run_automatic = bool(settings.get("auto_tools", True))
    is_command = lower_prompt.startswith(("/", "suche ", "such nach ", "google ", "öffne ", "oeffne ", "starte "))
    report = ""
    if run_automatic and not is_command:
        think("Automatische Textauswertung durchführen...")
        try:
            report = build_automatic_analysis_report(prompt)
        except Exception as exc:
            logger.warning("Automatischer Report fehlgeschlagen: %s", exc)

    if lower_prompt == "/bild vorschau":
        image_path = ctx.get("image_path")
        try:
            target = Path(image_path).resolve()
            target.relative_to(IMAGE_DIR.resolve())
        except (OSError, ValueError, TypeError):
            return CommandResult(text="Das Bild liegt nicht im freigegebenen Bilderordner.", sender="System", tag="system", thoughts=thoughts)
        if target.suffix.casefold() != ".svg" or not target.is_file() or target.stat().st_size > 1_048_576:
            return CommandResult(text="Nur lokale SVG-Bilder bis 1 MiB können angezeigt werden.", sender="System", tag="system", thoughts=thoughts)
        try:
            svg = target.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            return CommandResult(text=f"Bildvorschau fehlgeschlagen: {error}", sender="System", tag="system", thoughts=thoughts)
        return CommandResult(
            text="Lokale Bildvorschau bereit.",
            sender="System",
            tag="system",
            thoughts=thoughts,
            metadata={"svg": svg},
        )

    if lower_prompt in {"/bild öffnen", "/bild oeffnen"}:
        image_path = ctx.get("image_path")
        if not image_path:
            return CommandResult(text="In dieser Sitzung wurde noch kein Bild erstellt.", sender="System", tag="system", thoughts=thoughts)
        try:
            target = Path(image_path).resolve()
            target.relative_to(IMAGE_DIR.resolve())
        except (OSError, ValueError, TypeError):
            return CommandResult(text="Das Bild liegt nicht im freigegebenen Bilderordner.", sender="System", tag="system", thoughts=thoughts)
        if sys.platform != "win32":
            return CommandResult(text="Bilder können auf diesem System nicht extern geöffnet werden.", sender="System", tag="system", thoughts=thoughts)
        try:
            opened = open_image(target)
        except OSError as error:
            return CommandResult(text=f"Bild konnte nicht geöffnet werden: {error}", sender="System", tag="system", thoughts=thoughts)
        text = "Bild im Standardprogramm geöffnet." if opened else "Die Bilddatei wurde nicht gefunden."
        return CommandResult(text=text, sender="System", tag="system", thoughts=thoughts)

    # 1. Bild-Befehle
    image_prompt = next((prompt[len(p):].strip() for p in IMAGE_COMMAND_PREFIXES if lower_prompt.startswith(p)), None)
    if image_prompt:
        think(f"Vektorgrafik generieren für: '{image_prompt}'...")
        try:
            res = create_image(image_prompt)
            image_path = None
            if "erstellt: " in res:
                image_path = res.split("erstellt: ", 1)[1].strip()
            think("Bild erfolgreich generiert.")
            return CommandResult(
                text=res,
                sender="KI",
                tag="ki",
                is_image=True,
                image_path=image_path,
                thoughts=thoughts,
                report=report,
            )
        except OSError as err:
            return CommandResult(
                text=f"Bild konnte nicht gespeichert werden: {err}",
                sender="KI",
                tag="ki",
                thoughts=thoughts,
            )

    # 2. Code-Befehle
    if lower_prompt.startswith("/code "):
        think("Code-Befehl verarbeiten...")
        sub = prompt[len("/code "):].strip()
        text = _handle_code_command(sub)
        return CommandResult(text=text, sender="KI", tag="code", thoughts=thoughts, report=report)

    # 3. Engine-Befehle
    if lower_prompt.startswith(("/engine", "engine")):
        think("Engine-Subsystem abfragen...")
        text = _handle_engine_command(prompt)
        return CommandResult(text=text, sender="Engine", tag="system", thoughts=thoughts, report=report)

    if lower_prompt in {"/sprache stoppen", "/sprich stop", "/vorlesen stop", "/sprich stoppen", "/vorlesen stoppen", "/stoppe sprache"}:
        stoppe_sprache()
        return CommandResult(text="Sprachausgabe abgebrochen.", sender="System", tag="system", thoughts=thoughts + ["Sprachausgabe gestoppt."])

    if lower_prompt in {"/stimmen", "/stimmen liste", "/sprache stimmen"}:
        stimmen = ermittle_verfuegbare_stimmen()
        if not stimmen:
            return CommandResult(text="Keine lokalen Windows-SAPI-Stimmen gefunden oder Plattform nicht unterstützt.", sender="System", tag="system", thoughts=thoughts)
        zeilen = ["Verfügbare lokale Stimmen (Windows SAPI):"]
        for idx, st in enumerate(stimmen, 1):
            zeilen.append(f"{idx}. {st['name']} ({st['kultur']}, {st['geschlecht']})")
        return CommandResult(text="\n".join(zeilen), sender="System", tag="system", metadata={"stimmen": stimmen}, thoughts=thoughts)

    if lower_prompt == "/sprich" or lower_prompt.startswith("/sprich "):
        speech_text = cleaned[len("/sprich"):].strip()
        if not speech_text:
            speech_text = next(
                (message.get("text", "") for message in reversed(messages)
                 if message.get("rolle", "").casefold() in {"ki", "pc"}),
                "",
            )
        if not speech_text:
            return CommandResult(text="Es gibt noch keine Nachricht zum Vorlesen.", sender="KI", tag="ki", thoughts=thoughts)
        if sys.platform != "win32":
            return CommandResult(text="Sprachausgabe ist auf diesem System noch nicht verfügbar.", sender="KI", tag="ki", thoughts=thoughts)
        try:
            tts_voice = settings.get("tts_voice")
            tts_rate = int(settings.get("tts_rate", 0))
            if tts_voice or tts_rate:
                vorlesen(speech_text, asynchron=True, stimme=tts_voice, rate=tts_rate)
            else:
                vorlesen(speech_text, asynchron=True)
            return CommandResult(text="Lokale Sprachausgabe gestartet.", sender="KI", tag="ki", thoughts=thoughts)
        except Exception as error:
            _protokolliere_fehler_sicher("sprachausgabe", str(error))
            return CommandResult(text=f"Sprachausgabe fehlgeschlagen: {error}", sender="KI", tag="ki", thoughts=thoughts)


    # 4. Transformer-Befehle
    if lower_prompt.startswith(("/transformer", "/sprachtransformer")):
        think("Sprachtransformer aktivieren...")
        prefix = "/sprachtransformer" if lower_prompt.startswith("/sprachtransformer") else "/transformer"
        sub_text = prompt[len(prefix):].lstrip(": ").strip()
        if not sub_text:
            text = "Bitte gib einen Text für den Sprachtransformer an, z. B.: /transformer Künstliche Intelligenz"
        else:
            text = sprach_generate(sub_text)
        think("Transformer-Generierung abgeschlossen.")
        return CommandResult(text=text, sender="Transformer", tag="transformer", thoughts=thoughts, report=report)

    # 4b. Modellverwaltung (M4b)
    if lower_prompt == "/modell" or lower_prompt.startswith("/modell "):
        think("Lokale Modellverwaltung prüfen...")
        text, modell_meta = _handle_modell_command(cleaned, confirm_callback=confirm_callback, ctx=ctx)
        return CommandResult(
            text=text,
            sender="System",
            tag="system",
            thoughts=thoughts,
            report=report,
            metadata=modell_meta,
        )

    # 4c. Dynamische Lernregeln (M4)
    if lower_prompt == "/regel" or lower_prompt.startswith("/regel "):
        think("Lokale Lernregeln auswerten...")
        text = _handle_regel_command(cleaned)
        return CommandResult(text=text, sender="System", tag="system", thoughts=thoughts, report=report)

    # 4d.1 Kontrollierter Lernzyklus (M6.1)
    if lower_prompt == "/lernen" or lower_prompt.startswith("/lernen "):
        think("Kontrollierten lokalen Lernzyklus auswerten...")
        text = _handle_lernen_command(cleaned)
        return CommandResult(text=text, sender="System", tag="system", thoughts=thoughts, report=report)

    # 4d. Feedback & Fehleranalyse (M4)
    if lower_prompt == "/bewertung" or lower_prompt.startswith("/bewertung "):
        think("Lokales Feedback protokollieren...")
        text = _handle_bewertung_command(cleaned, messages)
        return CommandResult(text=text, sender="System", tag="system", thoughts=thoughts, report=report)

    # 5. Direkte Textbefehle (/analyse, /hilfe, /generiere, ...)
    text_res = text_command(prompt)
    if text_res:
        think("Textbefehl offline ausgewertet.")
        return CommandResult(text=text_res, sender="KI", tag="ki", thoughts=thoughts, report=report)

    # 6. PC-Befehle & Suche
    if lower_prompt.startswith("/pc") or normalize_natural_command(prompt):
        think("PC-Steuerungsbefehl prüfen...")
        cmd_to_run = prompt if lower_prompt.startswith("/pc") else normalize_natural_command(prompt)
        
        try:
            resp = execute_pc_command(
                cmd_to_run,
                confirm=confirm_callback,
                source=ctx.get("source", "ui"),
            )
        except Exception as err:
            resp = f"PC-Fehler: {err}"
            _protokolliere_fehler_sicher("pc-steuerung", str(err))
        think("PC-Befehl ausgeführt.")
        return CommandResult(text=resp, sender="PC", tag="pc", thoughts=thoughts)

    # Websuche
    if lower_prompt.startswith(("suche ", "such nach ", "google ", "öffne suche ", "oeffne suche ")):
        think("Websuche vorbereiten...")
        query = prompt.split(" ", 1)[1].strip()
        try:
            resp = execute_pc_command(
                f"/pc suche {query}",
                confirm=confirm_callback,
                source=ctx.get("source", "ui"),
            )
        except Exception as err:
            resp = f"Suchfehler: {err}"
            _protokolliere_fehler_sicher("websuche", str(err))
        return CommandResult(text=resp, sender="PC", tag="pc", thoughts=thoughts)

    # Website öffnen
    site_name = lower_prompt.removeprefix("öffne ").removeprefix("oeffne ").removeprefix("starte ").strip()
    if known_site_url(site_name):
        think(f"Webseite '{site_name}' anfordern...")
        try:
            resp = execute_pc_command(
                f"/pc web {site_name}",
                confirm=confirm_callback,
                source=ctx.get("source", "ui"),
            )
        except Exception as err:
            resp = f"Fehler beim Öffnen der Webseite: {err}"
        return CommandResult(text=resp, sender="PC", tag="pc", thoughts=thoughts)

    # 7. Speichern / Laden
    if lower_prompt.startswith("/speichern"):
        name = prompt[len("/speichern"):].strip()
        resp = save_conversation(name, messages)
        return CommandResult(text=resp, sender="System", tag="system", thoughts=thoughts)
    if lower_prompt in {"/gespeichert", "/unterhaltungen"}:
        resp = list_conversations()
        names = [path.stem for path in CONVERSATIONS_DIR.glob("*.json") if not path.name.startswith(".")] if CONVERSATIONS_DIR.is_dir() else []
        chat_metadata = _load_chat_metadata()
        names.sort(key=lambda name: (not bool(chat_metadata.get(name, {}).get("pinned")), name.casefold()))
        return CommandResult(
            text=resp,
            sender="System",
            tag="system",
            thoughts=thoughts,
            metadata={"conversation_names": names, "conversation_metadata": chat_metadata},
        )
    if lower_prompt.startswith(("/chat pin ", "/chat projekt ", "/chat ordner ")):
        try:
            parts = shlex.split(cleaned)
        except ValueError:
            parts = []
        if len(parts) < 3:
            return CommandResult(text="Verwendung: /chat pin <chat> | /chat projekt|ordner <chat> <name>", sender="System", tag="system", thoughts=thoughts)
        action = parts[1]
        name = parts[2] if action == "pin" else parts[2]
        path = conversation_path(name)
        if path is None or not path.is_file():
            return CommandResult(text="Diese Unterhaltung wurde nicht gefunden.", sender="System", tag="system", thoughts=thoughts)
        if action in {"projekt", "ordner"} and len(parts) != 4:
            return CommandResult(text="Verwendung: /chat projekt|ordner <chat> <name>", sender="System", tag="system", thoughts=thoughts)
        chat_metadata = _load_chat_metadata()
        previous = json.loads(json.dumps(chat_metadata, ensure_ascii=False))
        current = chat_metadata.setdefault(path.stem, {})
        if action == "pin":
            current["pinned"] = not bool(current.get("pinned", False))
            value_text = "angeheftet" if current["pinned"] else "gelöst"
        else:
            key = "projekt" if action == "projekt" else "ordner"
            current[key] = parts[3]
            value_text = f"{key} zugeordnet: {parts[3]}"
        try:
            _save_chat_metadata(chat_metadata)
        except OSError as error:
            return CommandResult(text=f"Chatorganisation konnte nicht gespeichert werden: {error}", sender="System", tag="system", thoughts=thoughts)

        def restore_chat_metadata() -> bool:
            _save_chat_metadata(previous)
            return True

        CHAT_UNDO_SECURITY.record_undo(f"Chatorganisation für {path.stem} geändert", restore_chat_metadata)
        return CommandResult(text=f"Chat {value_text}.", sender="System", tag="system", thoughts=thoughts)
    if lower_prompt.startswith("/chat löschen ") or lower_prompt.startswith("/chat loeschen "):
        name = cleaned.split(maxsplit=2)[2].strip()
        path = conversation_path(name)
        if path is None or not path.is_file():
            return CommandResult(text="Diese Unterhaltung wurde nicht gefunden.", sender="System", tag="system", thoughts=thoughts)
        allowed, error = GLOBAL_SECURITY.confirm_action(
            "löschen",
            f"Unterhaltung '{path.stem}'",
            confirm_callback=confirm_callback,
            source=ctx.get("source", "ui"),
        )
        if not allowed:
            return CommandResult(text=error or "Löschen wurde abgelehnt.", sender="System", tag="system", thoughts=thoughts)
        undo_dir = CONVERSATIONS_DIR / ".undo"
        undo_path = undo_dir / f"{path.stem}_{datetime.now().strftime('%Y%m%d%H%M%S%f')}.json"
        try:
            undo_dir.mkdir(parents=True, exist_ok=True)
            path.replace(undo_path)
        except OSError as error:
            return CommandResult(text=f"Unterhaltung konnte nicht gelöscht werden: {error}", sender="System", tag="system", thoughts=thoughts)

        def restore_conversation() -> bool:
            if path.exists() or not undo_path.is_file():
                return False
            undo_path.replace(path)
            return True

        CHAT_UNDO_SECURITY.record_undo(f"Unterhaltung {path.stem} gelöscht", restore_conversation)
        return CommandResult(text=f"Unterhaltung gelöscht: {path.stem}", sender="System", tag="system", thoughts=thoughts)
    if lower_prompt.startswith("/chat umbenennen "):
        try:
            parts = shlex.split(cleaned)
        except ValueError:
            parts = []
        if len(parts) != 4:
            return CommandResult(text="Verwendung: /chat umbenennen <alt> <neu>", sender="System", tag="system", thoughts=thoughts)
        old_path = conversation_path(parts[2])
        new_path = conversation_path(parts[3])
        if old_path is None or new_path is None or not old_path.is_file():
            return CommandResult(text="Die Unterhaltung wurde nicht gefunden oder der Name ist ungültig.", sender="System", tag="system", thoughts=thoughts)
        if new_path.exists():
            return CommandResult(text="Eine Unterhaltung mit diesem Namen existiert bereits.", sender="System", tag="system", thoughts=thoughts)
        allowed, error = GLOBAL_SECURITY.confirm_action(
            "umbenennen",
            f"Unterhaltung '{old_path.stem}' in '{new_path.stem}'",
            confirm_callback=confirm_callback,
            source=ctx.get("source", "ui"),
        )
        if not allowed:
            return CommandResult(text=error or "Umbenennen wurde abgelehnt.", sender="System", tag="system", thoughts=thoughts)
        try:
            old_path.replace(new_path)
        except OSError as error:
            return CommandResult(text=f"Unterhaltung konnte nicht umbenannt werden: {error}", sender="System", tag="system", thoughts=thoughts)

        def restore_name() -> bool:
            if old_path.exists() or not new_path.is_file():
                return False
            new_path.replace(old_path)
            return True

        CHAT_UNDO_SECURITY.record_undo(f"Unterhaltung {old_path.stem} umbenannt", restore_name)
        return CommandResult(text=f"Unterhaltung umbenannt: {old_path.stem} -> {new_path.stem}", sender="System", tag="system", thoughts=thoughts)
    if lower_prompt == "/chat undo":
        succeeded, message = CHAT_UNDO_SECURITY.execute_undo()
        return CommandResult(text=message, sender="System", tag="system", thoughts=thoughts)
    if lower_prompt.startswith("/chat export "):
        try:
            parts = shlex.split(cleaned)
        except ValueError:
            parts = []
        if len(parts) != 4:
            return CommandResult(text="Verwendung: /chat export <chat> <json-datei>", sender="System", tag="system", thoughts=thoughts)
        conversation = load_conversation(parts[2])
        destination = Path(parts[3]).expanduser()
        if conversation is None:
            return CommandResult(text="Diese Unterhaltung wurde nicht gefunden.", sender="System", tag="system", thoughts=thoughts)
        try:
            with destination.open("x", encoding="utf-8") as output:
                json.dump(conversation, output, ensure_ascii=False, indent=2)
        except FileExistsError:
            return CommandResult(text="Die Exportdatei existiert bereits und wurde nicht überschrieben.", sender="System", tag="system", thoughts=thoughts)
        except OSError as error:
            return CommandResult(text=f"Export fehlgeschlagen: {error}", sender="System", tag="system", thoughts=thoughts)
        return CommandResult(text=f"Unterhaltung exportiert: {destination}", sender="System", tag="system", thoughts=thoughts)
    if lower_prompt.startswith("/chat import "):
        try:
            parts = shlex.split(cleaned)
        except ValueError:
            parts = []
        if len(parts) != 4:
            return CommandResult(text="Verwendung: /chat import <json-datei> <chat-name>", sender="System", tag="system", thoughts=thoughts)
        source = Path(parts[2]).expanduser()
        destination = conversation_path(parts[3])
        if destination is None:
            return CommandResult(text="Der Name für die importierte Unterhaltung ist ungültig.", sender="System", tag="system", thoughts=thoughts)
        try:
            if source.stat().st_size > 10 * 1024 * 1024:
                return CommandResult(text="Importdatei ist größer als 10 MiB.", sender="System", tag="system", thoughts=thoughts)
            conversation = json.loads(source.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            return CommandResult(text=f"Importdatei konnte nicht gelesen werden: {error}", sender="System", tag="system", thoughts=thoughts)
        if not isinstance(conversation, list) or any(
            not isinstance(message, dict)
            or not isinstance(message.get("rolle"), str)
            or not isinstance(message.get("text"), str)
            for message in conversation
        ):
            return CommandResult(text="Importdatei hat kein gültiges TET-Gesprächsformat.", sender="System", tag="system", thoughts=thoughts)
        if destination.exists():
            return CommandResult(text="Eine Unterhaltung mit diesem Namen existiert bereits.", sender="System", tag="system", thoughts=thoughts)
        try:
            CONVERSATIONS_DIR.mkdir(parents=True, exist_ok=True)
            with destination.open("x", encoding="utf-8") as output:
                json.dump(conversation, output, ensure_ascii=False, indent=2)
        except (FileExistsError, OSError) as error:
            return CommandResult(text=f"Import konnte nicht gespeichert werden: {error}", sender="System", tag="system", thoughts=thoughts)
        return CommandResult(
            text=f"Unterhaltung importiert: {destination.stem}",
            sender="System",
            tag="system",
            thoughts=thoughts,
            metadata={"loaded_messages": conversation, "conversation_name": destination.stem},
        )
    if lower_prompt.startswith("/chat suche "):
        query = cleaned[len("/chat suche "):].strip().casefold()
        matches = []
        if query and CONVERSATIONS_DIR.is_dir():
            for path in sorted(CONVERSATIONS_DIR.glob("*.json")):
                try:
                    conversation = load_conversation(path.stem) or []
                except (OSError, ValueError):
                    continue
                for message in conversation:
                    text = str(message.get("text", ""))
                    if query in text.casefold():
                        matches.append({"name": path.stem, "preview": text[:180]})
                        break
        return CommandResult(
            text=f"{len(matches)} lokale Chat-Treffer für '{query}'.",
            sender="System",
            tag="system",
            thoughts=thoughts,
            metadata={"search_results": matches},
        )
    if lower_prompt.startswith("/laden "):
        name = prompt[len("/laden "):].strip()
        loaded = load_conversation(name)
        if loaded is not None:
            return CommandResult(
                text=f"Unterhaltung geladen: {name} ({len(loaded)} Nachrichten)",
                sender="System",
                tag="system",
                metadata={"loaded_messages": loaded, "chat_metadata": _load_chat_metadata().get(name, {})},
                thoughts=thoughts,
            )
        return CommandResult(text="Diese Unterhaltung wurde nicht gefunden.", sender="System", tag="system", thoughts=thoughts)

    # 8. Profil
    if lower_prompt == "/profil":
        try:
            from gedaechtnis import profil_zusammenfassung_text
            return CommandResult(
                text=profil_zusammenfassung_text(),
                sender="KI",
                tag="ki",
                thoughts=thoughts,
            )
        except Exception as err:
            return CommandResult(text=f"Profil-Fehler: {err}", sender="KI", tag="ki", thoughts=thoughts)

    # 8b. /sprich und /vorlesen teilen sich den lokalen Sprachausgabe-Handler.
    if lower_prompt == "/sprich status":
        active = ist_sprachausgabe_aktiv()
        return CommandResult(
            text=f"Sprachausgabe läuft: {'ja' if active else 'nein'}",
            sender="System",
            tag="system",
            thoughts=thoughts,
        )
    if lower_prompt in {"/sprich", "/vorlesen"} or lower_prompt.startswith(("/sprich ", "/vorlesen ")):
        prefix = "/vorlesen" if lower_prompt.startswith("/vorlesen") else "/sprich"
        speech_text = cleaned[len(prefix):].strip()
        if not speech_text:
            speech_text = next(
                (message.get("text", "") for message in reversed(messages)
                 if message.get("rolle", "").casefold() in {"ki", "pc"}),
                "",
            )
        if not speech_text:
            return CommandResult(text="Bitte gib Text zum Vorlesen ein oder warte auf eine KI-Antwort.", sender="System", tag="system", thoughts=thoughts)
        tts_voice = settings.get("tts_voice")
        tts_rate = int(settings.get("tts_rate", 0))
        vorlesen(speech_text, asynchron=True, stimme=tts_voice, rate=tts_rate)
        return CommandResult(text="Lokale Sprachausgabe gestartet.", sender="System", tag="system", thoughts=thoughts)
    if classify_intent(prompt) == "smalltalk":
        think("Smalltalk erkannt -> direkte Antwort.")
        resp = smalltalk_response(prompt) or "Alles klar."
        return CommandResult(text=resp, sender="KI", tag="ki", thoughts=thoughts, report=report)

    # 10. Conversational Follow-up
    think("Prüfe Dialogkontext & Rückfragen...")
    conv = conversational_response(prompt, messages)
    if conv:
        return CommandResult(text=format_response(conv), sender="KI", tag="ki", thoughts=thoughts, report=report)

    # 11. Gelerntes Wissen / Vektor-Gedächtnis
    think("Semantische Suche im Wissens- und Vektorgedächtnis...")
    answer = learned_answer(prompt)
    if answer:
        think("Treffer in lokalem Wissensbestand gefunden.")
        return CommandResult(text=format_response(answer), sender="KI", tag="ki", thoughts=thoughts, report=report)

    think("Kein direkter Treffer im lokalen Faktenbestand.")
    fallback = (
        "Dazu habe ich momentan kein geprüftes Wissen in gelernt.txt oder wissen.txt. "
        "Tippe 'suche <thema>' für eine Prüfung mit 2 Quellen."
    )
    if modell_verwaltung.lese_override() == modell_verwaltung.QWEN_ID:
        think("Keine lokale Wissensquelle gefunden; Qwen wählt Antwort oder TET-Werkzeug...")
        if not ctx.get("qwen_tool_depth"):
            try:
                decision = ki_qwen_tool_decision(prompt)
            except Exception:
                decision = None
            if decision and decision.get("type") == "answer" and decision.get("text", "").strip():
                return CommandResult(
                    text=decision["text"], sender="KI", tag="ki", thoughts=thoughts, report=report
                )
            if decision and decision.get("type") == "tool":
                command = _validate_qwen_tool_command(decision.get("command", ""))
                if command is None:
                    return CommandResult(
                        text="Qwen schlug einen nicht freigegebenen TET-Befehl vor. Es wurde nichts ausgeführt.",
                        sender="System",
                        tag="system",
                        thoughts=thoughts,
                        report=report,
                    )
                erlaubt, fehler = GLOBAL_SECURITY.confirm_action(
                    "Qwen-TET-Werkzeug",
                    command,
                    confirm_callback=confirm_callback,
                    source=ctx.get("source", "ui"),
                    force=True,
                )
                if not erlaubt:
                    return CommandResult(
                        text=fehler or "Qwen-Werkzeugaufruf wurde nicht bestätigt.",
                        sender="System",
                        tag="system",
                        thoughts=thoughts,
                        report=report,
                    )

                def bestaetige_qwen_aktion(aktion: str, angefordert: str) -> bool:
                    if angefordert.strip() == command:
                        return True
                    return bool(confirm_callback and confirm_callback(aktion, angefordert))

                tool_context = dict(ctx)
                tool_context["qwen_tool_depth"] = 1
                return handle_command(
                    command,
                    context=tool_context,
                    on_thought=on_thought,
                    confirm_callback=bestaetige_qwen_aktion,
                )
        return CommandResult(
            text=ki_generate_text(prompt), sender="KI", tag="ki", thoughts=thoughts, report=report
        )
    return CommandResult(text=fallback, sender="KI", tag="ki", thoughts=thoughts, report=report)


def _sammle_woerter(text: str) -> set[str]:
    """Extrahiert Woerter aus einem Text (inkl. deutsch/englisch)."""
    return set(re.findall(r"[a-zA-ZäöüÄÖÜß0-9]+", text.lower()))


def search_graph(query: str, limit: int = 10) -> list[dict[str, Any]]:
    """Durchsucht den TET-Graph nach Treffern fuer 'query'.

    Gibt eine sortierte Liste von Treffern zurueck: Titel, Inhalt, Cluster,
    Tags und verknuepfte Knoten. Kein KI-Modell nötig - einfache
    Wortsuche mit Punktabwertung.
    """
    state = graph_storage.load_graph_state()
    search_words = set(re.findall(r"[a-zA-ZäöüÄÖÜß0-9]+", query.lower()))
    if not search_words:
        return []

    results = []

    # 1. Cards durchgehen
    for card in state.cards.values():
        title_words = set(re.findall(r"[a-zA-ZäöüÄÖÜß0-9]+", card.title.lower()))
        body_words = set(re.findall(r"[a-zA-ZäöüÄÖÜß0-9]+", card.body.lower()))
        tag_words = set(card.tags) if card.tags else set()
        cluster_words = set(re.findall(r"[a-zA-ZäöüÄÖÜß0-9]+", str(card.cluster_id))) if card.cluster_id else set()

        score = len(search_words & title_words) * 3
        score += len(search_words & body_words) * 1
        score += len(search_words & tag_words) * 2
        score += len(search_words & cluster_words) * 1

        if score > 0:
            results.append({
                "type": "card",
                "id": card.id,
                "title": card.title,
                "body": card.body[:300],
                "score": score,
                "cluster": state.clusters.get(card.cluster_id, {}).get("name", "unbekannt") if card.cluster_id else "ohne Cluster",
                "tags": list(card.tags),
            })

    # 2. Links durchgehen (relevante Knotenpaare)
    for link in state.links.values():
        source = state.cards.get(link.source_id)
        target = state.cards.get(link.target_id)
        if source is None or target is None:
            continue
        combined_words = set(re.findall(r"[a-zA-ZäöüÄÖÜß0-9]+", f"{source.title} {source.body} {target.title} {target.body}".lower()))
        score = len(search_words & combined_words) * 2
        if score > 0:
            results.append({
                "type": "link",
                "id": link.id,
                "source": source.title,
                "target": target.title,
                "relation": link.relation_type,
                "score": score,
            })

    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:limit]


def create_card(
    title: str,
    body: str = "",
    cluster_id: str | None = None,
    tags: list[str] | None = None,
    state: GraphState = None,
) -> Card:
    """Erstellt eine neue Karte im Graphen und gibt sie zurueck."""
    from core import graph_storage
    from uuid import uuid4
    from datetime import datetime

    if state is None:
        state = graph_storage.load_graph_state()

    if not title:
        raise ValueError("Titel ist erforderlich.")

    if cluster_id is None:
        # Finde existierenden passenden Cluster
        query_woerter = _sammle_woerter(title)
        best_cluster = None
        best_score = 0
        for c_id, cluster in state.clusters.items():
            cluster_score = len(_sammle_woerter(cluster.name) & query_woerter)
            if cluster_score > best_score:
                best_score = cluster_score
                best_cluster = c_id

        if best_cluster is not None:
            cluster_id = best_cluster
        elif state.can_add_cluster():
            cluster_id = uuid4().hex

    card = Card(
        id=uuid4().hex,
        title=title,
        body=body,
        cluster_id=cluster_id,
        tags=list(tags) if tags else [],
        source_path="",
        created_at=datetime.now(),
        modified_at=datetime.now(),
    )

    state.add_card(card)
    graph_storage.save_graph_state(state)
    return card


def link_cards(
    source_id: str,
    target_id: str,
    relation_type: str = "verwandt",
    state: GraphState = None,
) -> Link:
    """Erstellt eine Verbindung zwischen zwei Karten im Graphen."""
    if state is None:
        state = graph_storage.load_graph_state()

    if source_id not in state.cards:
        raise ValueError(f"Quellkarte '{source_id}' nicht gefunden.")
    if target_id not in state.cards:
        raise ValueError(f"Zielkarte '{target_id}' nicht gefunden.")

    link = Link(
        id=uuid4().hex,
        source_id=source_id,
        target_id=target_id,
        relation_type=relation_type or "verwandt",
        created_at=datetime.now(),
    )

    state.add_link(link)
    graph_storage.save_graph_state(state)
    return link


def _frage_mit_model(frage_text: str, thoughts: list[str]) -> str:
    """Beantwortet eine Frage mit dem trainierten TET-Modell."""
    global _TET_TRANSFORMER

    # Modell laden (falls noch nicht geladen)
    if _TET_TRANSFORMER is None:
        if not _TET_MODEL_PATH.is_file():
            return "Fehler: Modelldatei nicht gefunden unter " + str(_TET_MODEL_PATH)
        try:
            from torch_transformer import TETTransformer
            import torch
            device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
            _TET_TRANSFORMER = TETTransformer.load(str(_TET_MODEL_PATH), device=device)
            thoughts.append(f"Modell geladen: {_TET_MODEL_PATH}")
        except ImportError:
            return "Fehler: torch_transformer Modul nicht verfügbar. Bitte 'python -m pip install torch torch-transformer' ausführen."
        except Exception as e:
            return f"Fehler beim Laden des Modells: {type(e).__name__}: {str(e)[:100]}"

    try:
        # Generiere Antwort
        result = _TET_TRANSFORMER.generate(frage_text, max_new_tokens=100, temperature=0.7)
        # Ergebnis ist bereits decodierter Text
        thoughts.append(f"Generiert auf Basis der Frage: {frage_text[:50]}...")
        return str(result)
    except Exception as e:
        thoughts.append(f"Generierungsfehler: {type(e).__name__}")
        return f"Fehler bei der Textgenerierung: {str(e)[:100]}"
