"""TET Sicherheits- & Bestätigungs-Gatekeeper mit zwingendem Undo-Stack.

Regelwerk:
- Löschen, Verschieben, Prozesse beenden, Herunterfahren: IMMER Bestätigung + Undo.
- 'allow_all_pc_actions' darf diese destruktiven Aktionen NIEMALS umgehen.
- Gesten, Plugins und Sprachbefehle dürfen riskante Aktionen nie direkt ausführen.
- Not-Aus (Notbremse) sperrt alle Aktionen sofort.
"""

from __future__ import annotations

import datetime
import json
import logging
from pathlib import Path
from typing import Any, Callable
from runtime_paths import user_data_path
from core.settings_service import read_settings

logger = logging.getLogger("tet.security")

SETTINGS_FILE = user_data_path("einstellungen.json")
APP_SETTINGS_FILE = user_data_path("config", "settings.json")
AUDIT_LOG_FILE = user_data_path("pc_aktionen.log")

# Destruktive Aktionsmuster, die IMMER Bestätigung + Undo verlangen
DESTRUCTIVE_KEYWORDS = {
    "löschen", "loeschen", "delete", "remove", "del", "rm", "unlink",
    "verschieben", "move", "mv", "rename", "umbenennen",
    "bearbeiten", "ändern", "aendern", "überschreiben",
    "prozess beenden", "taskkill", "kill", "terminate", "schließen erzwingen",
    "herunterfahren", "shutdown", "reboot", "neustart", "formatieren",
}


class UndoItem:
    def __init__(self, description: str, rollback_fn: Callable[[], bool]):
        self.description = description
        self.rollback_fn = rollback_fn
        self.timestamp = datetime.datetime.now()


class SecurityManager:
    """Verwaltet Not-Aus, Sicherheitsprüfungen, Bestätigungen und den Undo-Stack."""

    def __init__(self):
        self._emergency_blocked = False
        self._undo_stack: list[UndoItem] = []

    def is_emergency_blocked(self) -> bool:
        """Prüft, ob der globale Not-Aus aktiv ist."""
        return self._emergency_blocked

    def set_emergency_stop(self) -> None:
        """Aktiviert den globalen Not-Aus."""
        self._emergency_blocked = True
        self.audit("not_aus", "aktiviert", "Globaler Not-Aus wurde ausgelöst.")

    def release_emergency_stop(self) -> None:
        """Hebt den Not-Aus nach ausdrücklicher Freigabe wieder auf."""
        self._emergency_blocked = False
        self.audit("not_aus", "freigegeben", "Not-Aus wurde aufgehoben.")

    def is_destructive(self, action: str, command: str = "") -> bool:
        """Ermittelt, ob eine Aktion oder ein Befehl als destruktiv eingestuft wird."""
        combined = f"{action} {command}".casefold()
        return any(keyword in combined for keyword in DESTRUCTIVE_KEYWORDS)

    def is_allow_all_enabled(self) -> bool:
        """Liest die Einstellung zentral und nutzt Legacy-Dateien als Fallback."""
        settings = read_settings(APP_SETTINGS_FILE, SETTINGS_FILE)
        return bool(settings.get("allow_all_pc_actions", False))

    def confirm_action(
        self,
        action: str,
        command: str,
        confirm_callback: Callable[[str, str], bool] | None = None,
        source: str = "ui",
        force: bool = False,
    ) -> tuple[bool, str | None]:
        """Prüft eine Aktion und holt gegebenenfalls eine Bestätigung ein.
        
        Gibt (ist_erlaubt, fehler_nachricht) zurück.
        Mit `force=True` wird immer bestätigt, auch wenn `allow_all_pc_actions`
        gesetzt ist (z. B. bei Workflows, die mehrere Aktionen bündeln).
        """
        # 1. Not-Aus prüfen
        if self._emergency_blocked:
            self.audit(action, "abgelehnt", f"Not-Aus aktiv ({command})")
            return False, "Abgelehnt: Globaler Not-Aus ist aktiv. Nutze /pc sicherheit freigeben."

        destructive = self.is_destructive(action, command)

        # 2. Regel: Gesten, Plugins, Sprachbefehle dürfen riskante Aktionen NIE direkt ausführen
        if source in {"geste", "plugin", "stimme"} and destructive:
            self.audit(action, "abgelehnt", f"Destruktive Aktion über '{source}' blockiert")
            return False, f"Abgelehnt: Destruktive Aktionen dürfen nicht per {source} ausgeführt werden."

        # 3. Regel: allow_all_pc_actions darf destruktive Aktionen NIEMALS umgehen
        allow_all = self.is_allow_all_enabled()
        if not destructive and allow_all and not force:
            self.audit(action, "automatisch bestätigt", command)
            return True, None

        # 4. Wenn keine Bestätigungsfunktion übergeben wurde -> ablehnen
        if confirm_callback is None:
            self.audit(action, "abgelehnt", "Keine Bestätigungsmöglichkeit vorhanden")
            return False, "Abgelehnt: Diese Aktion benötigt eine ausdrückliche Bestätigung."

        # 5. Nutzerinteraktion via Callback
        try:
            genehmigt = bool(confirm_callback(action, command))
        except Exception as exc:
            self.audit(action, "abgelehnt", f"Fehler im Bestätigungs-Dialog: {exc}")
            return False, f"Abgelehnt: Bestätigung fehlgeschlagen ({exc})."

        if not genehmigt:
            self.audit(action, "abgelehnt", f"Vom Nutzer abgelehnt: {command}")
            return False, "Aktion wurde nicht bestätigt."

        self.audit(action, "bestätigt", command)
        return True, None

    def record_undo(self, description: str, rollback_fn: Callable[[], bool]) -> None:
        """Registriert eine Undo-Aktion auf dem Stack."""
        self._undo_stack.append(UndoItem(description, rollback_fn))
        if len(self._undo_stack) > 50:
            self._undo_stack.pop(0)

    def execute_undo(self) -> tuple[bool, str]:
        """Führt die letzte registrierte Undo-Aktion aus."""
        if not self._undo_stack:
            return False, "Keine Aktionen im Undo-Speicher vorhanden."

        item = self._undo_stack.pop()
        try:
            erfolg = item.rollback_fn()
            if erfolg:
                self.audit("undo", "erfolgreich", item.description)
                return True, f"Rückgängig gemacht: {item.description}"
            self.audit("undo", "fehlgeschlagen", item.description)
            return False, f"Undo für '{item.description}' meldete einen Fehler."
        except Exception as exc:
            self.audit("undo", "fehler", f"{item.description}: {exc}")
            return False, f"Undo fehlgeschlagen: {exc}"

    def audit(self, action: str, status: str, details: str) -> None:
        """Schreibt revisionssicher in pc_aktionen.log."""
        eintrag = (
            f"[{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] "
            f"AKTION: {action} | STATUS: {status} | DETAILS: {details}\n"
        )
        try:
            with AUDIT_LOG_FILE.open("a", encoding="utf-8") as f:
                f.write(eintrag)
        except OSError:
            pass


# Globales Singleton
GLOBAL_SECURITY = SecurityManager()
