"""window.

Aus ``ui/graph_window.py`` ausgegliedertes Modul des Pakets ``ui.graph``.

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

from .canvas import GraphCanvas, ClusterSidebar
from .dialogs import (
    NoteEditor,
    NewClusterDialog,
    DeleteConfirmDialog,
    ImportFolderDialog,
    ColorPaletteDialog,
    ClusterOverviewDialog,
    StatisticsDialog,
    DuplicateDetectionDialog,
    OrphanCardsDialog,
    ImportProgressDialog,
)
from .items import (
    BG_COLOR,
    CLUSTER_PALETTE,
    DEFAULT_CLUSTER_RADIUS,
    EDGE_COLOR,
    EDGE_SELECTED_COLOR,
    FILE_TYPE_COLORS,
    NODE_RADIUS,
    TEXT_COLOR,
)
from .helpers import (
    find_similar_cards,
    find_orphan_cards,
    find_uncategorized_cards,
    find_duplicate_cards,
    import_folder_as_cluster,
    file_color_for,
    _folder_import_files,
)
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