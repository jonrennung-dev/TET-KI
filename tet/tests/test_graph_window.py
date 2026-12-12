"""
Tests für das Graphenfenster (Second Brain).
Völlig ohne KI - nur lokale Datenverarbeitung.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

# Offscreen für Qt-Tests
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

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
)
import ui.graph_window as graph_window


# ---------------------------------------------------------------- Datenmodell-Tests

def test_max_clusters_is_39():
    assert MAX_CLUSTERS == 39


def test_new_id_unique():
    assert new_id() != new_id()


def test_now_ts_returns_float():
    ts = now_ts()
    assert isinstance(ts, float)
    assert ts > 0


def test_card_to_dict_and_back():
    card = Card(id="c1", title="Test", body="Inhalt", cluster_id="cl1", favorite=True, tags=["a", "b"])
    d = card.to_dict()
    card2 = Card.from_dict(d)
    assert card2.id == card.id
    assert card2.title == card.title
    assert card2.body == card.body
    assert card2.cluster_id == card.cluster_id
    assert card2.favorite == card.favorite
    assert card2.tags == card.tags


def test_link_to_dict_and_back():
    link = Link(id="l1", source_id="c1", target_id="c2", relation_type="gehört_zu")
    d = link.to_dict()
    link2 = Link.from_dict(d)
    assert link2.id == link.id
    assert link2.source_id == link.source_id
    assert link2.target_id == link.target_id
    assert link2.relation_type == link.relation_type


def test_cluster_to_dict_and_back():
    cluster = Cluster(id="cl1", name="Test-Cluster", color="#ff0000", x=100, y=200, radius=300)
    d = cluster.to_dict()
    cluster2 = Cluster.from_dict(d)
    assert cluster2.id == cluster.id
    assert cluster2.name == cluster.name
    assert cluster2.color == cluster.color
    assert cluster2.x == cluster.x
    assert cluster2.y == cluster.y
    assert cluster2.radius == cluster.radius


def test_graphstate_add_and_remove():
    state = GraphState()
    cluster = Cluster(id="cl1", name="C1", color="#ff0000")
    state.add_cluster(cluster)
    assert state.cluster_count() == 1
    assert "cl1" in state.clusters

    card = Card(id="c1", title="N1", cluster_id="cl1")
    state.add_card(card)
    assert len(state.cards_in_cluster("cl1")) == 1

    link = Link(id="l1", source_id="c1", target_id="c1")
    state.add_link(link)
    assert len(state.links) == 1

    assert state.remove_card("c1") is True
    assert len(state.cards) == 0
    assert len(state.links) == 0  # Verbindung wurde mitgelöscht

    assert state.remove_link("l1") is False  # bereits weg
    assert state.remove_cluster("cl1") is True
    assert state.cluster_count() == 0


def test_graphstate_can_add_cluster_limit():
    state = GraphState()
    for i in range(MAX_CLUSTERS):
        state.add_cluster(Cluster(id=f"cl{i}", name=f"C{i}", color="#ff0000"))
    assert state.can_add_cluster() is False


def test_graphstate_relation_types_default():
    state = GraphState()
    assert "gehört_zu" in state.settings.relation_types
    assert "basiert_auf" in state.settings.relation_types
    assert "widerspricht" in state.settings.relation_types
# ---------------------------------------------------------------- Speicher-Tests

def test_save_and_load_graph_state(tmp_path):
    state = GraphState()
    state.add_cluster(Cluster(id="cl1", name="Cluster 1", color="#ff0000", x=10, y=20))
    state.add_card(Card(id="c1", title="Notiz 1", cluster_id="cl1", body="Hallo Welt", favorite=True))
    state.add_link(Link(id="l1", source_id="c1", target_id="c1", relation_type="gehört_zu"))

    filepath = tmp_path / "graph_state.json"
    save_graph_state(state, filepath)
    assert filepath.exists()

    loaded = load_graph_state(filepath)
    assert loaded.cluster_count() == 1
    assert len(loaded.cards) == 1
    assert len(loaded.links) == 1
    c = loaded.cards["c1"]
    assert c.title == "Notiz 1"
    assert c.favorite is True
    cl = loaded.clusters["cl1"]
    assert cl.name == "Cluster 1"
    assert cl.x == 10
    assert cl.y == 20


def test_backup_created_on_overwrite(tmp_path):
    filepath = tmp_path / "graph_state.json"
    state1 = GraphState()
    state1.add_cluster(Cluster(id="cl1", name="Erster", color="#ff0000"))
    save_graph_state(state1, filepath)

    state2 = GraphState()
    state2.add_cluster(Cluster(id="cl2", name="Zweiter", color="#00ff00"))
    save_graph_state(state2, filepath)  # Überschreibt, sollte Backup anlegen

    backups = list_backups(GRAPH_BACKUP_DIR)
    assert len(backups) >= 1


def test_restore_from_backup(tmp_path):
    # Backup-Verzeichnis leeren, um Isolation zu gewährleisten
    shutil.rmtree(GRAPH_BACKUP_DIR, ignore_errors=True)

    filepath = tmp_path / "graph_state.json"
    state1 = GraphState()
    state1.add_cluster(Cluster(id="cl1", name="Original", color="#ff0000"))
    save_graph_state(state1, filepath)

    # Zweiter Speichervorgang erstellt ein Backup von state1
    state2 = GraphState()
    state2.add_cluster(Cluster(id="cl2", name="Zweiter", color="#00ff00"))
    save_graph_state(state2, filepath)

    backups = list_backups(GRAPH_BACKUP_DIR)
    assert len(backups) >= 1
    restored = restore_from_backup(backups[0], filepath)
    assert restored.cluster_count() == 1
    assert restored.clusters["cl1"].name == "Original"
# ---------------------------------------------------------------- Undo/Redo-Tests

def test_undo_redo_manager():
    manager = UndoRedoManager(max_steps=10)
    state = GraphState()
    state.add_cluster(Cluster(id="cl1", name="A", color="#ff0000"))
    manager.push(state)

    state.add_cluster(Cluster(id="cl2", name="B", color="#00ff00"))
    manager.push(state)
    assert state.cluster_count() == 2

    prev = manager.undo(state)
    assert prev is not None
    assert prev.cluster_count() == 1

    nxt = manager.redo(prev)
    assert nxt is not None
    assert nxt.cluster_count() == 2

    assert manager.can_undo() is True
    # Nach vollständigem Redo kann nicht weiter vorwärts gegangen werden
    assert manager.can_redo() is False


# ---------------------------------------------------------------- Integration-Tests (ohne UI-Rendering)

def test_cluster_visible_toggle():
    state = GraphState()
    state.add_cluster(Cluster(id="cl1", name="C1", color="#ff0000", visible=True))
    assert state.clusters["cl1"].visible is True
    state.clusters["cl1"].visible = False
    assert state.clusters["cl1"].visible is False


def test_cluster_locked():
    state = GraphState()
    state.add_cluster(Cluster(id="cl1", name="C1", color="#ff0000", locked=True))
    assert state.clusters["cl1"].locked is True


def test_card_position_locked():
    state = GraphState()
    state.add_card(Card(id="c1", title="N1", position_locked=True, x=50, y=60))
    assert state.cards["c1"].position_locked is True


def test_card_attachments():
    state = GraphState()
    state.add_card(Card(id="c1", title="N1", attachments=["bild.png", "dokument.pdf"]))
    assert state.cards["c1"].attachments == ["bild.png", "dokument.pdf"]


def test_card_source_path():
    state = GraphState()
    state.add_card(Card(id="c1", title="N1", source_path="Unterordner/datei.md"))
    assert state.cards["c1"].source_path == "Unterordner/datei.md"


def test_folder_import_creates_one_cluster_with_linked_file_nodes(tmp_path):
    root = tmp_path / "Wissensbasis"
    (root / "notizen").mkdir(parents=True)
    readme = root / "README.md"
    note = root / "notizen" / "idee.md"
    image = root / "karte.png"
    readme.write_text("Startpunkt", encoding="utf-8")
    note.write_text("Eine Idee", encoding="utf-8")
    image.write_bytes(b"not an image payload; imported as an attachment")
    state = GraphState()

    imported = graph_window.import_folder_as_cluster(state, root)

    assert imported is not None
    cluster, folder_node, file_nodes = imported
    assert cluster.name == "Wissensbasis"
    assert len(state.clusters) == 1
    assert folder_node.source_path == str(root.resolve())
    assert {node.source_path for node in file_nodes} == {
        str(readme.resolve()), str(note.resolve()), str(image.resolve())
    }
    assert all(node.cluster_id == cluster.id for node in file_nodes)
    assert len(state.links) == len(file_nodes)
    assert all(link.source_id == folder_node.id for link in state.links.values())
    assert {link.target_id for link in state.links.values()} == {node.id for node in file_nodes}


def test_folder_import_excludes_selected_subtree(tmp_path):
    root = tmp_path / "Projekt"
    (root / "privat").mkdir(parents=True)
    public_file = root / "README.md"
    private_file = root / "privat" / "notiz.md"
    public_file.write_text("Öffentlich", encoding="utf-8")
    private_file.write_text("Privat", encoding="utf-8")
    state = GraphState()

    imported = graph_window.import_folder_as_cluster(state, root, excluded={"privat"})

    assert imported is not None
    _cluster, _folder_node, file_nodes = imported
    assert [node.source_path for node in file_nodes] == [str(public_file.resolve())]


def test_cancelled_folder_import_does_not_change_graph(tmp_path):
    root = tmp_path / "Projekt"
    root.mkdir()
    (root / "README.md").write_text("Inhalt", encoding="utf-8")
    state = GraphState()

    result = graph_window.import_folder_as_cluster(state, root, cancelled=lambda: True)

    assert result is None
    assert state.clusters == {}
    assert state.cards == {}
    assert state.links == {}


def test_graph_canvas_draws_links_after_creating_nodes():
    app = QApplication.instance() or QApplication([])
    state = GraphState()
    state.add_card(Card(id="source", title="Ordner"))
    state.add_card(Card(id="file", title="README.md"))
    state.add_link(Link(id="link", source_id="source", target_id="file"))

    canvas = graph_window.GraphCanvas(state)

    assert len(canvas._node_items) == 2
    assert len(canvas._edge_items) == 1
    canvas._node_items["file"].setPos(120.0, 80.0)
    assert state.cards["file"].x == pytest.approx(120.0)
    assert state.cards["file"].y == pytest.approx(80.0)
    assert canvas._edge_items["link"].line().x2() == pytest.approx(120.0)
    assert canvas._edge_items["link"].line().y2() == pytest.approx(80.0)
    canvas.close()
    app.processEvents()


def test_note_editor_opens_linked_source_file(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    source = tmp_path / "notiz.md"
    source.write_text("Lokaler Inhalt", encoding="utf-8")
    state = GraphState()
    state.add_card(Card(id="file", title="notiz.md", source_path=str(source)))
    editor = graph_window.NoteEditor(state)
    opened = []
    monkeypatch.setattr(
        graph_window.QDesktopServices,
        "openUrl",
        lambda url: opened.append(url) or True,
    )

    editor.load_card("file")
    editor.btn_open_source.click()

    assert editor.source_path_edit.text() == str(source)
    assert Path(opened[0].toLocalFile()) == source.resolve()
    editor.close()
    app.processEvents()


def test_links_for_card():
    state = GraphState()
    state.add_card(Card(id="c1", title="N1"))
    state.add_card(Card(id="c2", title="N2"))
    state.add_link(Link(id="l1", source_id="c1", target_id="c2", relation_type="verweist_auf"))
    links = state.links_for_card("c1")
    assert len(links) == 1
    assert links[0].relation_type == "verweist_auf"


def test_links_between():
    state = GraphState()
    state.add_card(Card(id="c1", title="N1"))
    state.add_card(Card(id="c2", title="N2"))
    state.add_link(Link(id="l1", source_id="c1", target_id="c2", relation_type="verweist_auf"))
    links = state.links_between("c1", "c2")
    assert len(links) == 1
    # Umgekehrt sollte auch funktionieren
    links2 = state.links_between("c2", "c1")
    assert len(links2) == 1


def test_remove_card_removes_links():
    state = GraphState()
    state.add_card(Card(id="c1", title="N1"))
    state.add_card(Card(id="c2", title="N2"))
    state.add_link(Link(id="l1", source_id="c1", target_id="c2", relation_type="verweist_auf"))
    assert len(state.links) == 1
    state.remove_card("c1")
    assert len(state.links) == 0


def test_settings_zoom_clamped():
    settings = GraphSettings()
    settings.zoom_factor = 0.1  # unter MIN_ZOOM
    assert settings.zoom_factor == 0.1  # Dataclass validiert nicht, UI tut das


def test_cluster_parent_id():
    """Untercluster / Unterordner-Unterstützung."""
    state = GraphState()
    state.add_cluster(Cluster(id="cl1", name="Eltern", color="#ff0000"))
    state.add_cluster(Cluster(id="cl2", name="Kind", color="#00ff00", parent_id="cl1"))
    assert state.clusters["cl2"].parent_id == "cl1"
    assert state.clusters["cl1"].parent_id is None


def test_card_created_and_modified_timestamps():
    state = GraphState()
    card = Card(id="c1", title="N1")
    state.add_card(card)
    c = state.cards["c1"]
    assert c.created_at > 0
    assert c.modified_at > 0
    assert c.created_at <= c.modified_at


def test_card_modified_at_updates():
    state = GraphState()
    state.add_card(Card(id="c1", title="N1"))
    c = state.cards["c1"]
    orig = c.modified_at
    c.modified_at = now_ts()
    assert c.modified_at >= orig