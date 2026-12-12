"""Feingründige Intent-Erkennung für den TET Auto-Pilot.

Erkennt aus freier Texteingabe (ohne /-Befehl), was der Nutzer möchte,
und gibt ein Intent-Objekt mit Name, Konfidenz (0.0–1.0) und extrahierten
Entitäten zurück. Keine externen KIs, keine Cloud, reine lokale Muster.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


@dataclass
class Intent:
    name: str
    confidence: float  # 0.0 bis 1.0
    entities: dict[str, Any]


# ---------------------------------------------------------------------------
# Muster für PC- und Web-Aktionen (nicht destruktiv)
# ---------------------------------------------------------------------------

PC_START_PATTERNS = [
    r"(?:starte|öffne|öffnen|start|launch)\s+(.+)",
    r"(?:ich möchte|ich will|kannst du)\s+(?:den\s+)?(.+)\s+(?:starten|öffnen|starten)",
]

PC_SEARCH_PATTERNS = [
    r"(?:suche|such nach|google|bing nach)\s+(.+)",
]

WEB_OPEN_PATTERNS = [
    r"(?:öffne|öffnen|gehe zu|surf zu)\s+(?:die\s+)?(?:webseite\s+)?(.+)",
]

IMAGE_PATTERNS = [
    r"(?:erstelle ein bild|bild erstellen|zeichne|male)\s+(?:von\s+)?(.+)",
    r"/bild\s+(.+)",
]

CODE_PATTERNS = [
    r"(?:schreibe|schreib|generiere|erstelle)\s+(?:mir\s+)?(?:ein\s+)?(?:programm|code|skript|funktion)\s+(?:für|zu)\s+(.+)",
    r"/code\s+(.+)",
]

TRAIN_PATTERNS = [
    r"(?:traini|training|trainiere)\s+(?:den\s+)?(rnn|transformer|modell|ki|neurales netz)",
    r"(?:training starten|modell trainieren|ki trainieren)",
]

TEXT_GEN_PATTERNS = [
    r"(?:schreibe|schreib|generiere|erstelle)\s+(?:mir\s+)?(?:einen\s+)?(?:text|artikel|geschichte|brief)\s+(?:über|zu)\s+(.+)",
]

# ---------------------------------------------------------------------------
# Muster für TET Second Brain (Graph)
# ---------------------------------------------------------------------------
GRAPH_SEARCH_PATTERNS = [
    r"(?:suche|such nach|finde|finde im)\s+(?:im\s+)?(?:graphen|second brain)\s+(.+)",
    r"(?:graph\s+suche|graph suche)\s+(.+)",
    r"(?:was steht im|was ist im)\s+graphen\s+(.+)",
]

GRAPH_CREATE_PATTERNS = [
    r"(?:erstelle|erstell|speichere|lege an)\s+(?:eine\s+)?(?:kartei|notiz|eintrag)\s+(?:über|zu|mit)\s+(.+)",
    r"(?:im\s+)?(?:graphen|second brain)\s+(?:eine\s+)?(?:kartei|notiz)\s+(?:über|zu)\s+(.+)",
]

GRAPH_LINK_PATTERNS = [
    r"(?:verbinde|verlinke|verknüpfe|verknupfe)\s+(?:kartei\s+)?(.+)\s+(?:mit|zu)\s+(?:kartei\s+)?(.+)",
    r"(?:im\s+)?(?:graphen|second brain)\s+(?:verbinde|verlinke)\s+(.+)\s+(?:mit|zu)\s+(.+)",
]

GRAPH_LIST_PATTERNS = [
    r"(?:zeige|liste|was ist)\s+(?:alle\s+)?(?:kartei|notiz|cluster)\s+(?:im\s+)?(?:graphen|second brain)",
    r"(?:was ist im|was steht im)\s+graphen",
    r"(?:graphen|liste)\s+(?:anzeigen|anzeige)",
]

QUESTION_PATTERNS = [
    r"^(?:was|wer|wie|wo|wann|warum|welche|welcher|welches)\s+.+\?",
]


def _extract_first_match(patterns: list[str], text: str) -> str | None:
    for pattern in patterns:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            return m.group(1).strip() if m.groups() else m.group(0).strip()
    return None


def _extract_two_groups(patterns: list[str], text: str) -> tuple[str, str] | None:
    for pattern in patterns:
        m = re.search(pattern, text, re.IGNORECASE)
        if m and len(m.groups()) >= 2:
            return m.group(1).strip(), m.group(2).strip()
    return None


# ---------------------------------------------------------------------------
# Öffentliche Erkennung
# ---------------------------------------------------------------------------

SMALLTALK_WORDS = {
    "hallo", "hi", "hey", "moin", "servus", "danke", "dankeschön", "tschüss",
    "tschuess", "ciao", "willkommen", "super", "okay", "ok", "gut", "prima",
    "wer bist du", "was bist du", "wie heißt du", "wie heisst du",
    "bis später", "bis spaeter", "auf wiedersehen",
}

# Bekannte Webseiten-Namen (ohne Protokoll), die als Web-Öffnen erkannt werden
KNOWN_WEB_NAMES = {
    "youtube", "youtube.com", "google", "google.de", "google.com",
    "github", "github.com", "stackoverflow", "stackoverflow.com",
    "wikipedia", "wikipedia.org", "de.wikipedia.org",
    "facebook", "facebook.com", "instagram", "instagram.com",
    "tiktok", "tiktok.com", "x.com", "twitter", "twitter.com",
    "reddit", "reddit.com", "bing", "bing.com", "npm", "npmjs.com",
    "pypi", "pypi.org", "microsoft", "microsoft.com", "twitch", "twitch.tv",
    "chatgpt", "chatgpt.com",
}


def recognize_intent(cleaned: str) -> Intent:
    """Erkennt den Intent einer freien Texteingabe.

    Gibt (name, confidence, entities) zurück.
    """
    lower = cleaned.casefold().strip()
    if not lower:
        return Intent("leer", 1.0, {})

    # --- TET Second Brain (Graph) - vor PC-Intents, da spezifischer ---
    graph_q = _extract_first_match(GRAPH_SEARCH_PATTERNS, lower)
    if graph_q:
        return Intent("graph_suche", 0.85, {"query": graph_q})

    graph_create = _extract_first_match(GRAPH_CREATE_PATTERNS, lower)
    if graph_create:
        return Intent("graph_erstellen", 0.85, {"titel": graph_create})

    graph_link = _extract_two_groups(GRAPH_LINK_PATTERNS, lower)
    if graph_link:
        return Intent("graph_linken", 0.85, {"quelle": graph_link[0], "ziel": graph_link[1]})

    graph_list = _extract_first_match(GRAPH_LIST_PATTERNS, lower)
    if graph_list:
        return Intent("graph_liste", 0.85, {})

    # 1. PC: App starten (bekannte Webseiten werden als web_oeffne erkannt)
    app = _extract_first_match(PC_START_PATTERNS, lower)
    if app:
        if app in KNOWN_WEB_NAMES or "." in app:
            return Intent("web_oeffne", 0.85, {"site": app})
        return Intent("pc_starte_app", 0.85, {"app": app})

    # 2. PC: Suche
    query = _extract_first_match(PC_SEARCH_PATTERNS, lower)
    if query:
        return Intent("pc_suche", 0.90, {"query": query})

    # 3. Webseite öffnen
    site = _extract_first_match(WEB_OPEN_PATTERNS, lower)
    if site:
        return Intent("web_oeffne", 0.85, {"site": site})

    # 4. Bild erstellen
    img = _extract_first_match(IMAGE_PATTERNS, lower)
    if img:
        return Intent("bild_erstelle", 0.90, {"prompt": img})

    # 5. Code generieren
    code_prompt = _extract_first_match(CODE_PATTERNS, lower)
    if code_prompt:
        return Intent("code_generiere", 0.85, {"prompt": code_prompt})

    # 6. Training starten
    modell = _extract_first_match(TRAIN_PATTERNS, lower)
    if modell:
        return Intent("modell_trainiere", 0.90, {"modell": modell})

    # 7. Text generieren
    thema = _extract_first_match(TEXT_GEN_PATTERNS, lower)
    if thema:
        return Intent("text_generiere", 0.85, {"thema": thema})

    # 8. Smalltalk (hohe Konfidenz bei exakten Treffern, Satzzeichen am Ende ignoriert)
    smalltalk_norm = lower.rstrip("?!.,")
    if smalltalk_norm in SMALLTALK_WORDS or any(smalltalk_norm.startswith(w + " ") for w in SMALLTALK_WORDS):
        return Intent("smalltalk", 0.95, {})

    # 9. Wissensfrage (Fragewort + Fragezeichen)
    if any(re.search(p, lower) for p in QUESTION_PATTERNS):
        return Intent("frage_wissen", 0.70, {"frage": cleaned})

    # 10. Allgemeine Aussage / unbekannt
    return Intent("aussage", 0.40, {"text": cleaned})
