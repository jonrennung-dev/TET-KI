"""items.

Aus ``ui/graph_window.py`` ausgegliedertes Modul des Pakets ``ui.graph``.

"""

from __future__ import annotations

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
    AUTOSAVE_INTERVAL_MS,
)

# ---------------------------------------------------------------- Design-Tokens & Konstanten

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

