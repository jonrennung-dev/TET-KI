# Sidebar: Cluster
class ClusterSidebar(QWidget):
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
            item.setCheckable(True)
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