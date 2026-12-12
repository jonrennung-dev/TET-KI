"""TET Deck: interaktive Oberflaeche mit Gesten- und Maussteuerung.

Das Deck ist ein eigenstaendiges Fenster (PySide6) mit:
- Karten, Orbs, Shelf und Reader (Szenenlogik in gesten/deck.py),
- Maus-Fallback: links ziehen = Karte greifen und bewegen,
  Doppelklick = Reader, Rad = Blättern.
- Optionaler Kamera-Tracker (gesten/tracker.py). Die Kamera ist
  standardmaessig aus; sie wird nur nach Klick auf "Kamera" aktiviert.

Der Kamera-Pfad nutzt den Gesture-Engine-Primitive-Stream, wenn ein
Tracker-Frame Handpositionen liefert. Ohne Kamera bleibt die Maus
vollstaendig funktionsfaehig.
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QBrush, QColor, QFont, QPainter, QPen,
                           QPolygonF)
from PySide6.QtWidgets import (QCheckBox, QHBoxLayout, QLabel,
                               QLineEdit, QTextEdit, QPushButton, QVBoxLayout, QWidget)

from gesten.deck import DOCK_X, SHELF_Y, Card, Deck
from gesten.tracker import CameraTracker

BG = QColor("#0b1220")
CARD_COLOR = QColor("#1e293b")
CARD_EDGE = QColor("#38bdf8")
ORB_COLOR = QColor("#a78bfa")
TEXT = QColor("#e2e8f0")
MUTED = QColor("#94a3b8")


class DeckCanvas(QWidget):
    """Zeichenflaeche des Decks. Kennt Maus und Gesten-Ereignisse."""

    def __init__(self, deck: Deck, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.deck = deck
        self.setMouseTracking(True)
        self.setMinimumSize(640, 420)
        self.setFocusPolicy(Qt.StrongFocus)
        self._dragging = False
        self._drag_pos = QPointF()
        self._selected_card: Optional[str] = None
        # Inline-Editor: QTextEdit-Overlay über der Karte
        self._editor: Optional[QTextEdit] = None
        # Lösch-Button (×) als echtes Widget über dem Editor
        self._close_btn: Optional[QPushButton] = None

    # -------------------------------------------------------- Maus-Eingabe
    def mousePressEvent(self, event) -> None:
        pos = self._norm(event.position())
        if event.button() == Qt.LeftButton:
            # Wenn Inline-Editor offen ist und Klick ist nicht auf Karte/Editor, schließen
            if self.deck.state.editing_card is not None:
                karte = self.deck.card_at(*pos)
                if karte is None and self._editor is not None:
                    # Klick auf Hintergrund: Editor schließen
                    self._hide_inline_editor()
                    return
            karte = self.deck.card_at(*pos)
            self.deck._set_last_interacted(karte)
            self._dragging = karte is not None
            self._drag_pos = event.position()
            self._selected_card = karte.id if karte is not None else None
            if karte is not None:
                self.deck.apply_event(_evt("grab", *pos))
            self.update()
        elif event.button() == Qt.RightButton:
            self.deck.apply_event(_evt("close", *pos))
            self.update()

    def mouseMoveEvent(self, event) -> None:
        if not self._dragging:
            return
        pos = self._norm(event.position())
        self.deck.apply_event(_evt("drag", *pos))
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        if not self._dragging:
            return
        self._dragging = False
        pos = self._norm(event.position())
        self.deck.apply_event(_evt("drop", *pos))
        self.update()

    def mouseDoubleClickEvent(self, event) -> None:
        pos = self._norm(event.position())
        # push statt open: vergrößert Karte und öffnet Inline-Editor
        self.deck.apply_event(_evt("push", *pos))
        self._show_inline_editor()
        self.update()

    def wheelEvent(self, event) -> None:
        self.deck.state.reader_scroll = max(
            0.0, self.deck.state.reader_scroll + event.angleDelta().y() / 240.0)
        self.update()

    def keyPressEvent(self, event) -> None:
        taste = event.key()
        if taste == Qt.Key_Escape:
            # Schließe entweder Reader oder Inline-Editor
            if self.deck.state.reader_open:
                self.deck.apply_event(_evt("close", 0.5, 0.5))
            elif self.deck.state.editing_card is not None:
                # Inline-Editor schließen
                self._hide_inline_editor()
        elif taste == Qt.Key_R:
            self.deck.apply_event(_evt("peace", 0.5, 0.5))
        elif taste == Qt.Key_T:
            self.deck.apply_event(_evt("tidy", 0.5, 0.5))
        elif taste == Qt.Key_S:
            self.deck.apply_event(_evt("squeeze", 0.5, 0.5))
        elif taste == Qt.Key_X:
            self.deck.apply_event(_evt("squeeze", 0.5, 0.5))
        self.update()

    # ------------------------------------------------------------ Helfer
    def _norm(self, pos) -> tuple[float, float]:
        w = max(1, self.width())
        h = max(1, self.height())
        return (max(0.0, min(1.0, pos.x() / w)), max(0.0, min(1.0, pos.y() / h)))

    def _px(self, x: float, y: float) -> QPointF:
        return QPointF(x * self.width(), y * self.height())

    def _delete_editing_card(self) -> None:
        """Löscht die aktuell im Editor geöffnete Karte."""
        editing_id = self.deck.state.editing_card
        if editing_id is None:
            return
        self._hide_inline_editor()
        self.deck.state.cards = [
            c for c in self.deck.state.cards if c.id != editing_id
        ]
        self.update()

    def _show_inline_editor(self) -> None:
        """Inline-Editor (QTextEdit) über der vergrößerten Karte anzeigen."""
        editing_id = self.deck.state.editing_card
        if editing_id is None:
            return
        karte = self.deck.card_by_id(editing_id)
        if karte is None:
            return

        # Editor erstellen oder wiederverwenden
        if self._editor is None:
            self._editor = QTextEdit(self)
            self._editor.setStyleSheet(
                "background-color: #0f172a; color: #e2e8f0; "
                "border: 2px solid #38bdf8; border-radius: 8px; font-size: 10pt;"
            )
            self._editor.textChanged.connect(self._on_editor_text_changed)
        else:
            self._editor.setParent(self)

        # Lösch-Button (×) erstellen oder wiederverwenden
        if self._close_btn is None:
            self._close_btn = QPushButton("×", self)
            self._close_btn.setFixedSize(24, 24)
            self._close_btn.setStyleSheet(
                "QPushButton { background-color: #ef4444; color: white; "
                "border: none; border-radius: 12px; font-size: 14px; "
                "font-weight: bold; }"
                "QPushButton:hover { background-color: #dc2626; }"
            )
            self._close_btn.clicked.connect(self._delete_editing_card)
        else:
            self._close_btn.setParent(self)

        # Editor positionieren und Text setzen
        self._editor.setPlainText(karte.body if karte.body else "")
        self._editor.show()
        self._close_btn.show()
        self._close_btn.raise_()
        self._editor.raise_()
        self._close_btn.raise_()  # Button muss über dem Editor liegen
        self._editor.activateWindow()
        self._position_editor(karte)
        self._editor.setFocus()

    def _position_editor(self, card: Card) -> None:
        """Editor-Overlay an der Kartenposition ausrichten."""
        if self._editor is None:
            return
        w = max(1, self.width())
        h = max(1, self.height())
        # Kartenposition und Skalierung berücksichtigen
        breite = min(400, int(w * 0.35))  # Editor breiter als Karte
        hoehe = int(h * 0.25)
        x = int(card.x * w - breite / 2)
        y = int(card.y * h - hoehe / 2 + 20)  # leicht unterhalb der Karte
        self._editor.setGeometry(x, y, breite, hoehe)
        # Lösch-Button oben rechts am Editor positionieren
        if self._close_btn is not None:
            self._close_btn.move(x + breite - 28, y - 12)

    def _on_editor_text_changed(self) -> None:
        """Text-Änderungen in die Karte speichern."""
        editing_id = self.deck.state.editing_card
        if editing_id is None:
            return
        karte = self.deck.card_by_id(editing_id)
        if karte is None:
            return
        karte.body = self._editor.toPlainText()
        self.update()

    def _hide_inline_editor(self) -> None:
        """Inline-Editor und Lösch-Button schließen."""
        if self._editor is not None:
            self._editor.hide()
        if self._close_btn is not None:
            self._close_btn.hide()
        self.deck.state.editing_card = None
        self.update()

    # ------------------------------------------------------------ Zeichnen
    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), BG)
        self._draw_shelf(p)
        for card in self.deck.shelf_cards():
            self._draw_card(p, card)
        for orb in self.deck.state.orbs:
            self._draw_orb(p, orb)
        for stroke in self.deck.state.strokes:
            self._draw_stroke(p, stroke)
        for part in self.deck.state.particles:
            self._draw_particle(p, part)
        if self.deck.state.reader_open:
            self._draw_reader(p)
        p.end()

    def _draw_shelf(self, p: QPainter) -> None:
        y = SHELF_Y * self.height()
        p.setPen(QPen(QColor("#1e293b"), 2))
        p.drawLine(0, int(y), self.width(), int(y))
        p.setPen(QPen(MUTED))
        p.setFont(QFont("Segoe UI", 8))
        p.drawText(8, int(y) + 16, "Shelf")

    def _draw_card(self, p: QPainter, card: Card) -> None:
        breite = min(220, int(self.width() * 0.22))
        hoehe = int(breite * 0.62)
        zentrum = self._px(card.x, card.y)
        p.save()
        p.translate(zentrum)
        p.rotate(card.angle * 57.2958)
        p.scale(card.scale, card.scale)
        rect = QRectF(-breite / 2, -hoehe / 2, breite, hoehe)
        p.setPen(QPen(CARD_EDGE if card.grabbed else QColor("#334155"), 2))
        p.setBrush(QBrush(CARD_COLOR))
        p.drawRoundedRect(rect, 10, 10)
        p.setPen(QPen(TEXT))
        p.setFont(QFont("Segoe UI", 9, QFont.Bold))
        p.drawText(rect.adjusted(10, 8, -10, -8), Qt.AlignTop | Qt.AlignLeft,
                   card.title)

        # Close-Button (X) anzeigen wenn Karte im Editor-Modus ist
        is_editing = self.deck.state.editing_card == card.id
        if is_editing:
            close_rect = QRectF(breite / 2 - 18, -hoehe / 2 + 8, 14, 14)
            p.setPen(QPen(MUTED))
            p.setBrush(QBrush(QColor("#ef4444")))
            p.drawRect(close_rect)
            p.setPen(QPen(QColor("#ffffff")))
            p.setFont(QFont("Segoe UI", 8, QFont.Bold))
            p.drawText(close_rect, Qt.AlignCenter, "×")

        # Inline-Editor: Wenn diese Karte der editing_card ist, zeichne Text-Editor
        if self.deck.state.editing_card == card.id:
            editor_rect = QRectF(-breite / 2 + 8, -hoehe / 2 + 48, breite - 16, hoehe - 56)
            p.setPen(QPen(QColor("#38bdf8"), 1))
            p.setBrush(QBrush(QColor("#0f172a")))
            p.drawRoundedRect(editor_rect, 6, 6)
            p.setPen(QPen(TEXT))
            p.setFont(QFont("Segoe UI", 9))
            p.drawText(editor_rect.adjusted(8, 6, -8, -6),
                       Qt.TextWordWrap | Qt.AlignTop | Qt.AlignLeft,
                       card.body if card.body else "Tippe hier ...")
            p.setFont(QFont("Segoe UI", 7))
            p.setPen(QPen(MUTED))
            p.drawText(rect.adjusted(10, hoehe - 20, -10, -8),
                       Qt.AlignRight, "ESC zum Schließen")
        else:
            # Label unter dem Titel zeichnen
            if card.label:
                p.setFont(QFont("Segoe UI", 8))
                p.setPen(QPen(MUTED))
                label_rect = QRectF(-breite / 2 + 10, -hoehe / 2 + 30, breite - 20, 14)
                p.drawText(label_rect, Qt.AlignCenter, card.label)
            p.setFont(QFont("Segoe UI", 8))
            p.setPen(QPen(MUTED))
            p.drawText(rect.adjusted(10, 26, -10, -8),
                       Qt.TextWordWrap | Qt.AlignTop | Qt.AlignLeft, card.body)
        p.restore()

    def _draw_orb(self, p: QPainter, orb) -> None:
        zentrum = self._px(orb.x, orb.y)
        radius = orb.radius * self.width()
        p.setPen(QPen(ORB_COLOR, 2))
        p.setBrush(QBrush(QColor(31, 41, 55)))
        p.drawEllipse(zentrum, radius, radius)
        p.setPen(QPen(MUTED))
        p.setFont(QFont("Segoe UI", 8))
        p.drawText(QRectF(zentrum.x() - radius, zentrum.y() - 8,
                          radius * 2, 16), Qt.AlignCenter,
                   "offen" if orb.opened else "Orb")

    def _draw_stroke(self, p: QPainter, stroke) -> None:
        if len(stroke.points) < 2:
            return
        poly = QPolygonF([self._px(x, y) for x, y in stroke.points])
        p.setPen(QPen(QColor(stroke.color), 3, Qt.SolidLine,
                      Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline(poly)

    def _draw_particle(self, p: QPainter, part) -> None:
        zentrum = self._px(part.x, part.y)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor(part.color)))
        groesse = 6 * min(1.0, max(0.2, part.life / 0.6))
        p.drawEllipse(zentrum, groesse, groesse)

    def _draw_reader(self, p: QPainter) -> None:
        """Reader ist jetzt ein Fallback für Karten ohne Inline-Editor."""
        breite = self.width() * 0.62
        hoehe = self.height() * 0.7
        rect = QRectF((self.width() - breite) / 2, (self.height() - hoehe) / 2,
                      breite, hoehe)
        p.setPen(QPen(CARD_EDGE, 2))
        p.setBrush(QBrush(QColor("#0f172a")))
        p.drawRoundedRect(rect, 12, 12)
        p.setPen(QPen(TEXT))
        p.setFont(QFont("Segoe UI", 11))
        p.drawText(rect.adjusted(20, 16, -20, -16),
                   Qt.TextWordWrap | Qt.AlignTop | Qt.AlignLeft,
                   self.deck.reader_content())
        p.setFont(QFont("Segoe UI", 8))
        p.setPen(QPen(MUTED))
        p.drawText(rect.adjusted(20, hoehe - 34, -20, -12),
                   Qt.AlignRight, "ESC schließt")


def _evt(name: str, x: float = 0.0, y: float = 0.0, value: float = 0.0):
    """Baut ein Deck-Event (name/x/y/value) fuer Maus und Tastatur."""
    from gesten.deck import DeckEvent
    return DeckEvent(name, x, y, value)


class DeckWindow(QWidget):
    """Hauptfenster des Decks: Canvas, Werkzeugleiste, Kamera-Schalter."""

    def __init__(self, deck: Optional[Deck] = None,
                 tracker: Optional[CameraTracker] = None,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("TET | Deck")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.resize(1000, 680)
        self.setMinimumSize(720, 520)
        self.deck = deck or Deck()
        self.tracker = tracker or CameraTracker()
        self._label_input = QLineEdit()
        self._label_input.setPlaceholderText("Karte beschriften ...")
        self._label_input.textChanged.connect(self._on_label_changed)
        self.canvas = DeckCanvas(self.deck, self)
        self._build_ui()
        self._timer = QTimer(self)
        self._selected_card: Optional[str] = None
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        self._status = self.tracker.status_text()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(6)
        leiste = QHBoxLayout()
        leiste.setSpacing(6)

        knopf = QPushButton("Neue Karte")
        knopf.clicked.connect(self._add_card)
        leiste.addWidget(knopf)

        # Orb button removed

        knopf = QPushButton("Zurücksetzen")
        knopf.clicked.connect(self._reset)
        leiste.addWidget(knopf)

        self.cam_button = QPushButton("Kamera: aus")
        self.cam_button.setCheckable(True)
        self.cam_button.clicked.connect(self._toggle_camera)
        leiste.addWidget(self.cam_button)

        self.ink_check = QCheckBox("Ink-Modus")
        leiste.addWidget(self.ink_check)

        leiste.addWidget(QLabel("Label:"))
        leiste.addWidget(self._label_input)

        # Text bearbeiten button removed

        leiste.addStretch(1)
        root.addLayout(leiste)

        self.info = QLabel("Maus: ziehen = greifen, Doppelklick = Inline-Editor")
        self.info.setStyleSheet("color:#94a3b8;")
        root.addWidget(self.info)
        root.addWidget(self.canvas, 1)

    # ------------------------------------------------------------ Aktionen
    def _add_card(self) -> None:
        self.deck.add_card("Neue Karte", "Inhalt hier ...",
                           x=0.35 + 0.05 * (len(self.deck.state.cards) % 6),
                           y=0.45)
        self.canvas.update()

    def _add_orb(self) -> None:
        self.deck.add_orb(x=0.7, y=0.35)
        self.canvas.update()

    def _tidy(self) -> None:
        self.deck.apply_event(_evt("tidy", 0.5, 0.5))
        self.canvas.update()

    def _edit_text(self) -> None:
        """Text der aktuell ausgewählten Karte bearbeiten."""
        if self._selected_card is None:
            return
        karte = self.deck.card_by_id(self._selected_card)
        if karte is None:
            return
        from PySide6.QtWidgets import QInputDialog
        text, ok = QInputDialog.getMultiLineText(
            self, "Karten-Text bearbeiten",
            f"Text für '{karte.title}':", karte.body)
        if ok:
            karte.body = text
            self.canvas.update()

    def _reset(self) -> None:
        self.deck.reset_scene()
        self.canvas.update()

    def _on_label_changed(self, text: str) -> None:
        """Label der aktuell ausgewählten Karte setzen."""
        if self._selected_card is None:
            return
        karte = self.deck.card_by_id(self._selected_card)
        if karte is not None:
            karte.label = text
            self.canvas.update()

    def _open_editor(self) -> None:
        """Inline-Editor für die aktuell ausgewählte Karte öffnen."""
        if self._selected_card is None:
            karte = self.deck.top_card()
            if karte is None:
                return
            self._selected_card = karte.id
        karte = self.deck.card_by_id(self._selected_card)
        if karte is None:
            return
        self.deck.state.editing_card = karte.id
        self.canvas.update()
        self.canvas._show_inline_editor()

    def _toggle_camera(self) -> None:
        """Kamera nur nach Klick aktivieren (Opt-in, kein Dauerlauf)."""
        ok = self.tracker.toggle()
        self.cam_button.setChecked(self.tracker.active)
        self.cam_button.setText("Kamera: an" if ok else "Kamera: aus")
        self._status = self.tracker.status_text()
        if not ok and self.tracker.last_error:
            self.info.setText(self.tracker.last_error)
        else:
            self.info.setText(self._status)
        self.canvas.update()

    def _delete_card(self) -> None:
        """Löscht die Karte, die zuletzt interagiert wurde."""
        self.deck.delete_last_interacted_card()
        self.update()

    def _tick(self) -> None:
        """Timer: Physik, Kamera-Fallback und Neuzeichnen."""
        self.deck.step(0.04)
        if self.tracker.active:
            result = self.tracker.poll()
            pointer = self.tracker.pointer()
            if pointer is not None:
                self._apply_pointer(pointer.x, pointer.y)
        elif self.ink_check.isChecked() and self.canvas.rect().contains(
                self.canvas.mapFromGlobal(self.cursor().pos())):
            self.deck.apply_event(_evt("ink", *self.canvas._norm(
                self.canvas.mapFromGlobal(self.cursor().pos()))))
        self.canvas.update()

    def _apply_pointer(self, x: float, y: float) -> str:
        """Kamera-Zeiger auf das Deck anwenden (Greifen + Ziehen)."""
        karte = self.deck.card_at(x, y)
        if karte is None:
            return ""
        if not karte.grabbed:
            self.deck.apply_event(_evt("grab", x, y))
        return self.deck.apply_event(_evt("drag", x, y))

    def closeEvent(self, event) -> None:
        """Kamera beim Schliessen sicher freigeben."""
        self.tracker.close()
        super().closeEvent(event)
