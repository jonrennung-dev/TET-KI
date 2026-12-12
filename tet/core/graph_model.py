"""
Datenmodelle fuer den Graphen-Ordner (Second Brain).

Enthaelt die zentralen Datenstrukturen fuer Notizen (Karten), Verbindungen,
Cluster und den Gesamtzustand des Graphen. Reine Python-Dataclasses,
ohne Abhaengigkeit von Qt oder Kamera.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

MAX_CLUSTERS = 39

DEFAULT_RELATION_TYPES = [
    "gehört_zu",
    "basiert_auf",
    "verweist_auf",
    "ist_verwandt_mit",
    "erweitert",
    "widerspricht",
]


def new_id() -> str:
    """Erzeugt eine neue eindeutige ID."""
    return uuid.uuid4().hex


def now_ts() -> float:
    """Gibt den aktuellen Zeitstempel zurueck."""
    return datetime.now().timestamp()


@dataclass
class Card:
    """Eine Notizkarte im Graphen."""

    id: str
    title: str
    body: str = ""
    cluster_id: Optional[str] = None
    x: float = 0.0
    y: float = 0.0
    color: str = "#38bdf8"  # helles Cyan als Standard
    grabbed: bool = False
    locked: bool = False
    favorite: bool = False
    label: str = ""  # kurze Beschriftung unter dem Titel
    tags: list[str] = field(default_factory=list)
    attachments: list[str] = field(default_factory=list)  # relative Dateipfade
    position_locked: bool = False
    source_path: str = ""  # urspruenglicher Import-Pfad (ordnerbasiert)
    size: str = "normal"  # "normal" oder "klein" (fuer Datei-Punkte in Clustern)
    created_at: float = field(default_factory=now_ts)
    modified_at: float = field(default_factory=now_ts)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "body": self.body,
            "cluster_id": self.cluster_id,
            "x": self.x,
            "y": self.y,
            "color": self.color,
            "grabbed": self.grabbed,
            "locked": self.locked,
            "favorite": self.favorite,
            "label": self.label,
            "tags": list(self.tags),
            "attachments": list(self.attachments),
            "position_locked": self.position_locked,
            "source_path": self.source_path,
            "size": self.size,
            "created_at": self.created_at,
            "modified_at": self.modified_at,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Card":
        return cls(
            id=d["id"],
            title=d.get("title", ""),
            body=d.get("body", ""),
            cluster_id=d.get("cluster_id"),
            x=float(d.get("x", 0.0)),
            y=float(d.get("y", 0.0)),
            color=d.get("color", "#38bdf8"),
            grabbed=bool(d.get("grabbed", False)),
            locked=bool(d.get("locked", False)),
            favorite=bool(d.get("favorite", False)),
            label=d.get("label", ""),
            tags=list(d.get("tags", [])),
            attachments=list(d.get("attachments", [])),
            position_locked=bool(d.get("position_locked", False)),
            source_path=d.get("source_path", ""),
            size=d.get("size", "normal"),
            created_at=float(d.get("created_at", now_ts())),
            modified_at=float(d.get("modified_at", now_ts())),
        )


@dataclass
class Link:
    """Eine Verbindung zwischen zwei Notizen."""

    id: str
    source_id: str
    target_id: str
    relation_type: str = "verwandt"  # z.B. 'gehört_zu', 'basiert_auf', 'verweist_auf'
    created_at: float = field(default_factory=now_ts)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "source_id": self.source_id,
            "target_id": self.target_id,
            "relation_type": self.relation_type,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Link":
        return cls(
            id=d["id"],
            source_id=d["source_id"],
            target_id=d["target_id"],
            relation_type=d.get("relation_type", "verwandt"),
            created_at=float(d.get("created_at", now_ts())),
        )


@dataclass
class Cluster:
    """Eine Wissensinsel / Cluster im Graphen."""

    id: str
    name: str
    color: str = "#a78bfa"  # helles Violett als Standard
    x: float = 0.0
    y: float = 0.0
    radius: float = 220.0
    locked: bool = False
    visible: bool = True
    expanded: bool = True
    parent_id: Optional[str] = None  # fuer Untercluster / Unterordner
    importance: int = 0  # 0 = normal, hoeher = wichtiger (manuelle Bedeutungsortierung)
    sort_order: int = 0  # manuelle Sortierreihenfolge
    created_at: float = field(default_factory=now_ts)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "color": self.color,
            "x": self.x,
            "y": self.y,
            "radius": self.radius,
            "locked": self.locked,
            "visible": self.visible,
            "expanded": self.expanded,
            "parent_id": self.parent_id,
            "importance": self.importance,
            "sort_order": self.sort_order,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Cluster":
        return cls(
            id=d["id"],
            name=d.get("name", ""),
            color=d.get("color", "#a78bfa"),
            x=float(d.get("x", 0.0)),
            y=float(d.get("y", 0.0)),
            radius=float(d.get("radius", 220.0)),
            locked=bool(d.get("locked", False)),
            visible=bool(d.get("visible", True)),
            expanded=bool(d.get("expanded", True)),
            parent_id=d.get("parent_id"),
            importance=int(d.get("importance", 0)),
            sort_order=int(d.get("sort_order", 0)),
            created_at=float(d.get("created_at", now_ts())),
        )


@dataclass
class GraphSettings:
    """Globale Einstellungen fuer den Graphen-View."""

    theme_mode: str = "dunkel"
    show_labels: bool = True
    show_particles: bool = False
    auto_layout: bool = False
    snap_to_grid: bool = False
    zoom_factor: float = 1.0
    relation_types: list[str] = field(default_factory=lambda: list(DEFAULT_RELATION_TYPES))
    min_zoom: float = 0.2
    max_zoom: float = 3.0

    def to_dict(self) -> dict:
        return {
            "theme_mode": self.theme_mode,
            "show_labels": self.show_labels,
            "show_particles": self.show_particles,
            "auto_layout": self.auto_layout,
            "snap_to_grid": self.snap_to_grid,
            "zoom_factor": self.zoom_factor,
            "relation_types": list(self.relation_types),
            "min_zoom": self.min_zoom,
            "max_zoom": self.max_zoom,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "GraphSettings":
        return cls(
            theme_mode=d.get("theme_mode", "dunkel"),
            show_labels=bool(d.get("show_labels", True)),
            show_particles=bool(d.get("show_particles", False)),
            auto_layout=bool(d.get("auto_layout", False)),
            snap_to_grid=bool(d.get("snap_to_grid", False)),
            zoom_factor=float(d.get("zoom_factor", 1.0)),
            relation_types=list(d.get("relation_types", DEFAULT_RELATION_TYPES)),
            min_zoom=float(d.get("min_zoom", 0.2)),
            max_zoom=float(d.get("max_zoom", 3.0)),
        )


@dataclass
class GraphState:
    """Vollstaendiger Zustand des Graphen-Decks."""

    cards: dict[str, Card] = field(default_factory=dict)
    links: dict[str, Link] = field(default_factory=dict)
    clusters: dict[str, Cluster] = field(default_factory=dict)
    settings: GraphSettings = field(default_factory=GraphSettings)
    scene_reset_count: int = 0
    last_modified: float = field(default_factory=now_ts)

    def add_card(self, karte: Card) -> None:
        """Fuegt eine Notiz hinzu oder aktualisiert sie."""
        self.cards[karte.id] = karte
        self.last_modified = now_ts()

    def add_link(self, link: Link) -> None:
        """Fuegt eine Verbindung hinzu oder aktualisiert sie."""
        self.links[link.id] = link
        self.last_modified = now_ts()

    def add_cluster(self, cluster: Cluster) -> None:
        """Fuegt einen Cluster hinzu oder aktualisiert ihn."""
        self.clusters[cluster.id] = cluster
        self.last_modified = now_ts()

    def remove_card(self, card_id: str) -> bool:
        """Entfernt eine Notiz und alle dazu gehoerenden Verbindungen."""
        if card_id not in self.cards:
            return False
        del self.cards[card_id]
        to_remove = [lid for lid, l in self.links.items() if l.source_id == card_id or l.target_id == card_id]
        for lid in to_remove:
            del self.links[lid]
        self.last_modified = now_ts()
        return True

    def remove_link(self, link_id: str) -> bool:
        """Entfernt eine Verbindung."""
        if link_id in self.links:
            del self.links[link_id]
            self.last_modified = now_ts()
            return True
        return False

    def remove_cluster(self, cluster_id: str) -> bool:
        """Entfernt einen Cluster (nicht die zugehoerigen Notizen automatisch)."""
        if cluster_id not in self.clusters:
            return False
        del self.clusters[cluster_id]
        self.last_modified = now_ts()
        return True

    def cards_in_cluster(self, cluster_id: str) -> list[Card]:
        """Gibt alle Notizen eines Clusters zurueck."""
        return [c for c in self.cards.values() if c.cluster_id == cluster_id]

    def links_between(self, source_id: str, target_id: str) -> list[Link]:
        """Gibt alle Verbindungen zwischen zwei Notizen (beide Richtungen)."""
        return [
            l for l in self.links.values()
            if (l.source_id == source_id and l.target_id == target_id)
            or (l.source_id == target_id and l.target_id == source_id)
        ]

    def links_for_card(self, card_id: str) -> list[Link]:
        """Gibt alle Verbindungen einer Notiz zurueck."""
        return [l for l in self.links.values() if l.source_id == card_id or l.target_id == card_id]

    def cluster_count(self) -> int:
        return len(self.clusters)

    def can_add_cluster(self) -> bool:
        return len(self.clusters) < MAX_CLUSTERS
