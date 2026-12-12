content = open("C:\\Users\\jan\\tet\\ui\\graph_window.py", "r", encoding="utf-8").read()

old1 = '''        menu.addAction("Nach Name", lambda: self.sort_requested.emit("name"))
        menu.addAction("Nach Notizanzahl", lambda: self.sort_requested.emit("count"))
        menu.addAction("Manuell", lambda: self.sort_requested.emit("manual"))'''
new1 = '''        menu.addAction("Nach Name", lambda: self.sort_requested.emit("name"))
        menu.addAction("Nach Notizanzahl", lambda: self.sort_requested.emit("count"))
        menu.addAction("Nach Wichtigkeit", lambda: self.sort_requested.emit("importance"))
        menu.addAction("Manuell", lambda: self.sort_requested.emit("manual"))'''

if old1 in content:
    content = content.replace(old1, new1)
    print("Sort menu updated")
else:
    print("Sort menu pattern not found")

old2 = '''    def _sort_clusters(self, mode: str) -> None:
        """Sortiert Cluster (nur Reihenfolge in der Liste, Positionen bleiben)."""
        self.cluster_sidebar.refresh()
        self._update_status(f"Cluster sortiert: {mode}")'''
new2 = '''    def _sort_clusters(self, mode: str) -> None:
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

if old2 in content:
    content = content.replace(old2, new2)
    print("_sort_clusters implemented")
else:
    print("_sort_clusters pattern not found")

open("C:\\Users\\jan\\tet\\ui\\graph_window.py", "w", encoding="utf-8").write(content)
print("Done")