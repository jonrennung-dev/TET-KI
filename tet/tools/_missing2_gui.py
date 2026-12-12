# GraphCanvas
class GraphCanvas(QGraphicsView):
    node_double_clicked = Signal(str)
    node_right_clicked = Signal(str, QPointF)
    cluster_right_clicked = Signal(str, QPointF)
    background_double_clicked = Signal(QPointF)
    background_right_clicked = Signal(QPointF)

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

    def _rebuild(self) -> None:
        self._scene.clear()
        self._cluster_items.clear()
        self._node_items.clear()
        self._edge_items.clear()
        for link in self.state.links.values():
            src_card = self.state.cards.get(link.source_id)
            tgt_card = self.state.cards.get(link.target_id)
            if not src_card or not tgt_card:
                continue
            src_node = self._node_items.get(link.source_id)
            tgt_node = self._node_items.get(link.target_id)
            if src_node is None or tgt_node is None:
                continue
            edge = EdgeItem(link, src_node.pos(), tgt_node.pos())
            self._scene.addItem(edge)
            self._edge_items[link.id] = edge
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
        for edge in self._edge_items.values():
            edge.setZValue(-1)
        self._update_node_labels()
        self._update_counts()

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

    def _create_link_between(self, source_id: str, target_id: str) -> None:
        existing = self.state.links_between(source_id, target_id)
        if existing:
            self.state.remove_link(existing[0].id)
        else:
            link = Link(id=new_id(), source_id=source_id, target_id=target_id)
            self.state.add_link(link)
        self._rebuild()