import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'

import sys
from PySide6.QtWidgets import QApplication
from core.graph_model import Cluster, Card, Link
from ui.graph_window import GraphWindow, GraphState

app = QApplication(sys.argv)
state = GraphState()
# Einige Testdaten hinzufügen
state.add_cluster(Cluster(id="cl1", name="Technologie", color="#38bdf8", x=0, y=0))
state.add_cluster(Cluster(id="cl2", name="Wissen", color="#8b5cf6", x=500, y=0))
state.add_card(Card(id="c1", title="Notiz 1", cluster_id="cl1", x=10, y=10, favorite=True))
state.add_card(Card(id="c2", title="Notiz 2", cluster_id="cl2", x=510, y=10))
state.add_link(Link(id="l1", source_id="c1", target_id="c2", relation_type="verweist_auf"))

w = GraphWindow(state)
w.show()
print('Fenster erstellt:', w.windowTitle())
print('Clusters:', len(state.clusters))
print('Cards:', len(state.cards))
print('Links:', len(state.links))
print('Canvas zoom:', w.canvas._zoom)
w.close()
print('OK - Fenster wurde erfolgreich erstellt und geschlossen')