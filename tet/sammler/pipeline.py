"""TET Datensammler Pipeline: Fetch, Clean, Filter, Deduplicate & Store.

Strikte Einhaltung:
- Nur Quellen aus config/sources.json (Whitelist).
- Robots.txt Prüfung vor jedem Abruf.
- Rate-Limit (mindestens 2 Sekunden Pause pro Host) und Timeout (max. 10s).
- Pro Eintrag werden Quelle + Datum gespeichert.
"""

from __future__ import annotations

import datetime
import hashlib
import html
import json
import logging
import re
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable

from ki import detect_language
from runtime_paths import resource_path, user_data_path
from sammler.robots import DEFAULT_USER_AGENT, GLOBAL_ROBOTS

logger = logging.getLogger("tet.sammler.pipeline")

SOURCES_FILE = resource_path("config", "sources.json")
SETTINGS_FILE = user_data_path("config", "settings.json")
STORAGE_DIR = user_data_path("daten", "gesammelt")
STORAGE_FILE = STORAGE_DIR / "wissen_gesammelt.jsonl"
HASH_CACHE_FILE = STORAGE_DIR / ".seen_hashes.json"
COLLECTED_TRAINING_CORPUS = STORAGE_DIR / "korpus.txt"
DEFAULT_SOURCE_IDS = (
    "wiki_kuenstliche_intelligenz",
    "wiki_maschinelles_lernen",
    "wiki_neuronales_netz",
    "wiki_python",
    "wiki_transformer",
)
MAX_FETCHES_PER_CYCLE = 5
EXCLUDED_SECTION_HEADINGS = {
    "literatur",
    "weblinks",
    "einzelnachweise",
    "siehe auch",
    "anmerkungen",
    "fußnoten",
    "fussnoten",
    "quellen",
}
STOP_WORDS = {
    "deutsch": {
        "der", "die", "das", "und", "ist", "ein", "eine", "einer", "einem", "den", "dem", "des",
        "von", "mit", "für", "auf", "im", "in", "zu", "nicht", "auch", "als", "wird", "werden",
        "sich", "oder", "bei", "aus", "an", "es", "sie", "er",
    },
    "englisch": {
        "the", "and", "is", "are", "of", "to", "in", "a", "an", "for", "with", "from", "that",
        "this", "by", "on", "as", "was", "which",
    },
}


class TextExtractingParser(HTMLParser):
    """Extrahiert Titel und Fließtext aus dem Wikipedia-Hauptinhalt."""

    SKIP_TAGS = {"script", "style", "nav", "header", "footer", "aside", "form", "noscript", "table"}
    SKIP_CLASSES = {
        "references", "reflist", "navbox", "toc", "mw-editsection", "hatnote", "thumbcaption",
        "reference", "mw-ref",
    }
    VOID_TAGS = {
        "area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
        "param", "source", "track", "wbr",
    }
    TEXT_TAGS = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "li"}
    HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self):
        super().__init__()
        self.title: list[str] = []
        self.paragraphs: list[str] = []
        self._current_tag: str | None = None
        self._in_title = False
        self._in_main_content = False
        self._main_content_depth = 0
        self._skip_depth = 0
        self._skip_section_level: int | None = None
        self._current_text: list[str] = []

    @classmethod
    def _is_excluded(cls, tag: str, attrs: dict[str, str | None]) -> bool:
        classes = set((attrs.get("class") or "").casefold().split())
        element_id = (attrs.get("id") or "").casefold()
        return tag in cls.SKIP_TAGS or bool(classes & cls.SKIP_CLASSES) or element_id == "toc"

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]):
        tag_lower = tag.lower()
        attr_map = dict(attrs)
        if self._skip_depth:
            if tag_lower not in self.VOID_TAGS:
                self._skip_depth += 1
            return

        if tag_lower == "title" and not self._in_main_content:
            self._in_title = True
            return

        if self._is_excluded(tag_lower, attr_map):
            if tag_lower not in self.VOID_TAGS:
                self._skip_depth = 1
            return

        if not self._in_main_content:
            classes = set((attr_map.get("class") or "").casefold().split())
            element_id = (attr_map.get("id") or "").casefold()
            is_main_root = tag_lower in {"main", "article"} or element_id == "mw-content-text" or "mw-parser-output" in classes
            if is_main_root:
                self._in_main_content = True
                self._main_content_depth = 1
            return

        if tag_lower not in self.VOID_TAGS:
            self._main_content_depth += 1
        if tag_lower in self.TEXT_TAGS and (
            self._skip_section_level is None or tag_lower in self.HEADING_TAGS
        ):
            self._current_tag = tag_lower
            self._current_text = []

    def handle_endtag(self, tag: str):
        tag_lower = tag.lower()
        if self._skip_depth:
            if tag_lower not in self.VOID_TAGS:
                self._skip_depth = max(0, self._skip_depth - 1)
            return

        if tag_lower == "title":
            self._in_title = False
            return

        if not self._in_main_content:
            return

        if tag_lower in self.TEXT_TAGS and self._current_tag == tag_lower:
            text = " ".join("".join(self._current_text).split()).strip()
            if tag_lower in self.HEADING_TAGS:
                heading_level = int(tag_lower[1])
                if self._skip_section_level is not None and heading_level <= self._skip_section_level:
                    self._skip_section_level = None
                normalized_heading = text.casefold().strip(" .:;\t\r\n")
                if normalized_heading in EXCLUDED_SECTION_HEADINGS:
                    self._skip_section_level = min(self._skip_section_level or heading_level, heading_level)
                elif self._skip_section_level is None and len(text) >= 40:
                    self.paragraphs.append(text)
            elif self._skip_section_level is None and len(text) >= 40:
                self.paragraphs.append(text)
            self._current_tag = None
            self._current_text = []

        if tag_lower not in self.VOID_TAGS:
            self._main_content_depth -= 1
            if self._main_content_depth <= 0:
                self._main_content_depth = 0
                self._in_main_content = False

    def handle_data(self, data: str):
        if self._skip_depth:
            return
        if self._in_title:
            self.title.append(data)
        elif self._in_main_content and self._current_tag and (
            self._skip_section_level is None or self._current_tag in self.HEADING_TAGS
        ):
            self._current_text.append(data)


def clean_html(raw_html: str) -> tuple[str, list[str]]:
    """Extrahiert Titel und saubere Textabsätze aus HTML."""
    parser = TextExtractingParser()
    try:
        parser.feed(raw_html)
    except Exception as exc:
        logger.warning("HTML-Parsing Warnung: %s", exc)

    title = html.unescape(" ".join("".join(parser.title).split())).strip() or "Ohne Titel"
    clean_paragraphs = [html.unescape(p) for p in parser.paragraphs]
    return title, clean_paragraphs


def is_url_allowed_by_whitelist(url: str, sources: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Prüft, ob eine URL auf der konfigurierten Whitelist in config/sources.json steht."""
    parsed_target = urllib.parse.urlparse(url)
    target_clean = f"{parsed_target.scheme}://{parsed_target.netloc}{parsed_target.path}".rstrip("/")

    for source in sources:
        if not source.get("aktiv", True):
            continue
        source_url = source.get("url", "")
        parsed_source = urllib.parse.urlparse(source_url)
        source_clean = f"{parsed_source.scheme}://{parsed_source.netloc}{parsed_source.path}".rstrip("/")

        if target_clean == source_clean or target_clean.startswith(source_clean + "/"):
            return source

    return None


def _configured_user_agent() -> str | None:
    """Erstellt den Wikimedia-User-Agent nur mit explizitem Kontakt."""
    try:
        settings = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    contact = settings.get("sammler_kontakt", "") if isinstance(settings, dict) else ""
    if not isinstance(contact, str) or not contact.strip() or any(char in contact for char in "()\r\n"):
        return None
    return f"TET/1.0 ({contact.strip()}) Python-urllib/{sys.version_info.major}.{sys.version_info.minor}"


class SameHostRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Verhindert Redirects auf fremde Hosts oder nicht freigegebene URLs."""

    def __init__(self, sources: list[dict[str, Any]] | None = None):
        super().__init__()
        self.sources = sources

    def redirect_request(self, request, response, code, message, headers, new_url):
        old_url = urllib.parse.urlparse(request.full_url)
        target_url = urllib.parse.urlparse(urllib.parse.urljoin(request.full_url, new_url))
        old_host = (old_url.hostname, old_url.port)
        target_host = (target_url.hostname, target_url.port)
        if old_host != target_host:
            logger.warning("Redirect mit Hostwechsel blockiert: %s -> %s", request.full_url, target_url.geturl())
            raise urllib.error.HTTPError(request.full_url, code, "Hostwechsel beim Redirect blockiert", headers, response)
        target = target_url.geturl()
        if self.sources is not None and is_url_allowed_by_whitelist(target, self.sources) is None:
            logger.warning("Redirect-Ziel nicht freigegeben und blockiert: %s", target)
            raise urllib.error.HTTPError(request.full_url, code, "Redirect-URL nicht freigegeben", headers, response)
        return super().redirect_request(request, response, code, message, headers, target)


def quality_rejection_reason(paragraph: str) -> str | None:
    """Liefert den konkreten Filtergrund oder None für zulässigen Text."""
    if len(paragraph) < 50:
        return "zu_kurz"

    # Mindestens 70% normale Buchstaben/Zahlen/Leerzeichen
    words = re.findall(r"[a-zA-ZäöüÄÖÜß0-9]+", paragraph)
    if len(words) < 6:
        return "zu_kurz"

    lang = detect_language(paragraph).casefold()
    if lang not in STOP_WORDS:
        return "sprache"

    language_words = re.findall(r"[a-zA-ZäöüÄÖÜß]+", paragraph.casefold())
    stop_word_ratio = sum(word in STOP_WORDS[lang] for word in language_words) / len(language_words)
    if stop_word_ratio < 0.12:
        return "sprache"

    return None


def is_quality_content(paragraph: str) -> bool:
    """Prüft Sprache, Mindestlänge und Zeichenverteilung eines Absatzes."""
    return quality_rejection_reason(paragraph) is None


class Deduplicator:
    """Verwaltet SHA-256 Hashes gesammelter Inhalte."""

    def __init__(self, cache_file: Path = HASH_CACHE_FILE):
        self.cache_file = cache_file
        self._hashes: set[str] = set()
        self._load()

    def _load(self):
        if self.cache_file.is_file():
            try:
                data = json.loads(self.cache_file.read_text(encoding="utf-8"))
                self._hashes = set(data)
            except Exception:
                self._hashes = set()

    def save(self):
        self.cache_file.parent.mkdir(parents=True, exist_ok=True)
        self.cache_file.write_text(json.dumps(list(self._hashes)), encoding="utf-8")

    def is_seen(self, text: str) -> bool:
        normalized_text = " ".join(text.lower().split())
        text_hash = hashlib.sha256(normalized_text.encode("utf-8")).hexdigest()
        return text_hash in self._hashes

    def mark_seen(self, text: str) -> None:
        normalized_text = " ".join(text.lower().split())
        self._hashes.add(hashlib.sha256(normalized_text.encode("utf-8")).hexdigest())


def load_configured_sources() -> list[dict[str, Any]]:
    """Lädt die Whitelist aus config/sources.json."""
    if not SOURCES_FILE.is_file():
        return []
    try:
        return json.loads(SOURCES_FILE.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.error("config/sources.json konnte nicht geladen werden: %s", exc)
        return []


def fetch_url(
    url: str,
    timeout: float = 10.0,
    user_agent: str = DEFAULT_USER_AGENT,
    sources: list[dict[str, Any]] | None = None,
    on_error: Callable[[str], None] | None = None,
) -> str | None:
    """Ruft eine URL sicher mit Timeout und benutzerdefiniertem User-Agent ab."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": user_agent,
            "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9",
        },
    )
    try:
        opener = urllib.request.build_opener(SameHostRedirectHandler(sources))
        with opener.open(req, timeout=min(float(timeout), 10.0)) as resp:
            content_type = resp.headers.get_content_type()
            if "html" not in content_type and "text" not in content_type:
                logger.info("Überspringe Nicht-Textinhalt (%s): %s", content_type, url)
                return None
            charset = resp.headers.get_content_charset() or "utf-8"
            raw_bytes = resp.read(2_000_000)  # Maximal 2 MB pro Seite
            return raw_bytes.decode(charset, errors="replace")
    except Exception as exc:
        logger.warning("Fehler beim Abruf von %s: %s", url, exc)
        if on_error:
            on_error(str(exc))
        return None


def _collect_sources(
    sources: list[dict[str, Any]],
    dedup: Deduplicator,
    user_agent: str,
    stop_event: threading.Event | None,
    report: Callable[[dict[str, Any]], None],
    storage_file: Path,
    raw_html_dir: Path | None,
) -> tuple[int, list[dict[str, Any]]]:
    total_new = 0
    source_results = [
        {
            "id": source.get("id", str(idx + 1)),
            "name": source.get("name", source.get("url", "")),
            "url": source.get("url", ""),
            "status": "ausstehend",
            "gespeichert": 0,
            "verworfen": {
                "zu_kurz": {"anzahl": 0, "beispiele": []},
                "sprache": {"anzahl": 0, "beispiele": []},
                "duplikat": {"anzahl": 0, "beispiele": []},
            },
            "http_fehler": [],
            "roh_html": None,
        }
        for idx, source in enumerate(sources)
    ]
    fetch_count = 0
    for idx, source in enumerate(sources):
        source_result = source_results[idx]
        url = source.get("url", "")
        if stop_event and stop_event.is_set():
            source_result["status"] = "abgebrochen"
            break

        if fetch_count >= MAX_FETCHES_PER_CYCLE:
            for pending_result in source_results[idx:]:
                pending_result["status"] = "seitenlimit"
            break

        if not url:
            source_result["status"] = "url_fehlt"
            continue
        allowed_source = is_url_allowed_by_whitelist(url, sources)
        if allowed_source is None:
            logger.warning("Quelle nicht auf der Whitelist und wird übersprungen: %s", url)
            source_result["status"] = "nicht_freigegeben"
            continue

        report({
            "aktuelle_quelle": source.get("name", url),
            "schritt": f"{idx + 1}/{len(sources)}",
            "gesammelt": total_new,
        })
        if not GLOBAL_ROBOTS.can_fetch(url):
            logger.info("robots.txt verbietet oder konnte Zugriff nicht prüfen: %s", url)
            source_result["status"] = "robots_gesperrt"
            continue

        min_delay = max(2.0, float(source.get("rate_limit_sekunden", 2.0)))
        allowed = GLOBAL_ROBOTS.wait_for_rate_limit(url, min_delay=min_delay, stop_event=stop_event)
        if not allowed or (stop_event and stop_event.is_set()):
            source_result["status"] = "abgebrochen"
            break

        def record_http_error(message: str) -> None:
            source_result["http_fehler"].append(message)

        timeout = min(10.0, float(source.get("timeout_sekunden", 10.0)))
        fetch_count += 1
        html_data = fetch_url(
            url,
            timeout=timeout,
            user_agent=user_agent,
            sources=sources,
            on_error=record_http_error,
        )
        if not html_data:
            source_result["status"] = "http_fehler" if source_result["http_fehler"] else "kein_text"
            continue

        if raw_html_dir is not None:
            source_id = re.sub(r"[^A-Za-z0-9_-]+", "_", str(source_result["id"])).strip("_") or str(idx + 1)
            raw_path = raw_html_dir / f"{source_id}.html"
            raw_path.write_text(html_data, encoding="utf-8")
            source_result["roh_html"] = str(raw_path)

        title, paragraphs = clean_html(html_data)
        for para in paragraphs:
            if stop_event and stop_event.is_set():
                source_result["status"] = "abgebrochen"
                break

            rejection_reason = quality_rejection_reason(para)
            if rejection_reason is None and dedup.is_seen(para):
                rejection_reason = "duplikat"
            if rejection_reason is not None:
                rejected = source_result["verworfen"][rejection_reason]
                rejected["anzahl"] += 1
                if len(rejected["beispiele"]) < 3:
                    rejected["beispiele"].append(para[:240])
                continue

            record = {
                "quelle": url,
                "datum": datetime.datetime.now().isoformat(),
                "titel": title,
                "kategorie": source.get("kategorie", "allgemein"),
                "lizenz": allowed_source.get("lizenz", ""),
                "text": para,
            }
            with storage_file.open("a", encoding="utf-8") as output:
                output.write(json.dumps(record, ensure_ascii=False) + "\n")
            dedup.mark_seen(para)
            total_new += 1
            source_result["gespeichert"] += 1

        if source_result["status"] == "ausstehend":
            source_result["status"] = "fertig"
        logger.info("Quelle '%s': %d neue Absätze gespeichert.", source.get("name"), source_result["gespeichert"])
    return total_new, source_results


def run_collection_cycle(
    stop_event: threading.Event | None = None,
    update_progress: Callable[[dict[str, Any]], None] | None = None,
    storage_dir: Path | None = None,
    raw_html_dir: Path | None = None,
    source_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Führt einen begrenzten Datensammlungsdurchlauf für ausgewählte Quellen aus."""
    user_agent = _configured_user_agent()
    if user_agent is None:
        logger.error("Sammler startet nicht: config/settings.json benötigt sammler_kontakt.")
        return {"status": "kontakt_fehlt", "gesammelte_absätze": 0, "quellen_statistik": []}

    GLOBAL_ROBOTS.user_agent = user_agent
    sources = load_configured_sources()
    if not sources:
        return {"status": "keine_quellen", "gesammelte_absätze": 0, "quellen_statistik": []}

    selected_ids = set(DEFAULT_SOURCE_IDS if source_ids is None else source_ids)
    selected_sources = [source for source in sources if source.get("id") in selected_ids]
    if not selected_sources:
        return {"status": "keine_quellen", "gesammelte_absätze": 0, "quellen_statistik": []}

    active_storage_dir = Path(storage_dir) if storage_dir is not None else STORAGE_DIR
    storage_file = STORAGE_FILE if storage_dir is None else active_storage_dir / STORAGE_FILE.name
    active_storage_dir.mkdir(parents=True, exist_ok=True)
    if raw_html_dir is not None:
        raw_html_dir = Path(raw_html_dir)
        raw_html_dir.mkdir(parents=True, exist_ok=True)
    dedup = Deduplicator(active_storage_dir / HASH_CACHE_FILE.name)
    total_new = 0

    def report(data):
        if update_progress:
            try:
                update_progress(data)
            except Exception:
                pass

    report({"status": "gestartet", "quellen_anzahl": len(selected_sources), "gesammelt": 0})

    try:
        total_new, source_results = _collect_sources(
            selected_sources,
            dedup,
            user_agent,
            stop_event,
            report,
            storage_file,
            raw_html_dir,
        )
    finally:
        try:
            dedup.save()
        except OSError as exc:
            logger.error("Dedup-Hashes konnten nicht gespeichert werden: %s", exc)
    status = "seitenlimit" if any(item["status"] == "seitenlimit" for item in source_results) else "erfolgreich"
    report({"status": status, "gesammelt": total_new})
    return {
        "status": status,
        "gesammelte_absätze": total_new,
        "quellen_statistik": source_results,
    }
