"""
TET Graphfenster - interaktive Wissensgraphen-Ansicht (Second Brain).

Ein eigenständiges PySide6-Fenster mit:
- QGraphicsView-Canvas: Cluster als farbige Inseln, Notizen als leuchtende Knoten,
  Verbindungen als dezente Linien.
- Zoom (Mausrad), Verschieben (leere Fläche ziehen), Mini-Map, Fokusmodus.
- Seitenbereiche: Clusterliste links, Notiz-Editor rechts.
- Menüs und Kontextmenüs für Cluster- und Notizverwaltung.
- Ordnerimport: jeder ausgewählte Ordner wird ein Cluster.

Völlig ohne KI. Alle Daten lokal in daten/graph_state.json.
"""

from __future__ import annotations
import re

import copy
import json
import math
import os
import shutil
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional
from typing import Callable

from PySide6.QtCore import (
    QPointF,
    QRectF,
    Qt,
    QTimer,
    Signal,
    QUrl,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QPainter,
    QPen,
    QDesktopServices,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsLineItem,
    QGraphicsScene,
    QGraphicsTextItem,
    QGraphicsView,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QMenu,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QProgressBar,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
    QTabWidget,
)

from core.graph_model import (
    Card,
    Link,
    Cluster,
    GraphState,
    GraphSettings,
    MAX_CLUSTERS,
    new_id,
    now_ts,
)
from core.graph_storage import (
    save_graph_state,
    load_graph_state,
    list_backups,
    restore_from_backup,
    UndoRedoManager,
    GRAPH_STATE_FILE,
    GRAPH_BACKUP_DIR,
    AUTOSAVE_INTERVAL_MS,
)

# ---------------------------------------------------------------- Design-Tokens

BG_COLOR = QColor("#0a0f1c")
CLUSTER_GLOW = QColor("#1e293b")
TEXT_COLOR = QColor("#e2e8f0")
MUTED_COLOR = QColor("#94a3b8")
EDGE_COLOR = QColor("#334155")
EDGE_SELECTED_COLOR = QColor("#38bdf8")
NODE_BORDER = QColor("#cbd5e1")
GRID_SIZE = 20.0


# ---------------------------------------------------------------- Farbpaletten
CLUSTER_PALETTES = {
    "Standard": [
        "#a78bfa", "#38bdf8", "#22c55e", "#f59e0b", "#ef4444",
        "#c084fc", "#06b6d4", "#84cc16", "#f97316", "#ec4899",
    ],
    "Violett-Töne": [
        "#8b5cf6", "#a78bfa", "#c084fc", "#d8b4fe", "#e9d5ff",
        "#6d28d9", "#5b21b6", "#4c1d95", "#7e22ce", "#9333ea",
    ],
    "Blau-Töne": [
        "#38bdf8", "#0ea5e9", "#0284c7", "#0369a1", "#075985",
        "#7dd3fc", "#bae6fd", "#bfdbfe", "#eff6ff", "#0f172a",
    ],
    "Grün-Töne": [
        "#22c55e", "#4ade80", "#86efac", "#dcfce7", "#ecfdf5",
        "#16a34a", "#15803d", "#166534", "#14532d", "#065f46",
    ],
    "Orange-Töne": [
        "#f97316", "#fb923c", "#fdba74", "#fed7aa", "#fff7ed",
        "#ea580c", "#c2410c", "#9a3412", "#7c2d12", "#451a03",
    ],
    "Neon-Töne": [
        "#22d3ee", "#a3e635", "#facc15", "#f472b6", "#818cf8",
        "#06b6d4", "#84cc16", "#eab308", "#ec4899", "#6366f1",
    ],
    "Erd-Töne": [
        "#d97706", "#b45309", "#92400e", "#78350f", "#451a03",
        "#a16207", "#854d0e", "#713f12", "#57310c", "#3e2723",
    ],
    "Pastell-Töne": [
        "#fbcfe8", "#bfdbfe", "#d7f4f7", "#dcfce7", "#fef3c7",
        "#f9a8d4", "#c7bdfe", "#c4f2f5", "#bbf7d0", "#fde68a",
    ],
}


# ---------------------------------------------------------------- Einfache Textähnlichkeit (keine KI)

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


def find_similar_cards(state, card_id: str, threshold: float = 0.5) -> list[tuple[str, float]]:
    """Findet ähnliche Notizen anhand von Titel/Inhalt (einfacher Textvergleich)."""
    card = state.cards.get(card_id)
    if not card:
        return []
    results = []
    for other_id, other in state.cards.items():
        if other_id == card_id:
            continue
        # Vergleiche Titel und Inhalt
        sim_title = _text_similarity(card.title, other.title)
        sim_body = _text_similarity(card.body, other.body)
        sim = max(sim_title, sim_body)
        if sim >= threshold:
            results.append((other_id, sim))
    results.sort(key=lambda x: -x[1])
    return results


def find_orphan_cards(state) -> list[str]:
    """Findet Notizen ohne Verbindungen."""
    return [cid for cid, c in state.cards.items()
            if not any(l.source_id == cid or l.target_id == cid for l in state.links.values())]


def find_uncategorized_cards(state) -> list[str]:
    """Findet Notizen ohne Clusterzuordnung."""
    return [cid for cid, c in state.cards.items() if not c.cluster_id]


def find_duplicate_cards(state, threshold: float = 0.8) -> list[tuple[str, str, float]]:
    """Findet potenzielle Duplikate (nur Vorschläge, keine automatische Aktion)."""
    dupes = []
    ids = list(state.cards.keys())
    for i, id1 in enumerate(ids):
        for id2 in ids[i+1:]:
            c1 = state.cards[id1]
            c2 = state.cards[id2]
            sim_title = _text_similarity(c1.title, c2.title)
            sim_body = _text_similarity(c1.body, c2.body)
            sim = max(sim_title, sim_body)
            if sim >= threshold:
                dupes.append((id1, id2, sim))
    dupes.sort(key=lambda x: -x[2])
    return dupes


FOLDER_TEXT_SUFFIXES = {
    ".c", ".cc", ".cpp", ".cs", ".css", ".csv", ".go", ".h", ".html",
    ".ini", ".java", ".js", ".json", ".jsonl", ".kt", ".log", ".md",
    ".php", ".ps1", ".py", ".rb", ".rs", ".sh", ".sql", ".swift", ".toml",
    ".ts", ".tsx", ".txt", ".xml", ".yaml", ".yml",
}
FOLDER_IGNORED_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules"}
MAX_IMPORTED_TEXT_BYTES = 256_000


def _folder_import_files(root: Path, excluded: set[str]) -> list[Path]:
    excluded_paths = {Path(value).as_posix().strip("/") for value in excluded}
    files = []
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
            size="klein",  # kleinere Datei-Punkte wie im Referenzbild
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

# ---------------------------------------------------------------- Grafik-Items


class EdgeItem(QGraphicsLineItem):
    """Eine Verbindung zwischen zwei Notizen-Knoten, farbig nach Quell-Knoten."""

    def __init__(self, link: Link, source_pos: QPointF, target_pos: QPointF, color: str | None = None) -> None:
        super().__init__()
        self.link_id = link.id
        self.relation_type = link.relation_type
        self.setLine(source_pos.x(), source_pos.y(), target_pos.x(), target_pos.y())
        edge_color = QColor(color) if color else EDGE_COLOR
        edge_color.setAlpha(90)  # dezent, wie im Referenzbild
        self.setPen(QPen(edge_color, 1.2))
        self.setZValue(-1)
        self.setAcceptHoverEvents(True)
        self._hovered = False
        self._base_color = edge_color

    def set_hovered(self, hovered: bool) -> None:
        self._hovered = hovered
        color = EDGE_SELECTED_COLOR if hovered else self._base_color
        width = 2.0 if hovered else 1.2
        self.setPen(QPen(color, width))

    def update_position(self, source_pos: QPointF, target_pos: QPointF) -> None:
        self.setLine(source_pos.x(), source_pos.y(), target_pos.x(), target_pos.y())


class NodeItem(QGraphicsEllipseItem):
    """Ein Notizen-Knoten (leuchtender Punkt) im Graphen."""

    def __init__(self, card: Card, cluster_color: str) -> None:
        self.card_id = card.id
        self._card_color = card.color
        self._node_radius = NODE_RADIUS_SMALL if card.size == "klein" else NODE_RADIUS
        super().__init__(-self._node_radius, -self._node_radius, self._node_radius * 2, self._node_radius * 2)
        self.setBrush(QColor(card.color))
        self.setPen(QPen(NODE_BORDER, 1.2 if card.size == "klein" else 1.5))
        self.setFlag(QGraphicsItem.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.ItemSendsGeometryChanges, True)
        self.setAcceptHoverEvents(True)
        self.setZValue(10)
        # Leucht-Aura um jeden Punkt (wie im Referenzbild)
        _glow = QGraphicsDropShadowEffect()
        _glow.setBlurRadius(10 if card.size == "klein" else 14)
        _glow.setColor(QColor(card.color))
        _glow.setOffset(0, 0)
        self.setGraphicsEffect(_glow)
        self.position_changed_callback: Optional[Callable[[str, QPointF], None]] = None
        self._label_item: Optional[QGraphicsTextItem] = None
        self._label_shown = False
        self._create_label(card.title)

    def itemChange(self, change, value):
        result = super().itemChange(change, value)
        if change == QGraphicsItem.ItemPositionHasChanged and self.position_changed_callback:
            self.position_changed_callback(self.card_id, value)
        return result

    def _create_label(self, title: str) -> None:
        self._label_item = QGraphicsTextItem(title, self)
        self._label_item.setDefaultTextColor(TEXT_COLOR)
        font = QFont("Segoe UI", 7 if self._node_radius == NODE_RADIUS_SMALL else 8)
        self._label_item.setFont(font)
        self._label_item.setPos(-self._node_radius - 2, -self._node_radius - 14)
        self._label_item.setVisible(False)

    def set_label_visible(self, visible: bool) -> None:
        self._label_shown = visible
        if self._label_item:
            self._label_item.setVisible(visible and self.isSelected())

    def hoverEnterEvent(self, event) -> None:
        self.setBrush(QColor(self._card_color).lighter(130))
        self.setPen(QPen(TEXT_COLOR, 2.0))
        self.set_rect(NODE_RADIUS_LARGE if self._node_radius == NODE_RADIUS else NODE_RADIUS)
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event) -> None:
        self.setBrush(QColor(self._card_color))
        self.setPen(QPen(NODE_BORDER, 1.2 if self._node_radius == NODE_RADIUS_SMALL else 1.5))
        self.set_rect(self._node_radius)
        super().hoverLeaveEvent(event)

    def set_rect(self, radius: float) -> None:
        self.setRect(-radius, -radius, radius * 2, radius * 2)


class ClusterItem(QGraphicsEllipseItem):
    """Eine Cluster-Insel als farbige, leuchtende Ellipse."""

    def __init__(self, cluster: Cluster) -> None:
        r = cluster.radius
        super().__init__(-r, -r, r * 2, r * 2)
        self.cluster_id = cluster.id
        self._cluster_color = QColor(cluster.color)
        self.setZValue(5)
        self.setAcceptHoverEvents(True)
        self._label_item: Optional[QGraphicsTextItem] = None
        self._count_item: Optional[QGraphicsTextItem] = None
        self._hovered = False
        self._locked = cluster.locked
        self._apply_style()
        self._create_labels(cluster.name, 0)
        # Weicher Glow-Halo um die Cluster-Insel (wie im Referenzbild)
        _halo = QGraphicsDropShadowEffect()
        _halo.setBlurRadius(46)
        _halo.setColor(QColor(cluster.color))
        _halo.setOffset(0, 0)
        self.setGraphicsEffect(_halo)

    def _create_labels(self, name: str, count: int) -> None:
        self._label_item = QGraphicsTextItem(name, self)
        self._label_item.setDefaultTextColor(TEXT_COLOR)
        font = QFont("Segoe UI", 11, QFont.Weight.Bold)
        self._label_item.setFont(font)
        br = self._label_item.boundingRect()
        self._label_item.setPos(-br.width() / 2, -br.height() / 2 - 6)

        self._count_item = QGraphicsTextItem(str(count), self)
        self._count_item.setDefaultTextColor(MUTED_COLOR)
        font2 = QFont("Segoe UI", 8)
        self._count_item.setFont(font2)
        br2 = self._count_item.boundingRect()
        self._count_item.setPos(-br2.width() / 2, br.height() / 2 + 4)

    def _apply_style(self) -> None:
        color = QColor(self._cluster_color)
        fill = QColor(color)
        fill.setAlpha(38 if self._hovered else 22)
        outline = QColor(color)
        outline.setAlpha(210 if self._hovered else 118)
        pen_style = Qt.DashLine if self._locked else Qt.SolidLine
        self.setBrush(fill)
        self.setPen(QPen(outline, 1.8 if self._hovered else 1.2, pen_style))

    def update_count(self, count: int) -> None:
        if self._count_item:
            self._count_item.setPlainText(str(count))

    def set_name(self, name: str) -> None:
        if self._label_item:
            self._label_item.setPlainText(name)
            br = self._label_item.boundingRect()
            self._label_item.setPos(-br.width() / 2, -br.height() / 2 - 6)

    def set_hovered(self, hovered: bool) -> None:
        self._hovered = hovered
        self._apply_style()

    def set_locked(self, locked: bool) -> None:
        self._locked = locked
        self._apply_style()

    def hoverEnterEvent(self, event) -> None:
        self.set_hovered(True)
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event) -> None:
        self.set_hovered(False)
        super().hoverLeaveEvent(event)

# 39 unterscheidbare Clusterfarben (Marineblau/Schwarz-Design)
CLUSTER_PALETTE = [
    "#38bdf8", "#8b5cf6", "#f59e0b", "#10b981", "#ef4444",
    "#ec4899", "#14b8a6", "#f97316", "#6366f1", "#84cc16",
    "#06b6d4", "#d946ef", "#22c55e", "#fbbf24", "#a855f7",
    "#0ea5e9", "#848484", "#10b981", "#f59e0b", "#ef4444",
    "#a855f7", "#0ea5e9", "#8b5cf6", "#f97316", "#14b8a6",
    "#6366f1", "#d946ef", "#84cc16", "#38bdf8", "#848484",
    "#10b981", "#ef4444", "#a855f7", "#0ea5e9", "#f59e0b",
    "#ec4899", "#6366f1", "#22c55e", "#14b8a6", "#8b5cf6",
    "#d946ef",
]

DEFAULT_CLUSTER_RADIUS = 260.0
NODE_RADIUS = 7.0
NODE_RADIUS_LARGE = 11.0
NODE_RADIUS_SMALL = 4.0
MIN_ZOOM = 0.2
MAX_ZOOM = 3.0
ZOOM_STEP = 1.15
GRID_SIZE = 20.0

# ---------------------------------------------------------------- Dateityp-Farben für Datei-Punkte
FILE_TYPE_COLORS: dict[str, str] = {
    # Code / Skripte
    ".py": "#f59e0b", ".js": "#f59e0b", ".ts": "#f59e0b", ".tsx": "#f59e0b", ".jsx": "#f59e0b",
    ".java": "#f59e0b", ".c": "#f59e0b", ".h": "#f59e0b", ".cpp": "#f59e0b", ".cs": "#f59e0b",
    ".go": "#f59e0b", ".rs": "#f59e0b", ".php": "#f59e0b", ".rb": "#f59e0b", ".swift": "#f59e0b",
    ".kt": "#f59e0b", ".sql": "#f59e0b", ".sh": "#f59e0b", ".ps1": "#f59e0b",
    # Dokumente / Text
    ".md": "#22c55e", ".txt": "#22c55e", ".rst": "#22c55e", ".org": "#22c55e",
    ".pdf": "#ef4444", ".doc": "#ef4444", ".docx": "#ef4444",
    # Daten / Konfig
    ".json": "#38bdf8", ".yaml": "#38bdf8", ".yml": "#38bdf8", ".toml": "#38bdf8",
    ".ini": "#38bdf8", ".cfg": "#38bdf8", ".xml": "#38bdf8", ".csv": "#38bdf8", ".tsv": "#38bdf8",
    # Bilder / Medien
    ".png": "#ec4899", ".jpg": "#ec4899", ".jpeg": "#ec4899", ".gif": "#ec4899",
    ".svg": "#ec4899", ".webp": "#ec4899", ".ico": "#ec4899",
    ".mp3": "#a78bfa", ".wav": "#a78bfa", ".ogg": "#a78bfa", ".flac": "#a78bfa",
    ".mp4": "#8b5cf6", ".mov": "#8b5cf6", ".avi": "#8b5cf6", ".mkv": "#8b5cf6",
    # Archive
    ".zip": "#84cc16", ".tar": "#84cc16", ".gz": "#84cc16", ".7z": "#84cc16", ".rar": "#84cc16",
    # Sonstige / unbekannt
    "": "#64748b",
}


def file_color_for(path: Path) -> str:
    """Gibt eine dateityp-spezifische Farbe für einen Datei-Punkt zurück."""
    suffix = path.suffix.casefold()
    return FILE_TYPE_COLORS.get(suffix, FILE_TYPE_COLORS[""])


# ---------------------------------------------------------------- GraphCanvas


class GraphCanvas(QGraphicsView):
    """Zeichenflaeche: Cluster, Notizen, Verbindungen, Zoom, Pan."""

    node_double_clicked = Signal(str)
    node_right_clicked = Signal(str, QPointF)
    cluster_right_clicked = Signal(str, QPointF)
    background_double_clicked = Signal(QPointF)
    background_right_clicked = Signal(QPointF)
    selection_changed = Signal(list)

    def __init__(self, state: GraphState, parent=None) -> None:
        super().__init__(parent)
        self.state = state
        self._scene = QGraphicsScene()
        self._scene.setSceneRect(-4000, -4000, 8000, 8000)
        self.setScene(self._scene)
        self.setRenderHint(QPainter.Antialiasing)
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        self.setCacheMode(QGraphicsView.CacheBackground)
        self.setViewportUpdateMode(QGraphicsView.SmartViewportUpdate)
        self.setOptimizationFlags(
            QGraphicsView.DontSavePainterState | QGraphicsView.DontAdjustForAntialiasing
        )
        self.setBackgroundBrush(QBrush(BG_COLOR))
        self.setDragMode(QGraphicsView.RubberBandDrag)

        self._zoom = 1.0
        self._panning = False
        self._pan_start = QPointF()
        self._last_scene_pos = QPointF()

        self._cluster_items: dict = {}
        self._node_items: dict = {}
        self._edge_items: dict = {}
        self._link_from_node: Optional[str] = None

        self._mini_map: Optional[QGraphicsView] = None
        self._show_labels = True
        self._focus_cluster_id: Optional[str] = None

        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)

        self._rebuild()

    # ---------------------------------------------------------------- Aufbau

    def _rebuild(self) -> None:
        """Zeichnet den gesamten Graphen neu (Cluster, Notizen, Verbindungen)."""
        self._scene.clear()
        self._cluster_items.clear()
        self._node_items.clear()
        self._edge_items.clear()

        for cluster in self.state.clusters.values():
            if not cluster.visible:
                continue
            item = ClusterItem(cluster)
            item.setPos(cluster.x, cluster.y)
            self._scene.addItem(item)
            self._cluster_items[cluster.id] = item

        for card in self.state.cards.values():
            cluster = self.state.clusters.get(card.cluster_id) if card.cluster_id else None
            cluster_color = cluster.color if cluster else "#6366f1"
            node = NodeItem(card, cluster_color)
            node.setPos(card.x, card.y)
            self._scene.addItem(node)
            self._node_items[card.id] = node
            node.position_changed_callback = self._node_position_changed

        for link in self.state.links.values():
            src_node = self._node_items.get(link.source_id)
            tgt_node = self._node_items.get(link.target_id)
            if src_node is None or tgt_node is None:
                continue
            edge_color = src_node._card_color if hasattr(src_node, "_card_color") else None
            edge = EdgeItem(link, src_node.pos(), tgt_node.pos(), color=edge_color)
            self._scene.addItem(edge)
            self._edge_items[link.id] = edge

        for edge in self._edge_items.values():
            edge.setZValue(-1)

        self._update_node_labels()
        self._update_counts()

    def _node_position_changed(self, card_id: str, position: QPointF) -> None:
        card = self.state.cards.get(card_id)
        if card is None:
            return
        card.x = position.x()
        card.y = position.y()
        card.modified_at = now_ts()
        self.state.last_modified = card.modified_at
        for link in self.state.links_for_card(card_id):
            source = self._node_items.get(link.source_id)
            target = self._node_items.get(link.target_id)
            edge = self._edge_items.get(link.id)
            if source and target and edge:
                edge.update_position(source.pos(), target.pos())

    def _update_node_labels(self) -> None:
        show = self._show_labels and self._zoom >= 0.7
        for node in self._node_items.values():
            node.set_label_visible(show)

    def _update_counts(self) -> None:
        for cid, item in self._cluster_items.items():
            cnt = len(self.state.cards_in_cluster(cid))
            item.update_count(cnt)

    def set_zoom(self, factor: float) -> None:
        factor = max(MIN_ZOOM, min(MAX_ZOOM, factor))
        if abs(factor - self._zoom) < 0.001:
            return
        self._zoom = factor
        self.resetTransform()
        self.scale(factor, factor)
        self._update_node_labels()
        self.state.settings.zoom_factor = factor

    def zoom_in(self) -> None:
        self.set_zoom(self._zoom * ZOOM_STEP)

    def zoom_out(self) -> None:
        self.set_zoom(self._zoom / ZOOM_STEP)

    def zoom_reset(self) -> None:
        self.set_zoom(1.0)

    def set_mini_map(self, view: QGraphicsView) -> None:
        self._mini_map = view

    def _scene_pos(self, view_pos: QPointF) -> QPointF:
        return self.mapToScene(view_pos.toPoint())
    # ---------------------------------------------------------------- Maus-Eingabe

    def wheelEvent(self, event) -> None:
        if event.modifiers() & Qt.ControlModifier:
            delta = event.angleDelta().y()
            factor = ZOOM_STEP if delta > 0 else 1.0 / ZOOM_STEP
            self.set_zoom(self._zoom * factor)
            event.accept()
        else:
            super().wheelEvent(event)

    def mousePressEvent(self, event) -> None:
        scene_pos = self._scene_pos(event.position())
        item = self.itemAt(event.position().toPoint())

        if event.button() == Qt.LeftButton:
            if isinstance(item, NodeItem):
                self._link_from_node = item.card_id
                self._panning = False
                event.accept()
                return
            if isinstance(item, ClusterItem):
                self._panning = False
                event.accept()
                return
            self._panning = True
            self._pan_start = event.position()
            self._last_scene_pos = scene_pos
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
            return

        if event.button() == Qt.RightButton:
            if isinstance(item, NodeItem):
                self.node_right_clicked.emit(item.card_id, scene_pos)
                event.accept()
                return
            if isinstance(item, ClusterItem):
                self.cluster_right_clicked.emit(item.cluster_id, scene_pos)
                event.accept()
                return
            self.background_right_clicked.emit(scene_pos)
            event.accept()
            return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        scene_pos = self._scene_pos(event.position())

        if self._panning:
            delta = scene_pos - self._last_scene_pos
            self.translate(delta.x(), delta.y())
            self._last_scene_pos = scene_pos
            if self._mini_map:
                self._mini_map.update()
            event.accept()
            return

        if self._link_from_node is not None:
            event.accept()
            return

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            if self._panning:
                self._panning = False
                self.setCursor(Qt.ArrowCursor)
                event.accept()
                return
            if self._link_from_node is not None:
                scene_pos = self._scene_pos(event.position())
                item = self.itemAt(event.position().toPoint())
                if isinstance(item, NodeItem) and item.card_id != self._link_from_node:
                    self._create_link_between(self._link_from_node, item.card_id)
                self._link_from_node = None
                event.accept()
                return

        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        scene_pos = self._scene_pos(event.position())
        item = self.itemAt(event.position().toPoint())
        if event.button() == Qt.LeftButton:
            if isinstance(item, NodeItem):
                self.node_double_clicked.emit(item.card_id)
                event.accept()
                return
            self.background_double_clicked.emit(scene_pos)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    # ---------------------------------------------------------------- Verbindungen

    def _create_link_between(self, source_id: str, target_id: str) -> None:
        existing = self.state.links_between(source_id, target_id)
        if existing:
            self.state.remove_link(existing[0].id)
        else:
            link = Link(id=new_id(), source_id=source_id, target_id=target_id)
            self.state.add_link(link)
        self._rebuild()

# ---------------------------------------------------------------- Seitenleiste: Cluster


class ClusterSidebar(QWidget):
    """Linke Seitenleiste: Clusterliste, Suchen, Filter, Aktionen."""

    cluster_toggled = Signal(str, bool)
    cluster_selected = Signal(str)
    new_note_requested = Signal(str)
    import_folder_requested = Signal()
    auto_layout_requested = Signal()
    sort_requested = Signal(str)

    def __init__(self, state: GraphState, parent=None) -> None:
        super().__init__(parent)
        self.state = state
        self.setMinimumWidth(260)
        self.setMaximumWidth(340)
        self._setup_ui()
        self._refresh()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        title = QLabel("Clusters")
        title.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        title.setStyleSheet("color: #e2e8f0;")
        layout.addWidget(title)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Cluster suchen...")
        self.search_edit.textChanged.connect(self._refresh)
        layout.addWidget(self.search_edit)

        self.visible_only_check = QCheckBox("Nur sichtbare")
        self.visible_only_check.setChecked(True)
        self.visible_only_check.stateChanged.connect(self._refresh)
        layout.addWidget(self.visible_only_check)

        layout.addSpacing(4)

        self.cluster_list = QListWidget()
        self.cluster_list.setSelectionMode(QListWidget.SingleSelection)
        self.cluster_list.itemClicked.connect(self._item_clicked)
        self.cluster_list.itemChanged.connect(self._item_changed)
        layout.addWidget(self.cluster_list, stretch=1)

        btn_row = QHBoxLayout()
        self.btn_new = QPushButton("Neuer Cluster")
        self.btn_new.clicked.connect(self._new_cluster)
        btn_row.addWidget(self.btn_new)

        self.btn_import = QPushButton("Ordner importieren")
        self.btn_import.clicked.connect(self.import_folder_requested.emit)
        btn_row.addWidget(self.btn_import)
        layout.addLayout(btn_row)

        btn_row2 = QHBoxLayout()
        self.btn_layout = QPushButton("Auto-Anordnung")
        self.btn_layout.clicked.connect(self.auto_layout_requested.emit)
        btn_row2.addWidget(self.btn_layout)

        self.btn_sort = QPushButton("Sortieren")
        self.btn_sort.clicked.connect(self._sort_menu)
        btn_row2.addWidget(self.btn_sort)
        layout.addLayout(btn_row2)

        self.stats_label = QLabel()
        self.stats_label.setStyleSheet("color: #94a3b8; font-size: 9pt;")
        self.stats_label.setWordWrap(True)
        layout.addWidget(self.stats_label)
    def _item_clicked(self, item: QListWidgetItem) -> None:
        cid = item.data(Qt.UserRole)
        if cid:
            self.cluster_selected.emit(cid)

    def _item_changed(self, item: QListWidgetItem) -> None:
        cid = item.data(Qt.UserRole)
        if not cid:
            return
        checked = item.checkState() == Qt.Checked
        cluster = self.state.clusters.get(cid)
        if cluster:
            cluster.visible = checked
            self.cluster_toggled.emit(cid, checked)
            self._refresh_counts()

    def _refresh(self) -> None:
        self.cluster_list.clear()
        term = self.search_edit.text().strip().lower()
        visible_only = self.visible_only_check.isChecked()
        for cluster in sorted(self.state.clusters.values(), key=lambda c: c.name.lower()):
            if visible_only and not cluster.visible:
                continue
            if term and term not in cluster.name.lower():
                continue
            item = QListWidgetItem()
            color = QColor(cluster.color)
            item.setForeground(QColor("#e2e8f0"))
            item.setBackground(color.lighter(120) if cluster.visible else QColor("#334155"))
            item.setText(f"{cluster.name}  ({len(self.state.cards_in_cluster(cluster.id))})")
            item.setData(Qt.UserRole, cluster.id)
            item.setCheckState(Qt.Checked if cluster.visible else Qt.Unchecked)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            self.cluster_list.addItem(item)
        self._refresh_counts()

    def _refresh_counts(self) -> None:
        self.stats_label.setText(
            f"{len(self.state.clusters)} Cluster | {len(self.state.cards)} Notizen | {len(self.state.links)} Verbindungen"
        )

    def _new_cluster(self) -> None:
        name, ok = QInputDialog.getText(self, "Neuer Cluster", "Clustername:")
        if not ok or not name.strip():
            return
        if not self.state.can_add_cluster():
            QMessageBox.warning(self, "Limit erreicht", f"Maximal {MAX_CLUSTERS} Cluster erlaubt.")
            return
        cluster = Cluster(id=new_id(), name=name.strip(),
                          color=CLUSTER_PALETTE[len(self.state.clusters) % len(CLUSTER_PALETTE)])
        self.state.add_cluster(cluster)
        self.cluster_selected.emit(cluster.id)
        self._refresh()

    def _sort_menu(self) -> None:
        menu = QMenu(self)
        menu.addAction("Nach Name", lambda: self.sort_requested.emit("name"))
        menu.addAction("Nach Notizanzahl", lambda: self.sort_requested.emit("count"))
        menu.addAction("Nach Wichtigkeit", lambda: self.sort_requested.emit("importance"))
        menu.addAction("Manuell", lambda: self.sort_requested.emit("manual"))
        menu.exec(self.btn_sort.mapToGlobal(self.btn_sort.rect().bottomLeft()))

    def select_cluster(self, cluster_id: str) -> None:
        for i in range(self.cluster_list.count()):
            item = self.cluster_list.item(i)
            if item.data(Qt.UserRole) == cluster_id:
                self.cluster_list.setCurrentItem(item)
                break

    def refresh(self) -> None:
        self._refresh()

# ---------------------------------------------------------------- Seitenleiste: Notiz-Editor


class NoteEditor(QWidget):
    """Rechte Seitenleiste: Details und Bearbeitung einer Notiz."""

    note_saved = Signal(str)
    note_deleted = Signal(str)
    note_duplicate_requested = Signal(str)

    def __init__(self, state: GraphState, parent=None) -> None:
        super().__init__(parent)
        self.state = state
        self._current_card_id: Optional[str] = None
        self.setMinimumWidth(300)
        self._setup_ui()
        self.clear()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        self.title_label = QLabel("Keine Notiz gewählt")
        self.title_label.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        self.title_label.setStyleSheet("color: #e2e8f0;")
        layout.addWidget(self.title_label)

        self.cluster_label = QLabel("")
        self.cluster_label.setStyleSheet("color: #94a3b8; font-size: 9pt;")
        layout.addWidget(self.cluster_label)

        source_row = QHBoxLayout()
        self.source_path_edit = QLineEdit()
        self.source_path_edit.setReadOnly(True)
        self.source_path_edit.setPlaceholderText("Keine Quelldatei verknüpft")
        self.source_path_edit.setToolTip("Lokaler Pfad der importierten Datei")
        source_row.addWidget(self.source_path_edit, stretch=1)
        self.btn_open_source = QPushButton("Öffnen")
        self.btn_open_source.setObjectName("openSourceButton")
        self.btn_open_source.setEnabled(False)
        self.btn_open_source.clicked.connect(self._open_source_file)
        source_row.addWidget(self.btn_open_source)
        layout.addLayout(source_row)

        layout.addSpacing(4)

        layout.addWidget(QLabel("Titel"))
        self.title_edit = QLineEdit()
        self.title_edit.textChanged.connect(self._on_title_changed)
        layout.addWidget(self.title_edit)

        layout.addWidget(QLabel("Inhalt"))
        self.body_edit = QTextEdit()
        self.body_edit.textChanged.connect(self._on_body_changed)
        layout.addWidget(self.body_edit, stretch=1)

        layout.addWidget(QLabel("Tags (komma-separiert)"))
        self.tags_edit = QLineEdit()
        self.tags_edit.setPlaceholderText("z.B. wichtig, projekt, idee")
        self.tags_edit.textChanged.connect(self._on_tags_changed)
        layout.addWidget(self.tags_edit)

        self.fav_check = QCheckBox("Favorit")
        self.fav_check.stateChanged.connect(self._on_favorite_changed)
        layout.addWidget(self.fav_check)

        layout.addSpacing(4)

        rel_box = QFrame()
        rel_box.setFrameStyle(QFrame.StyledPanel)
        rel_layout = QVBoxLayout(rel_box)
        rel_layout.addWidget(QLabel("Verbindungen dieser Notiz"))
        self.link_list = QListWidget()
        rel_layout.addWidget(self.link_list)
        self.btn_edit_link = QPushButton("Beziehungstyp ändern")
        self.btn_edit_link.clicked.connect(self._edit_link_type)
        rel_layout.addWidget(self.btn_edit_link)
        self.btn_delete_link = QPushButton("Verbindung löschen")
        self.btn_delete_link.clicked.connect(self._delete_selected_link)
        rel_layout.addWidget(self.btn_delete_link)
        layout.addWidget(rel_box)

        btn_row = QHBoxLayout()
        self.btn_save = QPushButton("Speichern")
        self.btn_save.clicked.connect(self._save)
        btn_row.addWidget(self.btn_save)

        self.btn_delete = QPushButton("Notiz löschen")
        self.btn_delete.clicked.connect(self._delete)
        btn_row.addWidget(self.btn_delete)
        layout.addLayout(btn_row)

        btn_row2 = QHBoxLayout()
        self.btn_duplicate = QPushButton("Duplizieren")
        self.btn_duplicate.clicked.connect(self._duplicate)
        btn_row2.addWidget(self.btn_duplicate)

        self.btn_move = QPushButton("Cluster wechseln")
        self.btn_move.clicked.connect(self._move_cluster)
        btn_row2.addWidget(self.btn_move)
        layout.addLayout(btn_row2)
    def _on_title_changed(self) -> None:
        if not self._current_card_id:
            return
        card = self.state.cards.get(self._current_card_id)
        if card:
            card.title = self.title_edit.text()
            card.modified_at = now_ts()
            self.title_label.setText(card.title or "Ohne Titel")
            self.note_saved.emit(self._current_card_id)

    def _on_body_changed(self) -> None:
        if not self._current_card_id:
            return
        card = self.state.cards.get(self._current_card_id)
        if card:
            card.body = self.body_edit.toPlainText()
            card.modified_at = now_ts()
            self.note_saved.emit(self._current_card_id)

    def _on_tags_changed(self) -> None:
        if not self._current_card_id:
            return
        card = self.state.cards.get(self._current_card_id)
        if card:
            card.tags = [t.strip() for t in self.tags_edit.text().split(",") if t.strip()]
            card.modified_at = now_ts()

    def _on_favorite_changed(self) -> None:
        if not self._current_card_id:
            return
        card = self.state.cards.get(self._current_card_id)
        if card:
            card.favorite = self.fav_check.isChecked()
            card.modified_at = now_ts()

    def _save(self) -> None:
        if self._current_card_id:
            self.note_saved.emit(self._current_card_id)

    def _delete(self) -> None:
        if not self._current_card_id:
            return
        reply = QMessageBox.question(
            self, "Notiz löschen",
            f"Notiz '{self.state.cards[self._current_card_id].title}' wirklich löschen?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.state.remove_card(self._current_card_id)
            cid = self._current_card_id
            self.clear()
            self.note_deleted.emit(cid)

    def _duplicate(self) -> None:
        if self._current_card_id:
            self.note_duplicate_requested.emit(self._current_card_id)

    def _move_cluster(self) -> None:
        if not self._current_card_id:
            return
        clusters = list(self.state.clusters.values())
        if not clusters:
            QMessageBox.information(self, "Kein Cluster", "Es gibt noch keine Cluster.")
            return
        names = [c.name for c in clusters]
        name, ok = QInputDialog.getItem(self, "Cluster wechseln", "Zielcluster:", names, 0, False)
        if not ok:
            return
        target = next(c for c in clusters if c.name == name)
        card = self.state.cards.get(self._current_card_id)
        if card:
            card.cluster_id = target.id
            card.modified_at = now_ts()
            self.cluster_label.setText(f"Cluster: {target.name}")
            self.note_saved.emit(self._current_card_id)

    def _edit_link_type(self) -> None:
        item = self.link_list.currentItem()
        if not item:
            return
        link = self.state.links.get(item.data(Qt.UserRole))
        if not link:
            return
        typ, ok = QInputDialog.getItem(self, "Beziehungstyp", "Typ:", self.state.settings.relation_types, 0, False)
        if ok:
            link.relation_type = typ
            self.state.add_link(link)
            self._refresh_links()

    def _delete_selected_link(self) -> None:
        item = self.link_list.currentItem()
        if not item:
            return
        self.state.remove_link(item.data(Qt.UserRole))
        self._refresh_links()

    def _refresh_links(self) -> None:
        self.link_list.clear()
        if not self._current_card_id:
            return
        for link in self.state.links_for_card(self._current_card_id):
            other_id = link.target_id if link.source_id == self._current_card_id else link.source_id
            other = self.state.cards.get(other_id)
            item = QListWidgetItem(f"{link.relation_type} → {other.title if other else other_id}")
            item.setData(Qt.UserRole, link.id)
            self.link_list.addItem(item)

    def _open_source_file(self) -> None:
        source_path = self.source_path_edit.text().strip()
        if not source_path:
            return
        path = Path(source_path).expanduser()
        if not path.exists():
            QMessageBox.warning(self, "Quelldatei nicht gefunden", str(path))
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.resolve()))):
            QMessageBox.warning(self, "Öffnen fehlgeschlagen", str(path))

    def load_card(self, card_id: str) -> None:
        self._current_card_id = card_id
        card = self.state.cards.get(card_id)
        if not card:
            self.clear()
            return
        self.title_label.setText(card.title or "Ohne Titel")
        self.title_edit.setText(card.title)
        self.body_edit.setPlainText(card.body)
        self.tags_edit.setText(", ".join(card.tags))
        self.source_path_edit.setText(card.source_path)
        source = Path(card.source_path).expanduser() if card.source_path else None
        self.btn_open_source.setEnabled(bool(source and source.exists()))
        self.btn_open_source.setText(
            "Ordner öffnen" if source and source.is_dir() else "Datei öffnen"
        )
        self.fav_check.setChecked(card.favorite)
        cluster = self.state.clusters.get(card.cluster_id) if card.cluster_id else None
        self.cluster_label.setText(f"Cluster: {cluster.name}" if cluster else "Kein Cluster")
        self._refresh_links()

    def clear(self) -> None:
        self._current_card_id = None
        self.title_label.setText("Keine Notiz gewählt")
        self.cluster_label.setText("")
        self.title_edit.clear()
        self.body_edit.clear()
        self.tags_edit.clear()
        self.source_path_edit.clear()
        self.btn_open_source.setText("Öffnen")
        self.btn_open_source.setEnabled(False)
        self.fav_check.setChecked(False)
        self.link_list.clear()

# ---------------------------------------------------------------- Dialogs


class NewClusterDialog(QDialog):
    """Dialog zum Erstellen oder Umbenennen eines Clusters mit Farbwahl."""

    def __init__(self, parent=None, cluster: Optional[Cluster] = None) -> None:
        super().__init__(parent)
        self._cluster = cluster
        self.setWindowTitle("Cluster bearbeiten" if cluster else "Neuer Cluster")
        self.setModal(True)
        self.resize(380, 220)
        self._setup_ui()
        if cluster:
            self.name_edit.setText(cluster.name)
            self._selected_color = cluster.color
            self.importance_spin.setValue(cluster.importance)
            self.palette_combo.setCurrentText(getattr(cluster, '_palette', 'Standard'))
        else:
            self._selected_color = CLUSTER_PALETTES["Standard"][0]
            self.importance_spin.setValue(0)
        self._update_color_preview()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Name:"))
        self.name_edit = QLineEdit()
        layout.addWidget(self.name_edit)
        layout.addWidget(QLabel("Farbe:"))
        self.color_btn = QPushButton("Farbe auswählen")
        self.color_btn.clicked.connect(self._choose_color)
        layout.addWidget(self.color_btn)
        self.color_preview = QFrame()
        self.color_preview.setFixedSize(40, 20)
        self.color_preview.setStyleSheet("border: 1px solid #334155;")
        layout.addWidget(self.color_preview)
        layout.addWidget(QLabel("Bedeutung (0 = normal, höher = wichtiger):"))
        self.importance_spin = QSpinBox()
        self.importance_spin.setRange(0, 100)
        self.importance_spin.setValue(0)
        layout.addWidget(self.importance_spin)
        layout.addWidget(QLabel("Farbpalette:"))
        self.palette_combo = QComboBox()
        for name in CLUSTER_PALETTES:
            self.palette_combo.addItem(name, name)
        self.palette_combo.setCurrentText("Standard")
        layout.addWidget(self.palette_combo)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _choose_color(self) -> None:
        col = QColorDialog.getColor(QColor(self._selected_color), self, "Cluster-Farbe")
        if col.isValid():
            self._selected_color = col.name()
            self._update_color_preview()

    def _update_color_preview(self) -> None:
        self.color_preview.setStyleSheet(
            f"background-color: {self._selected_color}; border: 1px solid #334155;"
        )

    def get_values(self) -> tuple[str, str, int, str]:
        return (
            self.name_edit.text().strip(),
            self._selected_color,
            self.importance_spin.value(),
            self.palette_combo.currentData() or "Standard",
        )


class DeleteConfirmDialog(QDialog):
    """Sicherheitsabfrage vor dem Löschen eines Clusters."""

    def __init__(self, name: str, note_count: int, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Cluster löschen")
        self.setModal(True)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            f"Cluster '{name}' wirklich löschen?\n"
            f"{note_count} Notiz(en) wären dann clusterlos.\n"
            "Die Notizen selbst bleiben erhalten."
        ))
        buttons = QDialogButtonBox(QDialogButtonBox.Yes | QDialogButtonBox.No)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

class ImportFolderDialog(QDialog):
    """Ordner wählen und optionale Unterordner für den Import ausschließen."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Ordner als Cluster importieren")
        self.setModal(True)
        self.resize(700, 500)
        self._root_path: Optional[Path] = None
        self._excluded: set[str] = set()
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)

        # Ordner auswählen
        row = QHBoxLayout()
        self.folder_edit = QLineEdit()
        self.folder_edit.setReadOnly(True)
        row.addWidget(self.folder_edit)
        btn_browse = QPushButton("Durchsuchen…")
        btn_browse.clicked.connect(self._browse)
        row.addWidget(btn_browse)
        layout.addLayout(row)

        description = QLabel(
            "Der ausgewählte Ordner wird ein Cluster. Jede enthaltene Datei wird ein Punkt mit Quelldatei-Link."
        )
        description.setWordWrap(True)
        description.setStyleSheet("color: #94a3b8;")
        layout.addWidget(description)

        # Vorschau
        layout.addWidget(QLabel("Unterordner zur optionalen Auswahl:"))
        self.tree = QListWidget()
        self.tree.setSelectionMode(QListWidget.ExtendedSelection)
        self.tree.itemSelectionChanged.connect(self._on_selection_changed)
        layout.addWidget(self.tree, stretch=1)

        # Ausschluss-Hinweis
        self.exclude_label = QLabel("Markierte Ordner werden ausgeschlossen.")
        self.exclude_label.setStyleSheet("color: #94a3b8; font-size: 9pt;")
        layout.addWidget(self.exclude_label)

        btn_row = QHBoxLayout()
        self.btn_exclude = QPushButton("Ausgewählte ausschließen")
        self.btn_exclude.clicked.connect(self._toggle_exclude)
        btn_row.addWidget(self.btn_exclude)
        self.btn_reset = QPushButton("Auswahl zurücksetzen")
        self.btn_reset.clicked.connect(self._reset_exclude)
        btn_row.addWidget(self.btn_reset)
        layout.addLayout(btn_row)

        # Buttons
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.btn_ok = buttons.button(QDialogButtonBox.Ok)
        self.btn_ok.setEnabled(False)

    def _browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Stammordner auswählen")
        if not folder:
            return
        self._root_path = Path(folder)
        self.folder_edit.setText(str(self._root_path))
        self._excluded.clear()
        self._refresh_preview()
        self.btn_ok.setEnabled(True)

    def _refresh_preview(self) -> None:
        self.tree.clear()
        if not self._root_path:
            return
        self._build_tree_display(self._root_path, self.tree, 0, 5)

    def _build_tree_display(self, path: Path, parent_widget: QListWidget, depth: int, max_level: int) -> None:
        try:
            entries = sorted(path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError:
            return
        for entry in entries:
            if not entry.is_dir() or entry.is_symlink() or entry.name in FOLDER_IGNORED_DIRS:
                continue
            indent = "  " * depth
            rel = str(entry.relative_to(self._root_path))
            excluded = rel in self._excluded
            item = QListWidgetItem(f"{indent}📁 {entry.name}")
            item.setData(Qt.UserRole, rel)
            if excluded:
                item.setForeground(QColor("#64748b"))
                item.setBackground(QColor("#1e293b"))
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked if excluded else Qt.Checked)
            parent_widget.addItem(item)
            if depth < max_level:
                self._build_tree_display(entry, parent_widget, depth + 1, max_level)

    def _on_selection_changed(self) -> None:
        self.btn_ok.setEnabled(self._root_path is not None)

    def _toggle_exclude(self) -> None:
        for item in self.tree.selectedItems():
            rel = item.data(Qt.UserRole)
            if item.checkState() == Qt.Checked:
                self._excluded.add(rel)
                item.setCheckState(Qt.Unchecked)
                item.setForeground(QColor("#64748b"))
            else:
                self._excluded.discard(rel)
                item.setCheckState(Qt.Checked)
                item.setForeground(QColor("#e2e8f0"))

    def _reset_exclude(self) -> None:
        self._excluded.clear()
        for i in range(self.tree.count()):
            item = self.tree.item(i)
            item.setCheckState(Qt.Checked)
            item.setForeground(QColor("#e2e8f0"))

    def get_import_config(self) -> dict:
        """Gibt die Import-Konfiguration zurück."""
        return {
            "root_path": str(self._root_path) if self._root_path else "",
            "excluded": set(self._excluded),
        }

# ---------------------------------------------------------------- Hauptfenster



class ColorPaletteDialog(QDialog):
    def __init__(self, parent=None, current_palette: str = "Standard") -> None:
        super().__init__(parent)
        self.setWindowTitle("Farbpalette auswählen")
        self.setModal(True)
        self.resize(400, 300)
        self._selected_palette = current_palette
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Wähle eine Farbpalette für neue Cluster:"))
        self.list_widget = QListWidget()
        for name in CLUSTER_PALETTES:
            item = QListWidgetItem(name)
            item.setData(Qt.UserRole, name)
            if name == self._selected_palette:
                item.setSelected(True)
                self.list_widget.setCurrentItem(item)
            self.list_widget.addItem(item)
        layout.addWidget(self.list_widget)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_selected_palette(self) -> str:
        item = self.list_widget.currentItem()
        if item:
            return str(item.data(Qt.UserRole))
        return self._selected_palette


class ClusterOverviewDialog(QDialog):
    def __init__(self, state: GraphState, parent=None) -> None:
        super().__init__(parent)
        self.state = state
        self.setWindowTitle("Alle Cluster – Übersicht")
        self.setModal(True)
        self.resize(700, 500)
        self._setup_ui()
        self._refresh()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Liste aller Wissenscluster:"))
        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self._on_item_double_clicked)
        layout.addWidget(self.list_widget)
        btn_layout = QHBoxLayout()
        self.btn_focus = QPushButton("Im Fokus anzeigen")
        self.btn_focus.clicked.connect(self._on_focus)
        self.btn_close = QPushButton("Schließen")
        self.btn_close.clicked.connect(self.accept)
        btn_layout.addWidget(self.btn_focus)
        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_close)
        layout.addLayout(btn_layout)

    def _refresh(self) -> None:
        self.list_widget.clear()
        clusters = sorted(
            self.state.clusters.values(),
            key=lambda c: (-c.importance, c.name),
        )
        for cl in clusters:
            card_count = len(self.state.cards_in_cluster(cl.id))
            visible_txt = "sichtbar" if cl.visible else "ausgeblendet"
            locked_txt = "fixiert" if cl.locked else "frei"
            parent_txt = ""
            if cl.parent_id and cl.parent_id in self.state.clusters:
                parent_txt = f" (untergeordnet unter {self.state.clusters[cl.parent_id].name})"
            text = (
                f"{cl.name}  |  {card_count} Notiz(en)  |  "
                f"{visible_txt}, {locked_txt}{parent_txt}"
            )
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, cl.id)
            item.setForeground(QColor(cl.color))
            font = item.font()
            font.setBold(True)
            item.setFont(font)
            self.list_widget.addItem(item)

    def _on_item_double_clicked(self, item: QListWidgetItem) -> None:
        self._on_focus()

    def _on_focus(self) -> None:
        item = self.list_widget.currentItem()
        if not item:
            return
        cluster_id = str(item.data(Qt.UserRole))
        self.accept()
        if self.parent():
            self.parent()._set_focus_cluster(cluster_id)


class StatisticsDialog(QDialog):
    def __init__(self, state: GraphState, parent=None) -> None:
        super().__init__(parent)
        self.state = state
        self.setWindowTitle("Statistiken")
        self.setModal(True)
        self.resize(500, 400)
        self._setup_ui()
        self._refresh()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        self.text_edit = QTextEdit()
        self.text_edit.setReadOnly(True)
        layout.addWidget(self.text_edit)
        btn_close = QPushButton("Schließen")
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close)

    def _refresh(self) -> None:
        cards = self.state.cards
        clusters = self.state.clusters
        links = self.state.links
        visible_clusters = sum(1 for c in clusters.values() if c.visible)
        locked_clusters = sum(1 for c in clusters.values() if c.locked)
        favorite_cards = sum(1 for c in cards.values() if c.favorite)
        cards_no_cluster = sum(1 for c in cards.values() if not c.cluster_id)
        orphan_cards = sum(1 for cid in cards if not any(
            l.source_id == cid or l.target_id == cid for l in links.values()
        ))
        total_attachments = sum(len(c.attachments) for c in cards.values())
        relation_counts = {}
        for l in links.values():
            relation_counts[l.relation_type] = relation_counts.get(l.relation_type, 0) + 1
        rel_lines = "\n".join(
            f"  {k.replace('_', ' ').title()}: {v}"
            for k, v in sorted(relation_counts.items(), key=lambda x: -x[1])
        ) or "  (keine)"

        html = (
            "<h2>Statistiken</h2>"
            "<table border=\"0\" cellspacing=\"4\">"
            f"<tr><td><b>Notizen insgesamt:</b></td><td>{len(cards)}</td></tr>"
            f"<tr><td><b>Davon Favoriten:</b></td><td>{favorite_cards}</td></tr>"
            f"<tr><td><b>Ohne Cluster:</b></td><td>{cards_no_cluster}</td></tr>"
            f"<tr><td><b>Ohne Verbindungen (Waisen):</b></td><td>{orphan_cards}</td></tr>"
            f"<tr><td><b>Anhänge insgesamt:</b></td><td>{total_attachments}</td></tr>"
            "<tr><td colspan=\"2\"><hr></td></tr>"
            f"<tr><td><b>Cluster insgesamt:</b></td><td>{len(clusters)}</td></tr>"
            f"<tr><td><b>Sichtbar:</b></td><td>{visible_clusters}</td></tr>"
            f"<tr><td><b>Fixiert:</b></td><td>{locked_clusters}</td></tr>"
            f"<tr><td><b>Maximal erlaubt:</b></td><td>{MAX_CLUSTERS}</td></tr>"
            "<tr><td colspan=\"2\"><hr></td></tr>"
            f"<tr><td><b>Verbindungen insgesamt:</b></td><td>{len(links)}</td></tr>"
            "</table>"
            "<h3>Beziehungstypen:</h3>"
            f"<pre>{rel_lines}</pre>"
        )
        self.text_edit.setHtml(html)
        self.text_edit.setHtml(html)


class DuplicateDetectionDialog(QDialog):
    def __init__(self, state: GraphState, parent=None, threshold: float = 0.8) -> None:
        super().__init__(parent)
        self.state = state
        self.setWindowTitle("Ähnliche Notizen / Duplikate")
        self.setModal(True)
        self.resize(700, 500)
        self._threshold = threshold
        self._setup_ui()
        self._refresh()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            "Potenzielle Duplikate (einfacher Textvergleich, keine KI). "
            "Nur Vorschläge – keine automatische Aktion."
        ))
        self.list_widget = QListWidget()
        layout.addWidget(self.list_widget)
        btn_layout = QHBoxLayout()
        btn_close = QPushButton("Schließen")
        btn_close.clicked.connect(self.accept)
        btn_layout.addStretch()
        btn_layout.addWidget(btn_close)
        layout.addLayout(btn_layout)

    def _refresh(self) -> None:
        self.list_widget.clear()
        dupes = find_duplicate_cards(self.state, threshold=self._threshold)
        if not dupes:
            item = QListWidgetItem("Keine ähnlichen Notizen gefunden.")
            item.setForeground(MUTED_COLOR)
            self.list_widget.addItem(item)
            return
        for id1, id2, sim in dupes:
            c1 = self.state.cards[id1]
            c2 = self.state.cards[id2]
            text = (
                f"{sim:.0%} ähnlich: '{c1.title}'  <->  '{c2.title}'"
            )
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, (id1, id2))
            self.list_widget.addItem(item)


class OrphanCardsDialog(QDialog):
    def __init__(self, state: GraphState, parent=None) -> None:
        super().__init__(parent)
        self.state = state
        self.setWindowTitle("Waisen und nicht zugeordnete Notizen")
        self.setModal(True)
        self.resize(700, 500)
        self._setup_ui()
        self._refresh()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        self.orphan_list = QListWidget()
        self.tabs.addTab(self.orphan_list, "Ohne Verbindungen")
        self.uncat_list = QListWidget()
        self.tabs.addTab(self.uncat_list, "Ohne Cluster")
        layout.addWidget(self.tabs)
        btn_close = QPushButton("Schließen")
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close)

    def _refresh(self) -> None:
        self.orphan_list.clear()
        for cid in find_orphan_cards(self.state):
            c = self.state.cards[cid]
            cluster_name = self.state.clusters[c.cluster_id].name if c.cluster_id and c.cluster_id in self.state.clusters else "(kein Cluster)"
            item = QListWidgetItem(f"{c.title}  [{cluster_name}]")
            item.setData(Qt.UserRole, cid)
            self.orphan_list.addItem(item)

        self.uncat_list.clear()
        for cid in find_uncategorized_cards(self.state):
            c = self.state.cards[cid]
            item = QListWidgetItem(c.title)
            item.setData(Qt.UserRole, cid)
            self.uncat_list.addItem(item)


class ImportProgressDialog(QDialog):
    """Fortschrittsdialog für den Ordnerimport mit Abbruch-Möglichkeit."""

    def __init__(self, parent=None, total: int = 0) -> None:
        super().__init__(parent)
        self.setWindowTitle("Import läuft…")
        self.setModal(True)
        self.resize(400, 120)
        self._cancelled = False
        self._setup_ui()
        self.progress.setMaximum(total)
        self.progress.setValue(0)

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        self.label = QLabel("Dateien werden verarbeitet…")
        layout.addWidget(self.label)
        self.progress = QProgressBar()
        layout.addWidget(self.progress)
        self.btn_cancel = QPushButton("Abbrechen")
        self.btn_cancel.clicked.connect(self._cancel)
        layout.addWidget(self.btn_cancel)

    def _cancel(self) -> None:
        self._cancelled = True
        self.btn_cancel.setEnabled(False)
        self.label.setText("Abbruch wird vorbereitet…")

    def is_cancelled(self) -> bool:
        return self._cancelled

    def update_progress(self, value: int, message: str = "") -> None:
        self.progress.setValue(value)
        if message:
            self.label.setText(message)
        QApplication.processEvents()

class GraphWindow(QMainWindow):
    """Hauptfenster des Graphen-Views (Second Brain)."""

    def __init__(self, state: Optional[GraphState] = None, parent=None) -> None:
        super().__init__(parent)
        self.state = state or GraphState()
        self._undo = UndoRedoManager()
        self._autosave_timer = QTimer(self)
        self._autosave_timer.timeout.connect(self._autosave)
        self._autosave_timer.start(AUTOSAVE_INTERVAL_MS)

        self.setWindowTitle("TET – Wissensgraph (Second Brain)")
        self.resize(1400, 900)

        self._setup_ui()
        self._setup_menu()
        self._connect_signals()

        self._undo.push(self.state)
        self._load_state()

    # ---------------------------------------------------------------- UI

    def _setup_menu(self) -> None:
        menubar = self.menuBar()

        m_file = menubar.addMenu("Datei")
        m_file.addAction("Speichern", self._save_state, "Ctrl+S")
        m_file.addAction("Speichern unter…", self._save_as)
        m_file.addSeparator()
        m_file.addAction("Cluster exportieren…", self._export_cluster)
        m_file.addAction("Gesamten Graphen exportieren…", self._export_graph)
        m_file.addSeparator()
        m_file.addAction("Sicherung wiederherstellen…", self._restore_backup)
        m_file.addSeparator()
        m_file.addAction("Beenden", self.close, "Ctrl+Q")

        m_edit = menubar.addMenu("Bearbeiten")
        m_edit.addAction("Rückgängig", self._undo_action, "Ctrl+Z")
        m_edit.addAction("Wiederholen", self._redo_action, "Ctrl+Y")
        m_edit.addSeparator()
        m_edit.addAction("Cluster hinzufügen", self._add_cluster)
        m_edit.addAction("Notiz hinzufügen", self._add_note_at_center)

        m_view = menubar.addMenu("Ansicht")
        m_view.addAction("Zoom ein", self.canvas.zoom_in, "Ctrl++")
        m_view.addAction("Zoom aus", self.canvas.zoom_out, "Ctrl+-")
        m_view.addAction("Zoom zurücksetzen", self.canvas.zoom_reset, "Ctrl+0")
        m_view.addSeparator()
        m_view.addAction("Gesamtübersicht", self._fit_all)
        m_view.addAction("Mini-Map ein/aus", self._toggle_minimap)
        m_view.addSeparator()
        m_view.addAction("Statistiken", self._show_statistics)
        m_view.addAction("Ähnliche Notizen", self._show_duplicates)
        m_view.addAction("Waisen / Ohne Cluster", self._show_orphans)

        m_cluster = menubar.addMenu("Cluster")
        m_cluster.addAction("Neu", self._add_cluster)
        m_cluster.addAction("Umbenennen", self._rename_selected_cluster)
        m_cluster.addAction("Farbe ändern", self._color_selected_cluster)
        m_cluster.addAction("Löschen", self._delete_selected_cluster)
        m_cluster.addSeparator()
        m_cluster.addAction("Sichtbarkeit umschalten", self._toggle_cluster_visibility)
        m_cluster.addSeparator()
        m_cluster.addAction("Auto-Anordnung", self._auto_layout)
        m_cluster.addAction("Fokusmodus", self._focus_mode)
        m_cluster.addSeparator()
        m_cluster.addAction("Übersicht aller Cluster", self._show_cluster_overview)
        m_cluster.addAction("Farbpalette wählen", self._choose_palette)
        m_cluster.addSeparator()
        m_cluster.addAction("Sortieren nach Bedeutung", self._sort_clusters_by_importance)
        m_cluster.addAction("Sortieren nach Notizanzahl", self._sort_clusters_by_count)

        m_note = menubar.addMenu("Notiz")
        m_note.addAction("Neue Notiz (am Zentrum)", self._add_note_at_center)
        m_note.addAction("Notiz duplizieren", self._duplicate_selected_note)
        m_note.addAction("Notiz löschen", self._delete_selected_note)

        m_rel = menubar.addMenu("Beziehungen")
        m_rel.addAction("Beziehungstypen verwalten", self._manage_relation_types)
        m_rel.addSeparator()
        for typ in self.state.settings.relation_types:
            m_rel.addAction(typ, lambda t=typ: self._filter_by_relation(t))
    def _setup_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        splitter = QSplitter(Qt.Horizontal)
        main_layout.addWidget(splitter)

        self.cluster_sidebar = ClusterSidebar(self.state)
        splitter.addWidget(self.cluster_sidebar)

        canvas_container = QWidget()
        canvas_layout = QVBoxLayout(canvas_container)
        canvas_layout.setContentsMargins(0, 0, 0, 0)
        canvas_layout.setSpacing(0)

        self.canvas = GraphCanvas(self.state)
        canvas_layout.addWidget(self.canvas)

        self.mini_map = QGraphicsView(self.canvas.scene())
        self.mini_map.setFixedSize(160, 120)
        self.mini_map.setStyleSheet("background: #0a0f1c; border: 1px solid #1e293b;")
        self.mini_map.setRenderHint(QPainter.Antialiasing)
        self.canvas.set_mini_map(self.mini_map)
        self.mini_map.setParent(self.canvas.viewport())
        self.mini_map.move(self.canvas.viewport().width() - 170, self.canvas.viewport().height() - 130)
        self.mini_map.raise_()
        self.mini_map.show()

        splitter.addWidget(canvas_container)

        self.note_editor = NoteEditor(self.state)
        splitter.addWidget(self.note_editor)

        splitter.setStretchFactor(1, 1)

        self.statusBar().showMessage("Bereit")
        self._update_status()

    def _connect_signals(self) -> None:
        self.canvas.node_double_clicked.connect(self._on_node_double_clicked)
        self.canvas.node_right_clicked.connect(self._on_node_right_clicked)
        self.canvas.cluster_right_clicked.connect(self._on_cluster_right_clicked)
        self.canvas.background_double_clicked.connect(self._on_background_double_clicked)
        self.canvas.background_right_clicked.connect(self._on_background_right_clicked)

        self.cluster_sidebar.cluster_selected.connect(self._on_cluster_selected)
        self.cluster_sidebar.cluster_toggled.connect(self._on_cluster_toggled)
        self.cluster_sidebar.import_folder_requested.connect(self._import_folder)
        self.cluster_sidebar.auto_layout_requested.connect(self._auto_layout)
        self.cluster_sidebar.sort_requested.connect(self._sort_clusters)

        self.note_editor.note_saved.connect(self._on_note_saved)
        self.note_editor.note_deleted.connect(self._on_note_deleted)
        self.note_editor.note_duplicate_requested.connect(self._on_note_duplicate)

        self.canvas.viewport().resized = lambda: self._reposition_minimap()  # type: ignore

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._reposition_minimap()

    def _reposition_minimap(self) -> None:
        vp = self.canvas.viewport()
        if self.mini_map and vp:
            self.mini_map.move(vp.width() - 170, vp.height() - 130)
    # ---------------------------------------------------------------- Canvas-Events

    def _on_node_double_clicked(self, card_id: str) -> None:
        self.note_editor.load_card(card_id)
        self._update_status(f"Notiz geöffnet: {self.state.cards[card_id].title}")

    def _on_node_right_clicked(self, card_id: str, pos: QPointF) -> None:
        self.note_editor.load_card(card_id)
        self._show_node_context_menu(card_id, pos)

    def _on_cluster_right_clicked(self, cluster_id: str, pos: QPointF) -> None:
        self._show_cluster_context_menu(cluster_id, pos)

    def _on_background_double_clicked(self, pos: QPointF) -> None:
        self._add_note_at_pos(pos)

    def _on_background_right_clicked(self, pos: QPointF) -> None:
        self._show_background_context_menu(pos)

    def _on_cluster_selected(self, cluster_id: str) -> None:
        cluster = self.state.clusters.get(cluster_id)
        if not cluster:
            return
        self.canvas.centerOn(cluster.x, cluster.y)
        self._update_status(f"Cluster: {cluster.name}")

    def _on_cluster_toggled(self, cluster_id: str, visible: bool) -> None:
        self.canvas._rebuild()
        self._update_status(f"Cluster {'eingeblendet' if visible else 'ausgeblendet'}")

    def _on_note_saved(self, card_id: str) -> None:
        self.canvas._rebuild()
        self.cluster_sidebar.refresh()
        self._update_status("Notiz gespeichert")
        self._undo.push(self.state)

    def _on_note_deleted(self, card_id: str) -> None:
        self.canvas._rebuild()
        self.cluster_sidebar.refresh()
        self.note_editor.clear()
        self._update_status("Notiz gelöscht")
        self._undo.push(self.state)

    def _on_note_duplicate(self, card_id: str) -> None:
        card = self.state.cards.get(card_id)
        if not card:
            return
        new_card = Card(
            id=new_id(),
            title=f"{card.title} (Kopie)",
            body=card.body,
            cluster_id=card.cluster_id,
            x=card.x + 30,
            y=card.y + 30,
            color=card.color,
            tags=list(card.tags),
            attachments=list(card.attachments),
            favorite=False,
        )
        self.state.add_card(new_card)
        self.canvas._rebuild()
        self.cluster_sidebar.refresh()
        self._update_status("Notiz dupliziert")
        self._undo.push(self.state)
    # ---------------------------------------------------------------- Cluster-Aktionen

    def _add_cluster(self) -> None:
        dlg = NewClusterDialog(self)
        if dlg.exec() == QDialog.Accepted:
            name, color, importance, palette = dlg.get_values()
            if not name:
                return
            if not self.state.can_add_cluster():
                QMessageBox.warning(self, "Limit", f"Maximal {MAX_CLUSTERS} Cluster erlaubt.")
                return
            cluster = Cluster(id=new_id(), name=name, color=color, importance=importance)
            self.state.add_cluster(cluster)
            self.canvas._rebuild()
            self.cluster_sidebar.refresh()
            self._undo.push(self.state)
            self._update_status(f"Cluster '{name}' erstellt")

    def _rename_selected_cluster(self) -> None:
        cid = self._selected_cluster_id()
        if not cid:
            return
        cluster = self.state.clusters[cid]
        dlg = NewClusterDialog(self, cluster)
        if dlg.exec() == QDialog.Accepted:
            name, color, importance, palette = dlg.get_values()
            if not name:
                return
            cluster.name = name
            cluster.color = color
            cluster.importance = importance
            self.canvas._rebuild()
            self.cluster_sidebar.refresh()
            self._undo.push(self.state)

    def _color_selected_cluster(self) -> None:
        cid = self._selected_cluster_id()
        if not cid:
            return
        cluster = self.state.clusters[cid]
        col = QColorDialog.getColor(QColor(cluster.color), self, "Cluster-Farbe")
        if col.isValid():
            cluster.color = col.name()
            self.canvas._rebuild()
            self.cluster_sidebar.refresh()
            self._undo.push(self.state)

    def _delete_selected_cluster(self) -> None:
        cid = self._selected_cluster_id()
        if not cid:
            return
        cluster = self.state.clusters[cid]
        note_count = len(self.state.cards_in_cluster(cid))
        dlg = DeleteConfirmDialog(cluster.name, note_count, self)
        if dlg.exec() == QDialog.Accepted:
            self.state.remove_cluster(cid)
            self.canvas._rebuild()
            self.cluster_sidebar.refresh()
            self._undo.push(self.state)
            self._update_status(f"Cluster '{cluster.name}' gelöscht")

    def _toggle_cluster_visibility(self) -> None:
        cid = self._selected_cluster_id()
        if not cid:
            return
        cluster = self.state.clusters[cid]
        cluster.visible = not cluster.visible
        self.canvas._rebuild()
        self.cluster_sidebar.refresh()
        self._undo.push(self.state)

    def _selected_cluster_id(self) -> Optional[str]:
        item = self.cluster_sidebar.cluster_list.currentItem()
        if item:
            return item.data(Qt.UserRole)
        return None
    # ---------------------------------------------------------------- Notiz-Aktionen

    def _add_note_at_center(self) -> None:
        self._add_note_at_pos(QPointF(0, 0))

    def _add_note_at_pos(self, pos: QPointF) -> None:
        nearest_cid = None
        nearest_dist = float("inf")
        for cid, item in self.canvas._cluster_items.items():
            d = math.hypot(pos.x() - item.pos().x(), pos.y() - item.pos().y())
            if d < nearest_dist:
                nearest_dist = d
                nearest_cid = cid
        card = Card(id=new_id(), title="Neue Notiz", cluster_id=nearest_cid, x=pos.x(), y=pos.y())
        self.state.add_card(card)
        self.canvas._rebuild()
        self.cluster_sidebar.refresh()
        self.note_editor.load_card(card.id)
        self._undo.push(self.state)
        self._update_status("Neue Notiz erstellt")

    def _duplicate_selected_note(self) -> None:
        cid = self.note_editor._current_card_id
        if cid:
            self._on_note_duplicate(cid)

    def _delete_selected_note(self) -> None:
        cid = self.note_editor._current_card_id
        if cid:
            self.note_editor._delete()

    # ---------------------------------------------------------------- Kontextmenüs

    def _show_node_context_menu(self, card_id: str, pos: QPointF) -> None:
        menu = QMenu(self)
        menu.addAction("Öffnen", lambda: self.note_editor.load_card(card_id))
        menu.addSeparator()
        menu.addAction("Duplizieren", lambda: self._on_note_duplicate(card_id))
        menu.addAction("Cluster wechseln", lambda: self._move_note_to_cluster(card_id))
        menu.addSeparator()
        menu.addAction("Alle Verbindungen löschen", lambda: self._delete_all_links_for_card(card_id))
        menu.addSeparator()
        menu.addAction("Löschen", lambda: self._delete_card(card_id))
        menu.exec(self.canvas.viewport().mapToGlobal(pos.toPoint()))

    def _show_cluster_context_menu(self, cluster_id: str, pos: QPointF) -> None:
        menu = QMenu(self)
        cluster = self.state.clusters.get(cluster_id)
        if cluster:
            menu.addAction(f"Fokus: {cluster.name}", lambda: self._focus_cluster(cluster_id))
            menu.addAction("Umbenennen", self._rename_selected_cluster)
            menu.addAction("Farbe ändern", self._color_selected_cluster)
            menu.addSeparator()
            menu.addAction("Löschen", self._delete_selected_cluster)
        menu.exec(self.canvas.viewport().mapToGlobal(pos.toPoint()))

    def _show_background_context_menu(self, pos: QPointF) -> None:
        menu = QMenu(self)
        menu.addAction("Neue Notiz hier", lambda: self._add_note_at_pos(pos))
        menu.addAction("Neuer Cluster", self._add_cluster)
        menu.exec(self.canvas.viewport().mapToGlobal(pos.toPoint()))

    def _move_note_to_cluster(self, card_id: str) -> None:
        self.note_editor._move_cluster()

    def _delete_all_links_for_card(self, card_id: str) -> None:
        for link in self.state.links_for_card(card_id):
            self.state.remove_link(link.id)
        self.canvas._rebuild()
        self._undo.push(self.state)

    def _delete_card(self, card_id: str) -> None:
        self.state.remove_card(card_id)
        self.canvas._rebuild()
        self.cluster_sidebar.refresh()
        self.note_editor.clear()
        self._undo.push(self.state)
    # ---------------------------------------------------------------- Navigation

    def _fit_all(self) -> None:
        self.canvas.fitInView(self.canvas.sceneRect(), Qt.KeepAspectRatio)
        self._update_status("Gesamtübersicht")

    def _toggle_minimap(self) -> None:
        self.mini_map.setVisible(not self.mini_map.isVisible())

    def _focus_mode(self) -> None:
        cid = self._selected_cluster_id()
        if cid:
            self._focus_cluster(cid)

    def _focus_cluster(self, cluster_id: str) -> None:
        cluster = self.state.clusters.get(cluster_id)
        if not cluster:
            return
        for cid, cl in self.state.clusters.items():
            cl.visible = (cid == cluster_id)
        self.canvas._rebuild()
        self.cluster_sidebar.refresh()
        self.canvas.centerOn(cluster.x, cluster.y)
        self._update_status(f"Fokus: {cluster.name}")

    # ---------------------------------------------------------------- Auto-Anordnung

    def _auto_layout(self) -> None:
        """Einfache kreisförmige Anordnung der Cluster."""
        clusters = [c for c in self.state.clusters.values() if c.visible]
        if not clusters:
            return
        radius = 700
        n = len(clusters)
        for i, cluster in enumerate(clusters):
            if cluster.locked:
                continue
            angle = 2 * math.pi * i / max(n, 1)
            cluster.x = math.cos(angle) * radius
            cluster.y = math.sin(angle) * radius
            cards = self.state.cards_in_cluster(cluster.id)
            card_n = len(cards)
            if card_n > 0:
                card_radius = min(120, 40 + card_n * 10)
                for j, card in enumerate(cards):
                    if card.position_locked:
                        continue
                    c_angle = 2 * math.pi * j / max(card_n, 1)
                    card.x = cluster.x + math.cos(c_angle) * card_radius
                    card.y = cluster.y + math.sin(c_angle) * card_radius
        self.canvas._rebuild()
        self.cluster_sidebar.refresh()
        self._undo.push(self.state)
        self._update_status("Cluster automatisch angeordnet")

    def _sort_clusters(self, mode: str) -> None:
        """Sortiert Cluster (nur Anzeigereihenfolge, Positionen bleiben)."""
        clusters = list(self.state.clusters.values())
        if mode == "name":
            clusters.sort(key=lambda c: c.name.lower())
        elif mode == "count":
            clusters.sort(key=lambda c: -len(self.state.cards_in_cluster(c.id)))
        elif mode == "importance":
            clusters.sort(key=lambda c: (-c.importance, c.name.lower()))
        elif mode == "manual":
            clusters.sort(key=lambda c: c.sort_order)
        for idx, c in enumerate(clusters):
            c.sort_order = idx
        self.cluster_sidebar.refresh()
        self._update_status(f"Cluster sortiert: {mode}")
    # ---------------------------------------------------------------- Beziehungen

    def _filter_by_relation(self, relation_type: str) -> None:
        for edge in self.canvas._edge_items.values():
            if edge.relation_type == relation_type:
                edge.setPen(QPen(EDGE_SELECTED_COLOR, 2.5))
            else:
                edge.setPen(QPen(EDGE_COLOR, 1.0))
        count = sum(1 for l in self.state.links.values() if l.relation_type == relation_type)
        self.statusBar().showMessage(f"Beziehungen '{relation_type}': {count}")

    def _manage_relation_types(self) -> None:
        types = self.state.settings.relation_types
        text, ok = QInputDialog.getText(
            self, "Beziehungstypen",
            "Typen (komma-separiert):",
            text=", ".join(types),
        )
        if ok:
            new_types = [t.strip() for t in text.split(",") if t.strip()]
            if new_types:
                self.state.settings.relation_types = new_types
                self._undo.push(self.state)
    # ---------------------------------------------------------------- Undo/Redo

    def _undo_action(self) -> None:
        prev = self._undo.undo(self.state)
        if prev is not None:
            self.state = prev
            self.canvas.state = self.state
            self.cluster_sidebar.state = self.state
            self.note_editor.state = self.state
            self.canvas._rebuild()
            self.cluster_sidebar.refresh()
            self.note_editor.clear()
            self._update_status("Rückgängig")

    def _redo_action(self) -> None:
        nxt = self._undo.redo(self.state)
        if nxt is not None:
            self.state = nxt
            self.canvas.state = self.state
            self.cluster_sidebar.state = self.state
            self.note_editor.state = self.state
            self.canvas._rebuild()
            self.cluster_sidebar.refresh()
            self.note_editor.clear()
            self._update_status("Wiederholt")
    # ---------------------------------------------------------------- Speichern / Laden

    def _export_cluster(self) -> None:
        """Exportiert einen einzelnen Cluster als JSON."""
        cid = self._selected_cluster_id()
        if not cid:
            QMessageBox.warning(self, "Export", "Bitte waehle zuerst einen Cluster aus.")
            return
        cluster = self.state.clusters.get(cid)
        if not cluster:
            return
        cards = self.state.cards_in_cluster(cid)
        card_ids = {c.id for c in cards}
        links = [l for l in self.state.links.values()
                 if l.source_id in card_ids or l.target_id in card_ids]
        data = {
            "cluster": cluster.to_dict(),
            "cards": [c.to_dict() for c in cards],
            "links": [l.to_dict() for l in links],
        }
        path, _ = QFileDialog.getSaveFileName(
            self, "Cluster exportieren", f"cluster_{cluster.name}.json", "JSON (*.json)"
        )
        if path:
            try:
                import json
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                self._update_status(f"Cluster '{cluster.name}' exportiert nach {path}")
            except Exception as e:
                QMessageBox.warning(self, "Export-Fehler", str(e))

    def _export_graph(self) -> None:
        """Exportiert den gesamten Graphen."""
        path, _ = QFileDialog.getSaveFileName(
            self, "Gesamten Graphen exportieren", "tet_graph_export.json", "JSON (*.json)"
        )
        if path:
            try:
                save_graph_state(self.state, Path(path))
                self._update_status(f"Graph exportiert nach {path}")
            except Exception as e:
                QMessageBox.warning(self, "Export-Fehler", str(e))

    def _save_state(self) -> None:
        try:
            save_graph_state(self.state, GRAPH_STATE_FILE)
            self.statusBar().showMessage("Gespeichert")
        except Exception as e:
            QMessageBox.warning(self, "Fehler beim Speichern", str(e))

    def _save_as(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Graph speichern unter", str(GRAPH_STATE_FILE), "JSON (*.json)"
        )
        if path:
            try:
                save_graph_state(self.state, Path(path))
                self.statusBar().showMessage(f"Gespeichert unter {path}")
            except Exception as e:
                QMessageBox.warning(self, "Fehler beim Speichern", str(e))

    def _load_state(self) -> None:
        if GRAPH_STATE_FILE.exists():
            try:
                self.state = load_graph_state(GRAPH_STATE_FILE)
                self.canvas.state = self.state
                self.cluster_sidebar.state = self.state
                self.note_editor.state = self.state
                self.canvas._rebuild()
                self.cluster_sidebar.refresh()
                self._update_status("Zustand geladen")
            except Exception as e:
                self.statusBar().showMessage(f"Laden fehlgeschlagen: {e}")

    def _autosave(self) -> None:
        try:
            save_graph_state(self.state, GRAPH_STATE_FILE)
        except Exception:
            pass

    def _restore_backup(self) -> None:
        backups = list_backups(GRAPH_BACKUP_DIR)
        if not backups:
            QMessageBox.information(self, "Sicherungen", "Keine Sicherungen vorhanden.")
            return
        names = [b.name for b in backups]
        name, ok = QInputDialog.getItem(self, "Sicherung auswählen", "Sicherung:", names, 0, False)
        if ok:
            path = next(b for b in backups if b.name == name)
            try:
                self.state = restore_from_backup(path, GRAPH_STATE_FILE)
                self.canvas.state = self.state
                self.cluster_sidebar.state = self.state
                self.note_editor.state = self.state
                self.canvas._rebuild()
                self.cluster_sidebar.refresh()
                self.note_editor.clear()
                self._update_status(f"Sicherung wiederhergestellt: {path.name}")
            except Exception as e:
                QMessageBox.warning(self, "Fehler bei Wiederherstellung", str(e))

    def _update_status(self, msg: Optional[str] = None) -> None:
        if msg:
            self.statusBar().showMessage(msg)
        else:
            self.statusBar().showMessage(
                f"{len(self.state.clusters)} Cluster | {len(self.state.cards)} Notizen | {len(self.state.links)} Verbindungen"
            )
    # ---------------------------------------------------------------- Ordnerimport

    def _import_folder(self) -> None:
        """Importiert einen Ordner als Cluster mit direkt verknüpften Dateiknoten."""
        dlg = ImportFolderDialog(self)
        if dlg.exec() != QDialog.Accepted:
            return
        config = dlg.get_import_config()
        root_path = Path(config["root_path"]).expanduser().resolve()
        excluded = config["excluded"]
        if not root_path.is_dir():
            return
        if not self.state.can_add_cluster():
            QMessageBox.warning(self, "Limit erreicht", f"Maximal {MAX_CLUSTERS} Cluster erlaubt.")
            return

        files = _folder_import_files(root_path, excluded)
        if not files:
            QMessageBox.information(self, "Import", "Im ausgewählten Ordner wurden keine Dateien gefunden.")
            return

        progress = ImportProgressDialog(self, len(files))
        progress.show()
        QApplication.processEvents()
        try:
            imported = import_folder_as_cluster(
                self.state,
                root_path,
                excluded=excluded,
                progress_callback=lambda current, total, relative: progress.update_progress(
                    current, f"Verarbeite {current}/{total}: {relative}"
                ),
                cancelled=progress.is_cancelled,
            )
        finally:
            progress.close()

        if imported is None:
            self._update_status("Ordnerimport abgebrochen; es wurden keine Änderungen übernommen.")
            return

        cluster, _folder_node, file_nodes = imported
        self.canvas._rebuild()
        self.cluster_sidebar.refresh()
        self.cluster_sidebar.select_cluster(cluster.id)
        self.canvas.centerOn(cluster.x, cluster.y)
        self._undo.push(self.state)
        self._update_status(f"{cluster.name}: {len(file_nodes)} Dateien verknüpft")
        QMessageBox.information(
            self,
            "Import abgeschlossen",
            f"Der Ordner '{cluster.name}' bildet einen Cluster mit {len(file_nodes)} verknüpften Dateipunkten.",
        )

    # ---------------------------------------------------------------- Neue Handler für Menü-Aktionen

    def _set_focus_cluster(self, cluster_id: str) -> None:
        """Setzt den Fokus auf einen Cluster (zentriert die Ansicht)."""
        cluster = self.state.clusters.get(cluster_id)
        if not cluster:
            return
        self.canvas.centerOn(cluster.x, cluster.y)
        self.canvas.set_zoom(1.0)
        self._update_status(f"Fokus: {cluster.name}")

    def _show_cluster_overview(self) -> None:
        """Zeigt die Übersicht aller Cluster."""
        dlg = ClusterOverviewDialog(self.state, self)
        dlg.exec()

    def _choose_palette(self) -> None:
        """Öffnet den Farbpalette-Auswahl-Dialog."""
        dlg = ColorPaletteDialog(self, "Standard")
        if dlg.exec() == QDialog.Accepted:
            palette = dlg.get_selected_palette()
            self._update_status(f"Farbpalette gewählt: {palette}")

    def _sort_clusters_by_importance(self) -> None:
        """Sortiert Cluster nach Bedeutung (manuelle Wichtigkeit)."""
        clusters = sorted(
            self.state.clusters.values(),
            key=lambda c: (-c.importance, c.name),
        )
        for idx, cl in enumerate(clusters):
            cl.sort_order = idx
        self.canvas._rebuild()
        self.cluster_sidebar.refresh()
        self._undo.push(self.state)
        self._update_status("Cluster nach Bedeutung sortiert")

    def _sort_clusters_by_count(self) -> None:
        """Sortiert Cluster nach Notizanzahl."""
        clusters = sorted(
            self.state.clusters.values(),
            key=lambda c: -len(self.state.cards_in_cluster(c.id)),
        )
        for idx, cl in enumerate(clusters):
            cl.sort_order = idx
        self.canvas._rebuild()
        self.cluster_sidebar.refresh()
        self._undo.push(self.state)
        self._update_status("Cluster nach Notizanzahl sortiert")

    def _show_statistics(self) -> None:
        """Zeigt den Statistik-Dialog."""
        dlg = StatisticsDialog(self.state, self)
        dlg.exec()

    def _show_duplicates(self) -> None:
        """Zeigt den Duplikat-Erkennungs-Dialog."""
        dlg = DuplicateDetectionDialog(self.state, self)
        dlg.exec()

    def _show_orphans(self) -> None:
        """Zeigt den Dialog für Waisen- und nicht zugeordnete Notizen."""
        dlg = OrphanCardsDialog(self.state, self)
        dlg.exec()

    def _export_cluster(self) -> None:
        """Exportiert einen einzelnen Cluster als JSON."""
        cid, ok = QInputDialog.getItem(
            self, "Cluster exportieren", "Cluster wählen:",
            [c.name for c in self.state.clusters.values()], 0, False
        )
        if not ok or not cid:
            return
        cluster = next((c for c in self.state.clusters.values() if c.name == cid), None)
        if not cluster:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Cluster exportieren", f"cluster_{cluster.name}.json", "JSON-Dateien (*.json)"
        )
        if not path:
            return
        import json as _json
        cluster_cards = self.state.cards_in_cluster(cluster.id)
        cluster_links = [
            l for l in self.state.links.values()
            if l.source_id in {c.id for c in cluster_cards}
            and l.target_id in {c.id for c in cluster_cards}
        ]
        export_data = {
            "cluster": cluster.to_dict(),
            "cards": [c.to_dict() for c in cluster_cards],
            "links": [l.to_dict() for l in cluster_links],
        }
        try:
            with open(path, "w", encoding="utf-8") as f:
                _json.dump(export_data, f, ensure_ascii=False, indent=2)
            QMessageBox.information(self, "Export", f"Cluster '{cluster.name}' exportiert.")
        except Exception as e:
            QMessageBox.critical(self, "Export-Fehler", str(e))

    def _export_graph(self) -> None:
        """Exportiert den gesamten Graphen als JSON."""
        path, _ = QFileDialog.getSaveFileName(
            self, "Gesamtgraph exportieren", "graph_export.json", "JSON-Dateien (*.json)"
        )
        if not path:
            return
        import json as _json
        try:
            data = {
                "cards": [c.to_dict() for c in self.state.cards.values()],
                "links": [l.to_dict() for l in self.state.links.values()],
                "clusters": [c.to_dict() for c in self.state.clusters.values()],
                "settings": self.state.settings.to_dict(),
            }
            with open(path, "w", encoding="utf-8") as f:
                _json.dump(data, f, ensure_ascii=False, indent=2)
            QMessageBox.information(self, "Export", "Gesamtgraph exportiert.")
        except Exception as e:
            QMessageBox.critical(self, "Export-Fehler", str(e))


def main() -> int:
    """Startet das Graphenfenster als eigenständige Anwendung."""
    import os
    if not os.environ.get('DISPLAY') and not os.environ.get('QT_QPA_PLATFORM'):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    app = QApplication(sys.argv)
    app.setApplicationName("TET Wissensgraph")
    state = GraphState()
    window = GraphWindow(state)
    window.show()
    return app.exec()