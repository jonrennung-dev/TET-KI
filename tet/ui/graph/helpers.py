"""Reine Hilfsfunktionen für den Wissensgraphen.

Dieses Modul enthält keine UI-Klassen, sondern nur:
- Textnormalisierung und -ähnlichkeit (keine KI)
- Find-Funktionen für ähnliche/Waisen/duplikate Notizen
- Ordner-Import-Logik (``import_folder_as_cluster``)

Alle Funktionen arbeiten auf ``core.graph_model.GraphState`` und
``core.graph_storage``-Typen und sind leicht unittestbar.
"""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Callable, Optional

from core.graph_model import Card, Cluster, GraphState, Link, new_id
from core.graph_storage import MAX_CLUSTERS
from .items import CLUSTER_PALETTE, DEFAULT_CLUSTER_RADIUS, FILE_TYPE_COLORS

__all__ = [
    "_normalize_text",
    "_text_similarity",
    "find_similar_cards",
    "find_orphan_cards",
    "find_uncategorized_cards",
    "find_duplicate_cards",
    "import_folder_as_cluster",
    "file_color_for",
    "_folder_import_files",
    "FOLDER_TEXT_SUFFIXES",
    "FOLDER_IGNORED_DIRS",
    "MAX_IMPORTED_TEXT_BYTES",
]


FOLDER_TEXT_SUFFIXES: frozenset[str] = frozenset({
    ".c", ".cc", ".cpp", ".cs", ".css", ".csv", ".go", ".h", ".html",
    ".ini", ".java", ".js", ".json", ".jsonl", ".kt", ".log", ".md",
    ".php", ".ps1", ".py", ".rb", ".rs", ".sh", ".sql", ".swift", ".toml",
    ".ts", ".tsx", ".txt", ".xml", ".yaml", ".yml",
})

FOLDER_IGNORED_DIRS: frozenset[str] = frozenset({".git", "__pycache__", ".venv", "venv", "node_modules"})

MAX_IMPORTED_TEXT_BYTES: int = 256_000


def _normalize_text(text: str) -> str:
    """Normalisiert Text für Vergleiche (klein, ohne Satzzeichen)."""
    if not text:
        return ""
    text = text.lower()
    text = re.sub(r"[^a-zA-Z0-9äöüß\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _text_similarity(a: str, b: str) -> float:
    """Berechnet eine einfache Textähnlichkeit (0.0 bis 1.0, keine KI)."""
    if not a or not b:
        return 0.0
    wa = set(_normalize_text(a).split())
    wb = set(_normalize_text(b).split())
    if not wa or not wb:
        return 0.0
    intersection = len(wa & wb)
    union = len(wa | wb)
    return intersection / union if union else 0.0


def find_similar_cards(state: GraphState, card_id: str, threshold: float = 0.5) -> list[tuple[str, float]]:
    """Findet ähnliche Notizen anhand von Titel/Inhalt (einfacher Textvergleich)."""
    card = state.cards.get(card_id)
    if not card:
        return []
    results: list[tuple[str, float]] = []
    for other_id, other in state.cards.items():
        if other_id == card_id:
            continue
        sim_title = _text_similarity(card.title, other.title)
        sim_body = _text_similarity(card.body, other.body)
        sim = max(sim_title, sim_body)
        if sim >= threshold:
            results.append((other_id, sim))
    results.sort(key=lambda x: -x[1])
    return results


def find_orphan_cards(state: GraphState) -> list[str]:
    """Findet Notizen ohne Verbindungen."""
    return [
        cid for cid, c in state.cards.items()
        if not any(l.source_id == cid or l.target_id == cid for l in state.links.values())
    ]


def find_uncategorized_cards(state: GraphState) -> list[str]:
    """Findet Notizen ohne Clusterzuordnung."""
    return [cid for cid, c in state.cards.items() if not c.cluster_id]


def find_duplicate_cards(
    state: GraphState, threshold: float = 0.8
) -> list[tuple[str, str, float]]:
    """Findet potenzielle Duplikate (nur Vorschläge, keine automatische Aktion)."""
    dupes: list[tuple[str, str, float]] = []
    ids = list(state.cards.keys())
    for i, id1 in enumerate(ids):
        for id2 in ids[i + 1:]:
            c1 = state.cards[id1]
            c2 = state.cards[id2]
            sim_title = _text_similarity(c1.title, c2.title)
            sim_body = _text_similarity(c1.body, c2.body)
            sim = max(sim_title, sim_body)
            if sim >= threshold:
                dupes.append((id1, id2, sim))
    dupes.sort(key=lambda x: -x[2])
    return dupes


def _folder_import_files(root: Path, excluded: set[str]) -> list[Path]:
    """Listet alle importierbaren Dateien unterhalb von ``root`` auf."""
    excluded_paths = {Path(value).as_posix().strip("/") for value in excluded}
    files: list[Path] = []
    for path in root.rglob("*"):
        if path.is_symlink() or not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        relative_parts = Path(relative).parts
        if FOLDER_IGNORED_DIRS.intersection(relative_parts):
            continue
        if any(relative == item or relative.startswith(item + "/") for item in excluded_paths):
            continue
        files.append(path)
    return sorted(files, key=lambda path: path.relative_to(root).as_posix().casefold())


def file_color_for(path: Path) -> str:
    """Gibt eine dateityp-spezifische Farbe für einen Datei-Punkt zurück."""
    suffix = path.suffix.casefold()
    return FILE_TYPE_COLORS.get(suffix, FILE_TYPE_COLORS[""])


def import_folder_as_cluster(
    state: GraphState,
    root_path: str | Path,
    excluded: set[str] | None = None,
    progress_callback: Callable[[int, int, str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[Cluster, Card, list[Card]] | None:
    """Importiert einen Ordner als Cluster mit einem direkt verknüpften Knoten je Datei."""
    root = Path(root_path).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"Kein gültiger Ordner: {root}")
    if not state.can_add_cluster():
        raise ValueError(f"Maximal {MAX_CLUSTERS} Cluster erlaubt.")

    files = _folder_import_files(root, excluded or set())
    cluster_index = len(state.clusters)
    cluster = Cluster(
        id=new_id(),
        name=root.name,
        color=CLUSTER_PALETTE[cluster_index % len(CLUSTER_PALETTE)],
    )
    cluster.x = (cluster_index % 3) * 850.0
    cluster.y = (cluster_index // 3) * 750.0
    last_file_radius = 45.0 + 32.0 * math.sqrt(max(1, len(files)))
    cluster.radius = max(DEFAULT_CLUSTER_RADIUS, last_file_radius + 45.0)
    folder_node = Card(
        id=new_id(),
        title=root.name,
        body=f"Ordner mit {len(files)} Dateien.",
        cluster_id=cluster.id,
        x=cluster.x,
        y=cluster.y,
        color="#f8fafc",
        label="ORDNER",
        tags=["Ordner"],
        source_path=str(root),
    )

    file_nodes = []
    total = len(files)
    for index, path in enumerate(files):
        if cancelled and cancelled():
            return None
        relative_path = path.relative_to(root).as_posix()
        body = ""
        try:
            if path.suffix.casefold() in FOLDER_TEXT_SUFFIXES:
                if path.stat().st_size <= MAX_IMPORTED_TEXT_BYTES:
                    body = path.read_text(encoding="utf-8", errors="replace")
                else:
                    body = f"Datei nicht eingebettet ({path.stat().st_size} Bytes)."
        except OSError as error:
            body = f"Datei konnte nicht gelesen werden: {error}"

        angle = index * 2.399963229728653
        radius = 45.0 + 24.0 * math.sqrt(index + 1)
        suffix = path.suffix.lstrip(".").upper()
        file_nodes.append(Card(
            id=new_id(),
            title=path.name,
            body=body,
            cluster_id=cluster.id,
            x=cluster.x + math.cos(angle) * radius,
            y=cluster.y + math.sin(angle) * radius,
            color=file_color_for(path),
            label=suffix[:8] or "DATEI",
            tags=[suffix.casefold()] if suffix else ["datei"],
            source_path=str(path.resolve()),
            size="klein",
        ))
        if progress_callback:
            progress_callback(index + 1, total, relative_path)

    if cancelled and cancelled():
        return None

    state.add_cluster(cluster)
    state.add_card(folder_node)
    for card in file_nodes:
        state.add_card(card)
        state.add_link(Link(
            id=new_id(),
            source_id=folder_node.id,
            target_id=card.id,
            relation_type="gehört_zu",
        ))
    return cluster, folder_node, file_nodes