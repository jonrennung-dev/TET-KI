"""Paket `ui.graph`.

Aufteilung der ehemaligen Datei ``ui/graph_window.py`` in getrennte Module.
Dieses Paket dient primär als Re-Export-Schicht, damit bestehende Importe
(``from ui.graph_window import GraphWindow`` etc.) weiterhin funktionieren.

Public API (alle Namen, die früher aus ``ui.graph_window`` importiert wurden,
sind hier wieder verfügbar):

    GraphWindow, GraphCanvas, GraphState, NoteEditor, ClusterSidebar,
    EdgeItem, NodeItem, ClusterItem,
    Cluster, Card, Link,
    CLUSTER_PALETTE, CLUSTER_PALETTES, FILE_TYPE_COLORS,
    find_duplicate_cards, find_orphan_cards, find_uncategorized_cards,
    find_similar_cards, import_folder_as_cluster, file_color_for,
    NewClusterDialog, DeleteConfirmDialog, ImportFolderDialog,
    ColorPaletteDialog, ClusterOverviewDialog, StatisticsDialog,
    DuplicateDetectionDialog, OrphanCardsDialog, ImportProgressDialog,
    MAX_CLUSTERS, DEFAULT_CLUSTER_RADIUS, NODE_RADIUS, ...
"""

from .helpers import (
    find_similar_cards,
    find_orphan_cards,
    find_uncategorized_cards,
    find_duplicate_cards,
    import_folder_as_cluster,
    file_color_for,
    _normalize_text,
    _text_similarity,
    _folder_import_files,
    FOLDER_TEXT_SUFFIXES,
    FOLDER_IGNORED_DIRS,
    MAX_IMPORTED_TEXT_BYTES,
)
from .items import (
    EdgeItem,
    NodeItem,
    ClusterItem,
    CLUSTER_PALETTE,
    CLUSTER_PALETTES,
    FILE_TYPE_COLORS,
    DEFAULT_CLUSTER_RADIUS,
    NODE_RADIUS,
    NODE_RADIUS_LARGE,
    NODE_RADIUS_SMALL,
    MIN_ZOOM,
    MAX_ZOOM,
    ZOOM_STEP,
    GRID_SIZE,
    BG_COLOR,
    CLUSTER_GLOW,
    TEXT_COLOR,
    MUTED_COLOR,
    EDGE_COLOR,
    EDGE_SELECTED_COLOR,
    NODE_BORDER,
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
from .window import GraphWindow

__all__ = [
    "GraphWindow",
    "GraphCanvas",
    "NoteEditor",
    "ClusterSidebar",
    "EdgeItem",
    "NodeItem",
    "ClusterItem",
    "Cluster",
    "Card",
    "Link",
    "CLUSTER_PALETTE",
    "CLUSTER_PALETTES",
    "FILE_TYPE_COLORS",
    "find_duplicate_cards",
    "find_orphan_cards",
    "find_uncategorized_cards",
    "find_similar_cards",
    "import_folder_as_cluster",
    "file_color_for",
    "NewClusterDialog",
    "DeleteConfirmDialog",
    "ImportFolderDialog",
    "ColorPaletteDialog",
    "ClusterOverviewDialog",
    "StatisticsDialog",
    "DuplicateDetectionDialog",
    "OrphanCardsDialog",
    "ImportProgressDialog",
    "MAX_CLUSTERS",
    "DEFAULT_CLUSTER_RADIUS",
    "NODE_RADIUS",
    "NODE_RADIUS_LARGE",
    "NODE_RADIUS_SMALL",
    "MIN_ZOOM",
    "MAX_ZOOM",
    "ZOOM_STEP",
    "GRID_SIZE",
    "BG_COLOR",
    "CLUSTER_GLOW",
    "TEXT_COLOR",
    "MUTED_COLOR",
    "EDGE_COLOR",
    "EDGE_SELECTED_COLOR",
    "NODE_BORDER",
]

# Re-Export von GraphState und den Data-Modellen, damit alte Importe weitergehen.
from core.graph_model import GraphState, Cluster, Card, Link  # noqa: F401
from core.graph_storage import MAX_CLUSTERS  # noqa: F401