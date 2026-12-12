path = r'<Projektverzeichnis>\ui\graph_window.py'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# Add ImportProgressDialog class before GraphWindow
new_class = '''
class ImportProgressDialog(QDialog):
    """Fortschrittsdialog fÃ¼r den Ordnerimport mit Abbruch-MÃ¶glichkeit."""

    def __init__(self, parent=None, total: int = 0) -> None:
        super().__init__(parent)
        self.setWindowTitle("Import lÃ¤uftâ€¦")
        self.setModal(True)
        self.resize(400, 120)
        self._cancelled = False
        self._setup_ui()
        self.progress.setMaximum(total)
        self.progress.setValue(0)

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        self.label = QLabel("Dateien werden verarbeitetâ€¦")
        layout.addWidget(self.label)
        self.progress = QProgressBar()
        layout.addWidget(self.progress)
        self.btn_cancel = QPushButton("Abbrechen")
        self.btn_cancel.clicked.connect(self._cancel)
        layout.addWidget(self.btn_cancel)

    def _cancel(self) -> None:
        self._cancelled = True
        self.btn_cancel.setEnabled(False)
        self.label.setText("Abbruch wird vorbereitetâ€¦")

    def is_cancelled(self) -> bool:
        return self._cancelled

    def update_progress(self, value: int, message: str = "") -> None:
        self.progress.setValue(value)
        if message:
            self.label.setText(message)
        QApplication.processEvents()

'''

marker = 'class GraphWindow(QMainWindow):'
if marker in content and 'class ImportProgressDialog' not in content:
    content = content.replace(marker, new_class + marker, 1)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)
    print('ImportProgressDialog added')
else:
    print('WARNING: Could not add ImportProgressDialog')