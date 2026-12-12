"""
Datenspeicher fuer den Graphen-Ordner (Second Brain).

Speichert und laedt den Graph-Zustand als JSON-Datei lokal auf der Festplatte.
Unterstuetzt automatisches Speichern, Sicherungskopien und Undo/Redo-Snapshots.
Reine Python ohne Qt-Abhaengigkeit.
"""

from __future__ import annotations

import json
import logging
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.graph_model import (
    Card as GraphCard,
    Link,
    Cluster,
    GraphState,
    GraphSettings,
    MAX_CLUSTERS,
)
from runtime_paths import user_data_path

logger = logging.getLogger("tet.graph_storage")

DECK_STATE_FILE = user_data_path("daten", "deck_state.json")
GRAPH_STATE_FILE = user_data_path("daten", "graph_state.json")
BACKUP_DIR = user_data_path("engine_daten", "deck_backups")
GRAPH_BACKUP_DIR = user_data_path("engine_daten", "graph_backups")
MAX_BACKUPS = 5
AUTOSAVE_INTERVAL_MS = 30000  # 30 Sekunden


def graph_state_to_dict(state: GraphState) -> Dict[str, Any]:
    """Wandelt einen GraphState in ein serialisierbares Dict um."""
    return {
        "cards": [c.to_dict() for c in state.cards.values()],
        "links": [l.to_dict() for l in state.links.values()],
        "clusters": [cl.to_dict() for cl in state.clusters.values()],
        "settings": state.settings.to_dict(),
        "scene_reset_count": state.scene_reset_count,
        "last_modified": state.last_modified,
    }


def graph_state_from_dict(d: Dict[str, Any]) -> GraphState:
    """Erzeugt einen GraphState aus einem serialisierten Dict."""
    state = GraphState()
    for c in d.get("cards", []):
        card = GraphCard.from_dict(c)
        state.add_card(card)
    for l in d.get("links", []):
        link = Link.from_dict(l)
        state.add_link(link)
    for cl in d.get("clusters", []):
        cluster = Cluster.from_dict(cl)
        state.add_cluster(cluster)
    if "settings" in d:
        state.settings = GraphSettings.from_dict(d["settings"])
    state.scene_reset_count = d.get("scene_reset_count", 0)
    state.last_modified = d.get("last_modified", state.last_modified)
    return state


def save_graph_state(state: GraphState, filepath: Path = GRAPH_STATE_FILE) -> None:
    """Speichert den GraphState in einer JSON-Datei."""
    filepath.parent.mkdir(parents=True, exist_ok=True)
    data = graph_state_to_dict(state)
    # Backup vor dem Überschreiben anlegen
    if filepath.exists():
        _create_backup(filepath, GRAPH_BACKUP_DIR)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    logger.info("Graph-Zustand gespeichert: %s", filepath)


def load_graph_state(filepath: Path = GRAPH_STATE_FILE) -> GraphState:
    """Laedt einen GraphState aus einer JSON-Datei."""
    if not filepath.exists():
        return GraphState()
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    return graph_state_from_dict(data)


def _create_backup(filepath: Path, backup_dir: Path) -> None:
    """Erstellt eine Zeitstempel-Sicherungskopie einer Datei."""
    backup_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_name = f"{filepath.stem}_{ts}{filepath.suffix}"
    shutil.copy2(filepath, backup_dir / backup_name)
    _rotate_backups(backup_dir, filepath.stem)


def _rotate_backups(backup_dir: Path, stem: str) -> None:
    """Behält nur die neuesten MAX_BACKUPS-Sicherungen."""
    backups = sorted(
        backup_dir.glob(f"{stem}_*"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for old in backups[MAX_BACKUPS:]:
        try:
            old.unlink()
        except OSError:
            pass


def list_backups(backup_dir: Path = GRAPH_BACKUP_DIR) -> List[Path]:
    """Gibt alle verfügbaren Sicherungen sortiert zurück."""
    if not backup_dir.exists():
        return []
    return sorted(backup_dir.glob("graph_state_*"), key=lambda p: p.stat().st_mtime, reverse=True)


def restore_from_backup(backup_path: Path, target: Path = GRAPH_STATE_FILE) -> GraphState:
    """Stellt den Graph-Zustand aus einer Sicherung wieder her."""
    state = load_graph_state(backup_path)
    save_graph_state(state, target)
    return state


class UndoRedoManager:
    """Verwaltet Undo/Redo-Snapshots des Graph-Zustands."""

    def __init__(self, max_steps: int = 50) -> None:
        self.max_steps = max_steps
        self._stack: List[GraphState] = []
        self._index = -1

    def push(self, state: GraphState) -> None:
        """Speichert einen neuen Zustand und verwirft alle Redo-Einträge."""
        # Tiefkopie über Serialisierung
        import copy
        snapshot = copy.deepcopy(state)
        # Einträge nach dem aktuellen Index verwerfen
        self._stack = self._stack[: self._index + 1]
        self._stack.append(snapshot)
        if len(self._stack) > self.max_steps:
            self._stack = self._stack[-self.max_steps:]
        self._index = len(self._stack) - 1

    def undo(self, state: GraphState) -> Optional[GraphState]:
        """Gibt den vorherigen Zustand zurück oder None."""
        if self._index <= 0:
            return None
        self._index -= 1
        import copy
        return copy.deepcopy(self._stack[self._index])

    def redo(self, state: GraphState) -> Optional[GraphState]:
        """Gibt den nächsten Zustand zurück oder None."""
        if self._index >= len(self._stack) - 1:
            return None
        self._index += 1
        import copy
        return copy.deepcopy(self._stack[self._index])

    def can_undo(self) -> bool:
        return self._index > 0

    def can_redo(self) -> bool:
        return self._index < len(self._stack) - 1
