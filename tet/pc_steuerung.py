import json
import os
import platform
import re
import subprocess
import threading
import time
from datetime import datetime, timezone
from difflib import SequenceMatcher
import webbrowser
from pathlib import Path
from urllib.parse import quote_plus, urlparse
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from core.security import GLOBAL_SECURITY
from core.settings_service import read_settings
from quellen_pruefung import pruefe_quellen
from runtime_paths import user_data_path

try:
    import pyautogui
except ImportError:
    pyautogui = None

WORKSPACE = user_data_path().resolve()
LEARNED_FILE = WORKSPACE / "gelernt.txt"
APP_SETTINGS_FILE = user_data_path("config", "settings.json")
SETTINGS_FILE = user_data_path("einstellungen.json")
ALLOWED_APPS = {
    "notepad": "notepad.exe",
    "editor": "notepad.exe",
    "rechner": "calc.exe",
    "calculator": "calc.exe",
    "explorer": "explorer.exe",
    "paint": "mspaint.exe",
    "mspaint": "mspaint.exe",
    "cmd": "cmd.exe",
    "terminal": "cmd.exe",
    "taskmgr": "taskmgr.exe",
    "taskmanager": "taskmgr.exe",
}
OPERA_GX_PATHS = (
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Opera GX" / "launcher.exe",
    Path(os.environ.get("PROGRAMFILES", "")) / "Opera GX" / "launcher.exe",
)
KNOWN_SITES = {
    "chatgpt": "https://chatgpt.com",
    "chatgbt": "https://chatgpt.com",
    "chat gpt": "https://chatgpt.com",
    "google": "https://www.google.com",
    "bing": "https://www.bing.com",
    "github": "https://github.com",
    "stackoverflow": "https://stackoverflow.com",
    "stack overflow": "https://stackoverflow.com",
    "npm": "https://www.npmjs.com",
    "pypi": "https://pypi.org",
    "microsoft": "https://www.microsoft.com",
    "youtube": "https://www.youtube.com",
    "twitch": "https://www.twitch.tv",
    "reddit": "https://www.reddit.com",
    "instagram": "https://www.instagram.com",
    "facebook": "https://www.facebook.com",
    "tiktok": "https://tiktok.com",
    "x": "https://x.com",
    "wikipedia": "https://de.wikipedia.org",
}
AUDIT_LOG = user_data_path("pc_aktionen.log")
MAX_WORKFLOW_STEPS = 10
MAX_AUDIT_LOG_BYTES = 2 * 1024 * 1024


def _load_controlled_permissions():
    allowed_roots = [WORKSPACE]
    allowed_apps = {}
    settings = read_settings(APP_SETTINGS_FILE, SETTINGS_FILE)
    if isinstance(settings, dict):
        for value in settings.get("pc_allowed_paths", []):
            try:
                path = Path(value).expanduser().resolve()
            except (OSError, TypeError, ValueError):
                continue
            if path.is_dir() and path not in allowed_roots:
                allowed_roots.append(path)
        configured_apps = settings.get("pc_allowed_apps", {})
        if isinstance(configured_apps, dict):
            for name, value in configured_apps.items():
                if isinstance(name, str) and isinstance(value, str) and name.strip() and value.strip():
                    allowed_apps[name.strip().casefold()] = value.strip()
    return tuple(allowed_roots), allowed_apps


CONTROLLED_ROOTS, CONTROLLED_APPS = _load_controlled_permissions()


def _refresh_controlled_permissions():
    global CONTROLLED_ROOTS, CONTROLLED_APPS
    CONTROLLED_ROOTS, CONTROLLED_APPS = _load_controlled_permissions()


def _discover_start_menu_apps():
    folders = (
        Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
        Path(os.environ.get("PROGRAMDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
    )
    discovered = {}
    for folder in folders:
        if not folder.is_dir():
            continue
        try:
            entries = folder.rglob("*")
        except OSError:
            continue
        for entry in entries:
            if entry.suffix.casefold() not in {".lnk", ".exe"} or not entry.is_file():
                continue
            name = entry.stem.strip().casefold()
            if name and name not in discovered:
                discovered[name] = entry
    return discovered


DISCOVERED_APPS = _discover_start_menu_apps()


class PCSecurity:
    def __init__(self):
        self._lock = threading.RLock()
        self._emergency_stop = False
        self._revoked = False

    def is_blocked(self):
        with self._lock:
            return self._emergency_stop or self._revoked

    def activate_emergency_stop(self, reason="manuell"):
        with self._lock:
            self._emergency_stop = True
            self._revoked = True
        audit_action("notaus", "aktiviert", reason)

    def reset(self):
        with self._lock:
            self._emergency_stop = False
            self._revoked = False
        audit_action("sicherheit", "freigegeben", "manuell zurückgesetzt")

    def status(self):
        with self._lock:
            return {
                "notaus": self._emergency_stop,
                "widerrufen": self._revoked,
                "blockiert": self._emergency_stop or self._revoked,
            }


SECURITY = PCSecurity()


def audit_action(action, status, details=""):
    details_text = str(details)
    secret_markers = ("passwort", "kennwort", "password", "token", "api-key", "secret")
    if any(marker in details_text.casefold() for marker in secret_markers):
        details_text = "[möglicher Geheimnisinhalt redigiert]"
    entry = {
        "zeit": datetime.now(timezone.utc).isoformat(),
        "aktion": action,
        "status": status,
        "details": details_text,
    }
    try:
        if AUDIT_LOG.exists() and AUDIT_LOG.stat().st_size >= MAX_AUDIT_LOG_BYTES:
            rotated = AUDIT_LOG.with_name(f"{AUDIT_LOG.stem}.1{AUDIT_LOG.suffix}")
            try:
                rotated.unlink(missing_ok=True)
                AUDIT_LOG.replace(rotated)
            except OSError:
                pass
        with AUDIT_LOG.open("a", encoding="utf-8") as log_file:
            log_file.write(json.dumps(entry, ensure_ascii=True) + "\n")
    except OSError:
        pass


def _confirm_or_deny(action, command, confirm, source="ui", force=False):
    if SECURITY.is_blocked():
        audit_action(action, "abgelehnt", "Not-Aus oder Widerruf aktiv")
        return "Abgelehnt: Not-Aus/Widerruf ist aktiv. Nutze /pc sicherheit freigeben."
    allowed, message = GLOBAL_SECURITY.confirm_action(
        action=action,
        command=command,
        confirm_callback=confirm,
        source=source,
        force=force,
    )
    if not allowed:
        audit_action(action, "abgelehnt", message or "Sicherheitsprüfung fehlgeschlagen")
        return message or "Abgelehnt: Diese Aktion wurde durch core/security blockiert."
    audit_action(action, "bestätigt", command)
    return None


def _safe_path(value):
    path = Path(value).expanduser().resolve()
    if not any(root == path or root in path.parents for root in CONTROLLED_ROOTS):
        return None
    return path


def help_text():
    return (
        "PC-Befehle: /pc hilfe | /pc apps | /pc plan <anweisung> | /pc trockenlauf <befehl> | "
        "/pc workflow <befehl>; <befehl> | /pc starte <app> | "
        "/pc explorer | /pc systeminfo | /pc web <url> | /pc suche <begriff> | "
        "/pc zeige <datei> | /pc oeffne <ordner> | /pc bild <dateiname> | "
        "/pc programm <name> | /pc fenster <titel> fokussiere|minimiere|schliesse | "
        "/pc ui status|screenshot|klick x y|schreibe <text> | "
        "/pc protokoll | "
        "/pc sicherheit status|freigeben|widerrufen"
    )


def known_site_url(name):
    return KNOWN_SITES.get(name.strip().lower())


def fetch_json(endpoint):
    request = Request(endpoint, headers={"User-Agent": "Lokal-KI/1.0"})
    try:
        with urlopen(request, timeout=8) as response:
            return json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError):
        return None


def _normalize_topic_text(text):
    if not text:
        return ""
    stopwords = {
        "aber", "alle", "also", "am", "an", "auch", "aus", "bei", "bis", "dann", "das", "dass",
        "dein", "deine", "der", "des", "die", "dies", "doch", "ein", "eine", "einer", "eines",
        "er", "es", "est", "etc", "für", "hat", "hier", "ich", "ihn", "ihr", "im", "in", "ist",
        "mit", "mehr", "nach", "nicht", "noch", "oder", "ohne", "sich", "sie", "sind", "sondern",
        "und", "uns", "vom", "von", "war", "warum", "was", "wenn", "wie", "wir", "wird", "wo",
        "zu", "zum", "zur"
    }
    words = re.findall(r"[a-zäöüß0-9]+", text.casefold())
    filtered = [word for word in words if len(word) > 2 and word not in stopwords]
    return " ".join(filtered)


def _semantic_overlap_ratio(left, right):
    left_text = _normalize_topic_text(left)
    right_text = _normalize_topic_text(right)
    if not left_text or not right_text:
        return 0.0
    left_tokens = set(left_text.split())
    right_tokens = set(right_text.split())
    if not left_tokens and not right_tokens:
        return 0.0
    overlap = len(left_tokens & right_tokens)
    union = len(left_tokens | right_tokens)
    token_ratio = overlap / union if union else 0.0
    sequence_ratio = SequenceMatcher(None, left_text, right_text).ratio()
    return max(token_ratio, sequence_ratio)


def _fetch_second_de_wikipedia_source(query):
    try:
        search = fetch_json(
            "https://de.wikipedia.org/w/api.php?action=query&list=search&srsearch="
            + quote_plus(query)
            + "&format=json&utf8=1&srlimit=3"
        )
    except StopIteration:
        return ""
    if not search:
        return ""
    hits = search.get("query", {}).get("search", [])
    if not hits:
        return ""
    for hit in hits:
        title = (hit.get("title") or "").strip()
        if not title:
            continue
        try:
            summary = fetch_json("https://de.wikipedia.org/api/rest_v1/page/summary/" + quote_plus(title))
        except StopIteration:
            return ""
        text = summary.get("extract", "").strip() if summary else ""
        if text:
            return text
    return ""


def learn_topic(query):
    wikipedia = fetch_json("https://de.wikipedia.org/api/rest_v1/page/summary/" + quote_plus(query))
    duckduckgo = fetch_json("https://api.duckduckgo.com/?q=" + quote_plus(query) + "&format=json&no_html=1&skip_disambig=1&kl=de-de")
    wikipedia_text = wikipedia.get("extract", "").strip() if wikipedia else ""
    duckduckgo_text = duckduckgo.get("AbstractText", "").strip() if duckduckgo else ""
    if not duckduckgo_text and duckduckgo and "RelatedTopics" in duckduckgo:
        for topic in duckduckgo.get("RelatedTopics", []):
            if isinstance(topic, dict) and topic.get("Text"):
                duckduckgo_text = topic["Text"].strip()
                break
    title = (wikipedia or {}).get("title", query).strip()

    if not wikipedia_text and not duckduckgo_text:
        return "Keine Online-Quellen verfügbar; Thema konnte nicht automatisch gelernt werden."
    if not wikipedia_text or not duckduckgo_text:
        if not wikipedia_text:
            return "Nur eine Online-Quelle verfügbar; Thema wurde aus Sicherheitsgründen nicht gespeichert."
        second_wikipedia_text = _fetch_second_de_wikipedia_source(query)
        if not second_wikipedia_text:
            return "Nur eine Online-Quelle verfügbar; Thema wurde aus Sicherheitsgründen nicht gespeichert."
        duckduckgo_text = second_wikipedia_text

    ok, grund = pruefe_quellen(title, wikipedia_text, duckduckgo_text)
    if not ok:
        if duckduckgo_text and duckduckgo_text != wikipedia_text:
            fallback_text = _fetch_second_de_wikipedia_source(query)
            if fallback_text and fallback_text != wikipedia_text:
                ok, grund = pruefe_quellen(title, wikipedia_text, fallback_text)
        if not ok:
            return f"Nicht gespeichert: {grund}"

    if LEARNED_FILE.exists():
        existing = LEARNED_FILE.read_text(encoding="utf-8")
        known_titles = {
            match.casefold()
            for match in re.findall(r"^---\s*(?:GEPRÜFT|GELERNT)[^:]*:\s*(.*?)\s*---$", existing, re.MULTILINE)
        }
        if title.casefold() in known_titles:
            return f"Thema bereits lokal gelernt: {title}"

    with LEARNED_FILE.open("a", encoding="utf-8") as learned:
        if wikipedia_text and duckduckgo_text:
            learned.write(
                f"\n--- GEPRÜFT AUS 2 QUELLEN: {title} ---\n"
                f"Quelle 1 (Wikipedia): {wikipedia_text}\n"
                f"Quelle 2 (DuckDuckGo): {duckduckgo_text}\n"
            )
            return f"Mit 2 Quellen geprüft und lokal in gelernt.txt gespeichert: {title}"


def _execute_ui(command, argument, confirm):
    if pyautogui is None:
        return "UI-Steuerung ist nicht installiert. Installiere pyautogui im aktiven Environment."
    ui_parts = argument.split(maxsplit=1) if argument else ["status"]
    ui_action = ui_parts[0].casefold()
    try:
        if ui_action in {"status", "position"}:
            position = pyautogui.position()
            size = pyautogui.size()
            return f"Maus: ({position.x}, {position.y}) | Bildschirm: {size.width}x{size.height}"
        if ui_action in {"screenshot", "bildschirmfoto"}:
            target = ui_parts[1].strip() if len(ui_parts) == 2 else "ui_screenshot.png"
            path = _safe_path(target)
            if path is None:
                return "Screenshots dürfen nur im Workspace oder in freigegebenen Ordnern gespeichert werden."
            if path.suffix.casefold() not in {".png", ".jpg", ".jpeg"}:
                return "Der Screenshot benötigt die Endung .png, .jpg oder .jpeg."
            path.parent.mkdir(parents=True, exist_ok=True)
            pyautogui.screenshot().save(path)
            audit_action("ui-screenshot", "ausgeführt", str(path))
            return f"Screenshot gespeichert: {path}"
        if ui_action in {"klick", "click"}:
            coordinates = (ui_parts[1] if len(ui_parts) == 2 else "").split()
            if len(coordinates) != 2:
                return "Verwendung: /pc ui klick <x> <y>"
            x, y = (int(value) for value in coordinates)
            width, height = pyautogui.size()
            if not 0 <= x < width or not 0 <= y < height:
                return "Die Koordinaten liegen außerhalb des Bildschirms."
            pyautogui.click(x, y)
            return f"Angeklickt: ({x}, {y})"
        if ui_action in {"schreibe", "tippe", "write", "type"}:
            text = ui_parts[1] if len(ui_parts) == 2 else ""
            if not text:
                return "Verwendung: /pc ui schreibe <text>"
            if any(marker in text.casefold() for marker in ("passwort", "kennwort", "password", "token", "api-key", "secret")):
                return "Aus Sicherheitsgründen werden mögliche Geheimnisse nicht automatisch eingegeben."
            pyautogui.write(text, interval=0.02)
            return "Text eingegeben."
    except (OSError, ValueError) as error:
        audit_action(f"ui-{ui_action}", "fehler", str(error))
        return f"UI-Aktion fehlgeschlagen: {error}"
    return "UI-Befehle: status | screenshot [datei.png] | klick <x> <y> | schreibe <text>"


def normalize_natural_command(prompt):
    """Maps a small, explicit German command vocabulary to safe /pc commands."""
    text = prompt.strip()
    lower = text.casefold()
    if lower.startswith("öffne ") or lower.startswith("oeffne "):
        value = text.split(" ", 1)[1].strip()
        site = known_site_url(value)
        return f"/pc web {site or value}" if site else f"/pc starte {value}"
    if lower.startswith("starte "):
        return f"/pc starte {text.split(' ', 1)[1].strip()}"
    if lower.startswith(("klicke ", "klick ")):
        return f"/pc ui klick {text.split(' ', 1)[1].strip()}"
    if lower.startswith(("schreibe ", "tippe ")):
        return f"/pc ui schreibe {text.split(' ', 1)[1]}"
    if "screenshot" in lower or "bildschirmfoto" in lower:
        target = text.split(" ", 1)[1].strip() if " " in text else "ui_screenshot.png"
        if target.casefold() in {"einen screenshot", "ein screenshot", "einen bildschirmfoto"}:
            target = "ui_screenshot.png"
        return f"/pc ui screenshot {target}"
    return None


def _window_action(command, argument, confirm):
    try:
        import pygetwindow
    except ImportError:
        return "Fenstersteuerung ist nicht installiert. Installiere pygetwindow im aktiven Environment."
    parts = argument.rsplit(maxsplit=1)
    if len(parts) != 2:
        return "Verwendung: /pc fenster <titel> fokussiere|minimiere|schliesse"
    title, operation = parts[0], parts[1].casefold()
    windows = [window for window in pygetwindow.getAllWindows() if title.casefold() in window.title.casefold()]
    if not windows:
        return f"Kein Fenster gefunden: {title}"
    window = windows[0]
    try:
        if operation in {"fokussiere", "fokus", "focus"}:
            window.activate()
        elif operation in {"minimiere", "minimize"}:
            window.minimize()
        elif operation in {"schliesse", "schließe", "close"}:
            window.close()
        else:
            return "Fensteraktionen: fokussiere | minimiere | schliesse"
    except Exception as error:
        audit_action(f"fenster-{operation}", "fehler", str(error))
        return f"Fensteraktion fehlgeschlagen: {error}"
    return f"Fensteraktion ausgeführt: {operation} -> {window.title}"


def _plan(command):
    normalized = normalize_natural_command(command) or command.strip()
    if not normalized.lower().startswith("/pc "):
        return []
    if normalized.lower().startswith("/pc workflow "):
        return [part.strip() for part in normalized[13:].split(";") if part.strip()]
    return [normalized]


def _is_denial_response(response):
    if not response:
        return False
    normalized = response.casefold()
    return normalized.startswith("abgelehnt:") or normalized.startswith("aktion wurde nicht bestätigt.")


def execute(command, confirm=None, source="ui"):
    _refresh_controlled_permissions()
    parts = command.strip().split(maxsplit=2)
    if len(parts) < 2 or parts[0].lower() != "/pc":
        return None
    action = parts[1].lower()
    audit_action(action, "angefordert", command)

    requires_confirmation = action not in {
        "notaus", "not-aus", "sicherheit", "hilfe", "help", "plan", "trockenlauf",
        "dry-run", "dryrun", "protokoll", "audit", "log", "apps", "programme",
        "anwendungen", "systeminfo", "workflow",
    }
    if requires_confirmation:
        denied = _confirm_or_deny(action, command, confirm, source=source)
        if denied:
            return denied

    if action in {"notaus", "not-aus", "sicherheit"}:
        security_action = parts[2].strip().lower() if len(parts) == 3 else "status"
        if security_action in {"aktivieren", "an", "stop", "widerrufen", "widerruf"}:
            SECURITY.activate_emergency_stop(security_action)
            return "Not-Aus aktiv: alle riskanten PC-Aktionen sind widerrufen und blockiert."
        if security_action in {"freigeben", "deaktivieren", "aus", "reset"}:
            SECURITY.reset()
            return "PC-Steuerung freigegeben. Jede riskante Aktion benötigt weiterhin eine Bestätigung."
        status = SECURITY.status()
        return f"Sicherheit: Not-Aus={'an' if status['notaus'] else 'aus'}, Widerruf={'an' if status['widerrufen'] else 'aus'}"

    if action in {"hilfe", "help"}:
        return help_text()

    if action in {"plan", "trockenlauf", "dry-run", "dryrun"} and len(parts) == 3:
        planned = _plan(parts[2])
        if not planned:
            return "Keine erlaubte Aktion erkannt."
        audit_action(action, "geplant", " | ".join(planned))
        return "Geplante Aktionen (noch nicht ausgeführt):\n" + "\n".join(
            f"{index}. {step}" for index, step in enumerate(planned, 1)
        )

    if action == "workflow" and len(parts) == 3:
        steps = _plan(command)
        if not steps:
            return "Verwendung: /pc workflow <befehl>; <befehl>"
        if len(steps) > MAX_WORKFLOW_STEPS:
            audit_action("workflow", "abgelehnt", f"Zu viele Schritte: {len(steps)}")
            return f"Abgelehnt: Ein Workflow darf höchstens {MAX_WORKFLOW_STEPS} Schritte enthalten."
        denied = _confirm_or_deny(action, command, confirm, source=source, force=True)
        if denied:
            return denied
        results = []
        workflow_aborted = False
        for step in steps:
            if SECURITY.is_blocked():
                results.append("Abgebrochen: Not-Aus/Widerruf aktiv.")
                workflow_aborted = True
                break
            result = execute(step, confirm=confirm, source=source)
            results.append(result or "Keine Aktion erkannt.")
            if _is_denial_response(result):
                workflow_aborted = True
                break
        audit_action(
            "workflow",
            "abgebrochen" if workflow_aborted else "ausgeführt",
            f"{len(results)} Schritte",
        )
        return "Workflow-Ergebnis:\n" + "\n".join(
            f"{index}. {result}" for index, result in enumerate(results, 1)
        )

    if action in {"protokoll", "audit", "log"}:
        try:
            lines = AUDIT_LOG.read_text(encoding="utf-8").splitlines()[-20:]
        except OSError:
            lines = []
        return "Letzte Aktionen:\n" + ("\n".join(lines) if lines else "Noch keine Aktionen protokolliert.")

    if action in {"apps", "programme", "anwendungen"}:
        names = sorted(set(ALLOWED_APPS) | set(CONTROLLED_APPS) | set(DISCOVERED_APPS))
        audit_action(action, "ausgeführt", f"{len(names)} Apps gefunden")
        return "Gefundene Apps: " + ", ".join(names)

    if action == "ui":
        return _execute_ui(command, parts[2] if len(parts) == 3 else "status", confirm)

    if action in {"fenster", "window"} and len(parts) == 3:
        return _window_action(command, parts[2], confirm)

    if action == "systeminfo":
        audit_action(action, "ausgeführt")
        return f"System: {platform.system()} {platform.release()} | Python: {platform.python_version()}"

    if action in {"web", "seite", "neuer-tab"} and len(parts) == 3:
        url = parts[2].strip()
        known_url = known_site_url(url)
        if known_url:
            url = known_url
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return "Nur vollständige http://- oder https://-Webadressen sind erlaubt."
        webbrowser.open_new_tab(url)
        return f"Neuer Tab geöffnet: {url}"

    if action in {"suche", "search", "google"} and len(parts) == 3:
        query = parts[2].strip()
        if not query:
            return "Bitte gib einen Suchbegriff an."
        url = "https://www.google.com/search?q=" + quote_plus(query)
        webbrowser.open_new_tab(url)
        learning_result = learn_topic(query)
        return f"Suche geöffnet: {query} | {learning_result}"

    if action == "starte" and len(parts) == 3:
        app_name = parts[2].lower()
        if app_name in {"opera", "operagx", "opera-gx"}:
            opera_path = next((path for path in OPERA_GX_PATHS if path.is_file()), None)
            if opera_path is None:
                return "Opera GX wurde an den üblichen Installationsorten nicht gefunden."
            subprocess.Popen([str(opera_path)], shell=False)
            return "Gestartet: Opera GX"
        app = ALLOWED_APPS.get(app_name)
        discovered_app = DISCOVERED_APPS.get(app_name)
        if not app and not discovered_app:
            configured_app = CONTROLLED_APPS.get(app_name)
            if configured_app:
                configured_path = Path(configured_app).expanduser()
                if configured_path.is_absolute() and configured_path.is_file():
                    discovered_app = configured_path
        if not app:
            if discovered_app is None:
                return "App nicht gefunden. Nutze /pc apps für die automatisch erkannten Apps."
            if discovered_app.suffix.casefold() == ".lnk":
                os.startfile(discovered_app)
            else:
                subprocess.Popen([str(discovered_app)], shell=False)
            return f"Gestartet: {parts[2]}"
        subprocess.Popen([app], shell=False)
        return f"Gestartet: {parts[2]}"

    if action in {"programm", "app"} and len(parts) == 3:
        app_name = parts[2].strip().casefold()
        app = CONTROLLED_APPS.get(app_name)
        if not app:
            return "Nicht erlaubt. Programme müssen vorher in pc_allowed_apps eingetragen werden."
        executable = Path(app).expanduser()
        if executable.is_absolute() and not executable.is_file():
            return "Das konfigurierte Programm wurde nicht gefunden."
        try:
            subprocess.Popen([str(executable) if executable.is_absolute() else app], shell=False)
        except OSError as error:
            audit_action(action, "fehler", str(error))
            return f"Programm konnte nicht gestartet werden: {error}"
        return f"Gestartet: {parts[2]}"

    if action in {"explorer", "oeffne", "öffne"}:
        value = str(WORKSPACE) if action == "explorer" else (parts[2] if len(parts) == 3 else "")
        path = _safe_path(value)
        if path is None or not path.exists():
            return "Nur vorhandene Pfade innerhalb des Workspace dürfen geöffnet werden."
        os.startfile(path)
        return f"Geöffnet: {path}"

    if action in {"zeige", "lies", "read"} and len(parts) == 3:
        path = _safe_path(parts[2])
        if path is None or not path.is_file():
            return "Nur vorhandene Dateien innerhalb des Workspace dürfen gelesen werden."
        if path.stat().st_size > 200_000:
            return "Die Datei ist größer als 200 KB und wird nicht automatisch gelesen."
        return path.read_text(encoding="utf-8")

    if action in {"bild", "zeige-bild", "show-image"} and len(parts) == 3:
        img_name = parts[2].strip()
        img_path = WORKSPACE / "bilder" / img_name
        if not img_path.suffix:
            img_path = img_path.with_suffix(".svg")
        if not img_path.exists():
            return f"Bilddatei nicht gefunden: {img_path.name}"
        safe = _safe_path(img_path)
        if safe is None:
            return "Ungültiger Pfad."
        os.startfile(safe)
        return f"Bild geöffnet: {safe.name}"

    return help_text()
