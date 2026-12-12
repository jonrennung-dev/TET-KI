# ---------------------------------------------------------------- Grafik-Items


class EdgeItem(QGraphicsLineItem):
    """Eine Verbindung zwischen zwei Notizen-Knoten."""

    def __init__(self, link: Link, source_pos: QPointF, target_pos: QPointF) -> None:
        super().__init__()
        self.link_id = link.id
        self.relation_type = link.relation_type
        self.setLine(source_pos.x(), source_pos.y(), target_pos.x(), target_pos.y())
        self.setPen(QPen(EDGE_COLOR, 1.5))
        self.setZValue(-1)
        self.setAcceptHoverEvents(True)
        self._hovered = False

    def set_hovered(self, hovered: bool) -> None:
        self._hovered = hovered
        color = EDGE_SELECTED_COLOR if hovered else EDGE_COLOR
        width = 2.5 if hovered else 1.5
        self.setPen(QPen(color, width))

    def update_position(self, source_pos: QPointF, target_pos: QPointF) -> None:
        self.setLine(source_pos.x(), source_pos.y(), target_pos.x(), target_pos.y())


class NodeItem(QGraphicsEllipseItem):
    """Ein Notizen-Knoten (leuchtender Punkt) im Graphen."""

    def __init__(self, card: Card, cluster_color: str) -> None:
        super().__init__(-NODE_RADIUS, -NODE_RADIUS, NODE_RADIUS * 2, NODE_RADIUS * 2)
        self.card_id = card.id
        self._card_color = card.color
        self.setBrush(QColor(card.color))
        self.setPen(QPen(NODE_BORDER, 1.5))
        self.setFlag(QGraphicsItem.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.ItemSendsGeometryChanges, True)
        self.setAcceptHoverEvents(True)
        self.setZValue(10)
        self._label_item: Optional[QGraphicsTextItem] = None
        self._label_shown = False
        self._create_label(card.title)

    def _create_label(self, title: str) -> None:
        self._label_item = QGraphicsTextItem(title, self)
        self._label_item.setDefaultColor(TEXT_COLOR)
        font = QFont("Segoe UI", 8)
        self._label_item.setFont(font)
        self._label_item.setPos(-NODE_RADIUS - 2, -NODE_RADIUS - 16)
        self._label_item.setVisible(False)

    def set_label_visible(self, visible: bool) -> None:
        self._label_shown = visible
        if self._label_item:
            self._label_item.setVisible(visible and self.isSelected())

    def hoverEnterEvent(self, event) -> None:
        self.setBrush(QColor(self._card_color).lighter(130))
        self.setPen(QPen(TEXT_COLOR, 2.0))
        self.set_rect(NODE_RADIUS_LARGE)
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event) -> None:
        self.setBrush(QColor(self._card_color))
        self.setPen(QPen(NODE_BORDER, 1.5))
        self.set_rect(NODE_RADIUS)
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
        self.setBrush(QColor(cluster.color))
        self.setPen(QPen(Qt.NoPen))
        self.setZValue(5)
        self.setAcceptHoverEvents(True)
        self._label_item: Optional[QGraphicsTextItem] = None
        self._count_item: Optional[QGraphicsTextItem] = None
        self._create_labels(cluster.name, 0)
        self._hovered = False
        self._locked = cluster.locked

    def _create_labels(self, name: str, count: int) -> None:
        self._label_item = QGraphicsTextItem(name, self)
        self._label_item.setDefaultColor(TEXT_COLOR)
        font = QFont("Segoe UI", 11, QFont.Weight.Bold)
        self._label_item.setFont(font)
        br = self._label_item.boundingRect()
        self._label_item.setPos(-br.width() / 2, -br.height() / 2 - 6)

        self._count_item = QGraphicsTextItem(str(count), self)
        self._count_item.setDefaultColor(MUTED_COLOR)
        font2 = QFont("Segoe UI", 8)
        self._count_item.setFont(font2)
        br2 = self._count_item.boundingRect()
        self._count_item.setPos(-br2.width() / 2, br.height() / 2 + 4)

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
        base = QColor(self._cluster_color)
        if hovered:
            self.setBrush(base.lighter(140))
        else:
            self.setBrush(base)

    def set_locked(self, locked: bool) -> None:
        self._locked = locked

    def hoverEnterEvent(self, event) -> None:
        self.set_hovered(True)
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event) -> None:
        self.set_hovered(False)
        super().hoverLeaveEvent(event)