"""canvas.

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

from .items import (
    BG_COLOR,
    CLUSTER_PALETTE,
    EdgeItem,
    NodeItem,
    ClusterItem,
)

# ---------------------------------------------------------------- GraphCanvas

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


