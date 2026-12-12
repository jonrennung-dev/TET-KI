"""Robots.txt Parser & Rate-Limiter für den TET-Datensammler.

Stellt sicher, dass:
- Nur Seiten geladen werden, die laut robots.txt für unseren User-Agent erlaubt sind.
- Das konfigurierte Rate-Limit (mindestens 2 Sekunden pro Host) strikt eingehalten wird.
- Anfragen abgebrochen werden können, wenn stop_event gesetzt wird.
"""

from __future__ import annotations

import logging
import threading
import time
import urllib.parse
import urllib.robotparser
import urllib.error
import urllib.request
from typing import Any

logger = logging.getLogger("tet.sammler.robots")

DEFAULT_USER_AGENT = "TET/1.0"
ROBOTS_CACHE_TTL = 24 * 60 * 60


class RobotsAndRateLimiter:
    """Verwaltet robots.txt Caching und Host-Rate-Limiting."""

    def __init__(self, user_agent: str = DEFAULT_USER_AGENT):
        self.user_agent = user_agent
        self._lock = threading.Lock()
        self._parsers: dict[str, tuple[float, urllib.robotparser.RobotFileParser]] = {}
        self._last_access: dict[str, float] = {}

    def get_host(self, url: str) -> str:
        """Extrahiert Scheme und Host aus einer URL."""
        parsed = urllib.parse.urlparse(url)
        return f"{parsed.scheme}://{parsed.netloc}"

    def get_parser(self, url: str, timeout: float = 10.0) -> urllib.robotparser.RobotFileParser | None:
        """Lädt und cacht die robots.txt für den Host der URL."""
        host = self.get_host(url)
        now = time.monotonic()
        with self._lock:
            cached = self._parsers.get(host)
            if cached and now - cached[0] < ROBOTS_CACHE_TTL:
                return cached[1]

        robots_url = f"{host}/robots.txt"
        rp = urllib.robotparser.RobotFileParser()
        rp.set_url(robots_url)
        request = urllib.request.Request(robots_url, headers={"User-Agent": self.user_agent})
        try:
            with urllib.request.urlopen(request, timeout=min(float(timeout), 10.0)) as response:
                status = getattr(response, "status", 200)
                if status in {401, 403}:
                    rp.parse(["User-agent: *", "Disallow: /"])
                    logger.info("Robots.txt für %s liefert HTTP %s; Zugriff gesperrt.", host, status)
                elif status == 404:
                    rp.parse([])
                    logger.info("Robots.txt für %s liefert HTTP 404; Zugriff erlaubt.", host)
                elif status < 200 or status >= 300:
                    logger.warning("Robots.txt für %s liefert HTTP %s; Quelle wird übersprungen.", host, status)
                    return None
                else:
                    body = response.read(512_000)
                    charset = response.headers.get_content_charset() or "utf-8"
                    rp.parse(body.decode(charset, errors="replace").splitlines())
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                rp.parse([])
                logger.info("Robots.txt für %s liefert HTTP 404; Zugriff erlaubt.", host)
            elif exc.code in {401, 403}:
                rp.parse(["User-agent: *", "Disallow: /"])
                logger.info("Robots.txt für %s liefert HTTP %s; Zugriff gesperrt.", host, exc.code)
            else:
                logger.warning("Robots.txt für %s liefert HTTP %s; Quelle wird übersprungen.", host, exc.code)
                return None
        except Exception as exc:
            logger.warning("Robots.txt für %s konnte nicht geladen werden (%s); Quelle wird übersprungen.", host, exc)
            return None

        with self._lock:
            self._parsers[host] = (time.monotonic(), rp)
        return rp

    def can_fetch(self, url: str) -> bool:
        """Prüft, ob der Crawler die URL abrufen darf."""
        try:
            rp = self.get_parser(url)
            if rp is None:
                return False
            return rp.can_fetch(self.user_agent, url)
        except Exception as exc:
            logger.warning("Fehler bei can_fetch für %s: %s", url, exc)
            return False

    def wait_for_rate_limit(
        self,
        url: str,
        min_delay: float = 2.0,
        stop_event: threading.Event | None = None,
    ) -> bool:
        """Wartet, bis das Rate-Limit für den Host abgelaufen ist.
        
        Gibt False zurück, falls während des Wartens das stop_event gesetzt wurde.
        """
        host = self.get_host(url)
        delay = max(2.0, float(min_delay))

        while True:
            if stop_event and stop_event.is_set():
                return False

            with self._lock:
                now = time.monotonic()
                last = self._last_access.get(host, 0.0)
                remaining = delay - (now - last)
                if remaining <= 0:
                    self._last_access[host] = time.monotonic()
                    return True

            # In kleinen Intervallen schlafen, um auf stop_event reagieren zu können
            sleep_chunk = min(0.1, remaining)
            time.sleep(sleep_chunk)


# Globales Singleton für den Sammler
GLOBAL_ROBOTS = RobotsAndRateLimiter()
