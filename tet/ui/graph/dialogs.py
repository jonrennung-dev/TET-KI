"""dialogs.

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
    CLUSTER_GLOW,
    TEXT_COLOR,
    MUTED_COLOR,
    EDGE_COLOR,
    EDGE_SELECTED_COLOR,
    NODE_BORDER,
    NODE_RADIUS,
    NODE_RADIUS_LARGE,
    NODE_RADIUS_SMALL,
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

