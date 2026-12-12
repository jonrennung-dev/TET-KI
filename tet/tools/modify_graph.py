#!/usr/bin/env python3
"""Modifikations-Skript fuer graph_window.py - fuegt fehlende Features hinzu."""

content = open("C:\\Users\\jan\\tet\\ui\\graph_window.py", "r", encoding="utf-8").read()
changes = []

# 1. Fix CLUSTER_PALETTE reference in NewClusterDialog
old = 'self._selected_color = CLUSTER_PALETTE[0]'
new = 'self._selected_color = CLUSTER_PALETTES["Standard"][0]'
if old in content:
    content = content.replace(old, new)
    changes.append("Fixed CLUSTER_PALETTE reference")
else:
    changes.append("WARNING: CLUSTER_PALETTE fix not found")

# 2. Add importance field to NewClusterDialog _setup_ui
old = '''        self.color_preview = QFrame()
        self.color_preview.setFixedSize(40, 20)
        self.color_preview.setStyleSheet("border: 1px solid #334155;")
        layout.addWidget(self.color_preview)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)'''
new = '''        self.color_preview = QFrame()
        self.color_preview.setFixedSize(40, 20)
        self.color_preview.setStyleSheet("border: 1px solid #334155;")
        layout.addWidget(self.color_preview)

        layout.addWidget(QLabel("Wichtigkeit (0=normal):"))
        self.importance_spin = QSpinBox()
        self.importance_spin.setRange(0, 100)
        self.importance_spin.setValue(0)
        layout.addWidget(self.importance_spin)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)'''
if old in content:
    content = content.replace(old, new)
    changes.append("Added importance to NewClusterDialog UI")
else:
    changes.append("WARNING: NewClusterDialog UI pattern not found")

# 3. Load importance in NewClusterDialog init
old = '''        if cluster:
            self.name_edit.setText(cluster.name)
            self._selected_color = cluster.color
        else:
            self._selected_color = CLUSTER_PALETTES["Standard"][0]
        self._update_color_preview()'''
new = '''        if cluster:
            self.name_edit.setText(cluster.name)
            self._selected_color = cluster.color
            self.importance_spin.setValue(cluster.importance)
        else:
            self._selected_color = CLUSTER_PALETTES["Standard"][0]
        self._update_color_preview()'''
if old in content:
    content = content.replace(old, new)
    changes.append("Added importance loading to NewClusterDialog init")
else:
    changes.append("WARNING: NewClusterDialog init pattern not found")
# 14. Add export methods before _save_state
old = '    def _save_state(self) -> None:'
new = '''    def _export_cluster(self) -> None:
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

    def _save_state(self) -> None:'''
if old in content:
    content = content.replace(old, new, 1)
    changes.append("Added export methods")
else:
    changes.append("WARNING: _save_state pattern not found")

# 15. Add export menu items
old = '        m_file.addAction("Speichern unter…", self._save_as)'
new = '''        m_file.addAction("Speichern unter…", self._save_as)
        m_file.addSeparator()
        m_file.addAction("Cluster exportieren…", self._export_cluster)
        m_file.addAction("Gesamten Graphen exportieren…", self._export_graph)'''
if old in content:
    content = content.replace(old, new)
    changes.append("Added export menu items")
else:
    changes.append("WARNING: file menu pattern not found")

open("C:\\Users\\jan\\tet\\ui\\graph_window.py", "w", encoding="utf-8").write(content)
print("=== graph_window.py updated successfully ===")
for c in changes:
    print(f"  - {c}")
# 12. Add statistics and overview menu items
old = '        m_edit.addAction("Cluster hinzufügen", self._add_cluster)'
new = '''        m_edit.addAction("Cluster hinzufügen", self._add_cluster)
        m_edit.addSeparator()
        m_edit.addAction("Statistiken", self._show_statistics)
        m_edit.addAction("Cluster-Übersicht", self._show_cluster_overview)'''
if old in content:
    content = content.replace(old, new)
    changes.append("Added statistics and overview menu items")
else:
    changes.append("WARNING: menu pattern not found")

# 13. Add _show_statistics and _show_cluster_overview methods before _undo_action
old = '    def _undo_action(self) -> None:'
new = '''    def _show_statistics(self) -> None:
        dlg = StatisticsDialog(self.state, self)
        dlg.exec()

    def _show_cluster_overview(self) -> None:
        """Zeigt alle Cluster in einer uebersichtlichen Liste."""
        lines = []
        for cid, cl in sorted(self.state.clusters.items(), key=lambda x: -len(self.state.cards_in_cluster(x[0]))):
            count = len(self.state.cards_in_cluster(cid))
            status = "sichtbar" if cl.visible else "ausgeblendet"
            locked = " (fest)" if cl.locked else ""
            parent = f" -> unter {self.state.clusters[cl.parent_id].name}" if cl.parent_id and cl.parent_id in self.state.clusters else ""
            lines.append(f"{cl.name}: {count} Notizen, {status}{locked}{parent}")
        text = "\\n".join(lines) if lines else "Keine Cluster vorhanden."
        QMessageBox.information(self, "Cluster-Uebersicht", text)

    def _undo_action(self) -> None:'''
if old in content:
    content = content.replace(old, new, 1)
    changes.append("Added _show_statistics and _show_cluster_overview methods")
else:
    changes.append("WARNING: _undo_action pattern not found")
# 11. Add StatisticsDialog class before GraphWindow
old = 'class GraphWindow(QMainWindow):'
new = '''class StatisticsDialog(QDialog):
    """Zeigt Statistiken zu Notizen, Clustern und Verbindungen."""

    def __init__(self, state: GraphState, parent=None) -> None:
        super().__init__(parent)
        self.state = state
        self.setWindowTitle("Statistiken")
        self.setModal(True)
        self.resize(400, 300)
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)

        layout.addWidget(QLabel("Uebersicht"))
        layout.addWidget(QLabel(f"Cluster: {len(self.state.clusters)} / {MAX_CLUSTERS}"))
        layout.addWidget(QLabel(f"Notizen: {len(self.state.cards)}"))
        layout.addWidget(QLabel(f"Verbindungen: {len(self.state.links)}"))

        layout.addSpacing(12)
        layout.addWidget(QLabel("Cluster-Details"))
        for cid, cl in sorted(self.state.clusters.items(), key=lambda x: -len(self.state.cards_in_cluster(x[0]))):
            count = len(self.state.cards_in_cluster(cid))
            layout.addWidget(QLabel(f"  {cl.name}: {count} Notizen (Wichtigkeit: {cl.importance})"))

        layout.addSpacing(12)
        layout.addWidget(QLabel("Waisen-Notizen (ohne Verbindungen)"))
        orphans = [cid for cid, c in self.state.cards.items()
                   if not any(l.source_id == cid or l.target_id == cid for l in self.state.links.values())]
        layout.addWidget(QLabel(f"  Anzahl: {len(orphans)}"))

        layout.addSpacing(12)
        layout.addWidget(QLabel("Nicht zugeordnete Notizen (ohne Cluster)"))
        uncategorized = [cid for cid, c in self.state.cards.items() if not c.cluster_id]
        layout.addWidget(QLabel(f"  Anzahl: {len(uncategorized)}"))

        buttons = QDialogButtonBox(QDialogButtonBox.Ok)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)


class GraphWindow(QMainWindow):'''
if old in content:
    content = content.replace(old, new, 1)
    changes.append("Added StatisticsDialog class")
else:
    changes.append("WARNING: GraphWindow class pattern not found")
# 9. Add "Nach Wichtigkeit" to sort menu
old = '''        menu.addAction("Nach Name", lambda: self.sort_requested.emit("name"))
        menu.addAction("Nach Notizanzahl", lambda: self.sort_requested.emit("count"))
        menu.addAction("Manuell", lambda: self.sort_requested.emit("manual"))'''
new = '''        menu.addAction("Nach Name", lambda: self.sort_requested.emit("name"))
        menu.addAction("Nach Notizanzahl", lambda: self.sort_requested.emit("count"))
        menu.addAction("Nach Wichtigkeit", lambda: self.sort_requested.emit("importance"))
        menu.addAction("Manuell", lambda: self.sort_requested.emit("manual"))'''
if old in content:
    content = content.replace(old, new)
    changes.append("Added importance sort option")
else:
    changes.append("WARNING: sort menu pattern not found")

# 10. Implement _sort_clusters properly
old = '''    def _sort_clusters(self, mode: str) -> None:
        """Sortiert Cluster (nur Reihenfolge in der Liste, Positionen bleiben)."""
        self.cluster_sidebar.refresh()
        self._update_status(f"Cluster sortiert: {mode}")'''
new = '''    def _sort_clusters(self, mode: str) -> None:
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
        self._update_status(f"Cluster sortiert: {mode}")'''
if old in content:
    content = content.replace(old, new)
    changes.append("Implemented _sort_clusters")
else:
    changes.append("WARNING: _sort_clusters pattern not found")
# 4. Update get_values to return importance
old = '''    def get_values(self) -> tuple[str, str]:
        return self.name_edit.text().strip(), self._selected_color'''
new = '''    def get_values(self) -> tuple[str, str, int]:
        return self.name_edit.text().strip(), self._selected_color, self.importance_spin.value()'''
if old in content:
    content = content.replace(old, new)
    changes.append("Updated get_values to return importance")
else:
    changes.append("WARNING: get_values pattern not found")

# 5. Update _add_cluster call
old = '''        dlg = NewClusterDialog(self)
        if dlg.exec() == QDialog.Accepted:
            name, color = dlg.get_values()'''
new = '''        dlg = NewClusterDialog(self)
        if dlg.exec() == QDialog.Accepted:
            name, color, importance = dlg.get_values()'''
if old in content:
    content = content.replace(old, new)
    changes.append("Updated _add_cluster call")
else:
    changes.append("WARNING: _add_cluster call pattern not found")

# 6. Cluster creation with importance
old = '''            cluster = Cluster(id=new_id(), name=name, color=color)
            self.state.add_cluster(cluster)'''
new = '''            cluster = Cluster(id=new_id(), name=name, color=color, importance=importance)
            self.state.add_cluster(cluster)'''
if old in content:
    content = content.replace(old, new)
    changes.append("Updated Cluster creation with importance")
else:
    changes.append("WARNING: Cluster creation pattern not found")

# 7. Update _rename_selected_cluster call
old = '''        dlg = NewClusterDialog(self, cluster)
        if dlg.exec() == QDialog.Accepted:
            name, color = dlg.get_values()'''
new = '''        dlg = NewClusterDialog(self, cluster)
        if dlg.exec() == QDialog.Accepted:
            name, color, importance = dlg.get_values()'''
if old in content:
    content = content.replace(old, new)
    changes.append("Updated _rename_selected_cluster call")
else:
    changes.append("WARNING: _rename call pattern not found")

# 8. Cluster rename assignment with importance
old = '''            cluster.name = name
            cluster.color = color'''
new = '''            cluster.name = name
            cluster.color = color
            cluster.importance = importance'''
if old in content:
    content = content.replace(old, new)
    changes.append("Updated cluster rename assignment")
else:
    changes.append("WARNING: rename assignment pattern not found")