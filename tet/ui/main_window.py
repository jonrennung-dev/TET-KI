"""Native Chat-Oberfläche, die Anfragen ausschließlich an den TET-Core leitet."""

from __future__ import annotations

import html
import shlex
import sys
import threading
from datetime import datetime
from typing import Any

from PySide6.QtCore import QAbstractNativeEventFilter, QByteArray, QObject, QUrl, Qt, QTimer, Signal
from PySide6.QtGui import QDesktopServices, QKeyEvent, QTextCursor
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QMenu,
    QMenuBar,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QStyle,
    QSizePolicy,
    QSplitter,
    QTextBrowser,
    QTextEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from core import tet_core
from core.task_manager import TaskManager, TaskStatus


class _ConfirmationBridge(QObject):
    requested = Signal(str, str, object)


class _UpdateBridge(QObject):
    update_found = Signal(object)
    download_finished = Signal(object, object)


class _HotkeyEventFilter(QAbstractNativeEventFilter):
    def __init__(self, callback):
        super().__init__()
        self._callback = callback

    def nativeEventFilter(self, event_type, message):
        if event_type not in (b"windows_generic_MSG", "windows_generic_MSG"):
            return False, 0
        try:
            import ctypes
            from ctypes import wintypes

            native_message = wintypes.MSG.from_address(int(message))
            if native_message.message == 0x0312 and native_message.wParam == 0x544554:
                self._callback()
                return True, 0
        except (AttributeError, OSError, TypeError, ValueError):
            pass
        return False, 0


class ChatInput(QTextEdit):
    submit_requested = Signal()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not event.modifiers() & Qt.ShiftModifier:
            self.submit_requested.emit()
            return
        super().keyPressEvent(event)


class MainWindow(QMainWindow):
    def __init__(self, task_manager: TaskManager | None = None):
        super().__init__()
        self.setWindowTitle("TET | Lokaler Chat")
        self.resize(1100, 760)
        self.setMinimumSize(760, 560)
        self._tray: QSystemTrayIcon | None = None
        self._hotkey_filter: _HotkeyEventFilter | None = None
        self._hotkey_registered = False
        self._exit_requested = False

        self._task_manager = task_manager or TaskManager()
        self._active_task_id: str | None = None
        self._task_sequence = 0
        self._thoughts: list[str] = []
        self._messages: list[dict[str, str]] = []
        self._last_image_path: str | None = None
        self._chat_name = datetime.now().strftime("Chat_%Y%m%d_%H%M%S_%f")
        self._project_context: str | None = None
        self._chat_metadata: dict[str, dict[str, Any]] = {}
        self._settings = tet_core.load_settings()
        self._settings.setdefault("theme_mode", "dunkel")
        self._settings.setdefault("background_color", "#0b1220")
        self._settings.setdefault("accent_color", "#2563eb")
        self._settings.setdefault("font_size", 10)
        self._confirmation_bridge = _ConfirmationBridge(self)
        self._confirmation_bridge.requested.connect(self._show_confirmation)
        self._update_bridge = _UpdateBridge(self)
        self._update_bridge.update_found.connect(self._offer_update)
        self._update_bridge.download_finished.connect(self._finish_update_download)

        self._build_ui()
        self._build_menu()
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(40)
        self._poll_timer.timeout.connect(self._poll_task)
        self._speech_timer = QTimer(self)
        self._speech_timer.setInterval(300)
        self._speech_timer.timeout.connect(self._check_speech_state)
        self._speech_timer.start()
        self._set_busy(False)
        self.refresh_conversations()
        self._setup_tray()
        self._register_global_hotkey()
        self._update_timer = QTimer(self)
        self._update_timer.setInterval(24 * 60 * 60 * 1000)
        self._update_timer.timeout.connect(self._check_for_updates)
        QTimer.singleShot(5000, self._check_for_updates)
        self._update_timer.start()

    def _check_for_updates(self) -> None:
        from start_tet import __version__
        from update_service import REPOSITORY, check_for_update

        if not REPOSITORY:
            return

        def check() -> None:
            try:
                update = check_for_update(__version__)
            except Exception:
                update = None
            if update is not None:
                self._update_bridge.update_found.emit(update)

        threading.Thread(target=check, daemon=True).start()

    def _offer_update(self, update) -> None:
        answer = QMessageBox.question(
            self,
            "TET-Aktualisierung",
            f"TET {update.version} ist verfügbar. Jetzt herunterladen und installieren?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return

        def download() -> None:
            from update_service import download_verified_update

            try:
                result = download_verified_update(update)
                self._update_bridge.download_finished.emit(result, None)
            except Exception as error:
                self._update_bridge.download_finished.emit(None, str(error))

        threading.Thread(target=download, daemon=True).start()

    def _finish_update_download(self, installer_path, error) -> None:
        if error:
            QMessageBox.warning(self, "TET-Aktualisierung", f"Das Update konnte nicht installiert werden:\n{error}")
            return
        try:
            os.startfile(str(installer_path))
        except (AttributeError, OSError) as exc:
            QMessageBox.warning(self, "TET-Aktualisierung", f"Der Installer konnte nicht gestartet werden:\n{exc}")

    def _start_prompt(self, prompt: str) -> None:
        self.input.setPlainText(prompt)
        self.input.setFocus()
        if prompt == "/hilfe":
            self._submit()

    def _build_menu(self) -> None:
        """Menueleiste mit Deck- und Graph-Zugriff."""
        leiste = QMenuBar(self)
        self.setMenuBar(leiste)
        datei = leiste.addMenu("Datei")
        datei.addAction("Datenordner öffnen", self._open_user_data_directory)
        datei.addSeparator()
        datei.addAction("Beenden", self.close)
        ansicht = leiste.addMenu("Ansicht")
        ansicht.addAction("Deck öffnen", self._open_deck)
        ansicht.addSeparator()
        ansicht.addAction("Graph öffnen", self._open_graph)
        hilfe = leiste.addMenu("Hilfe")
        hilfe.addAction("Über TET", self._show_about)

    def _open_user_data_directory(self) -> None:
        from runtime_paths import user_data_directory

        data_directory = user_data_directory()
        data_directory.mkdir(parents=True, exist_ok=True)
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(data_directory))):
            QMessageBox.warning(self, "Datenordner", f"Der Ordner konnte nicht geöffnet werden:\n{data_directory}")

    def _show_about(self) -> None:
        from start_tet import __version__
        from runtime_paths import display_user_data_directory

        data_directory = html.escape(display_user_data_directory())
        QMessageBox.about(
            self,
            "Über TET",
            f"<h3>TET {html.escape(__version__)}</h3>"
            f"<p>Ein lokaler Desktop-Assistent. Nutzerdaten liegen in "
            f"<code>{data_directory}</code> und bleiben bei Updates sowie einer "
            "Deinstallation erhalten.</p>"
            "<p>Optionale Webaktionen und Update-Prüfungen benötigen eine "
            "Internetverbindung. Updates werden vor der Installation bestätigt.</p>",
        )

    def _open_deck(self) -> None:
        """Oeffnet das Deck-Fenster (einmalig pro Hauptfenster)."""
        if getattr(self, "_deck_window", None) is not None:
            self._deck_window.show()
            self._deck_window.raise_()
            self._deck_window.activateWindow()
            return
        from ui.deck_window import DeckWindow

        self._deck_window = DeckWindow()
        self._deck_window.setAttribute(Qt.WA_DeleteOnClose, False)
        self._deck_window.show()

    def _open_graph(self) -> None:
        """Oeffnet das Graphenfenster (Second Brain)."""
        if getattr(self, "_graph_window", None) is not None:
            self._graph_window.show()
            self._graph_window.raise_()
            self._graph_window.activateWindow()
            return
        from ui.graph_window import GraphWindow, GraphState

        self._graph_window = GraphWindow(GraphState())
        self._graph_window.setAttribute(Qt.WA_DeleteOnClose, False)
        self._graph_window.show()

    def _build_ui(self) -> None:
        root = QWidget(self)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # ==========================================
        # SIDEBAR (aktuelle UI-Struktur)
        # ==========================================
        sidebar = QWidget(root)
        self.sidebar = sidebar
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(218)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(10, 12, 10, 12)
        sidebar_layout.setSpacing(6)

        brand_frame = QWidget()
        brand_layout = QVBoxLayout(brand_frame)
        brand_layout.setContentsMargins(2, 0, 2, 4)
        brand_layout.setSpacing(1)
        brand = QLabel("TET AI WORKSPACE")
        brand.setObjectName("brand")
        brand_sub = QLabel("● Lokale Modelle · Privat")
        brand_sub.setObjectName("brandSub")
        brand_layout.addWidget(brand)
        brand_layout.addWidget(brand_sub)
        sidebar_layout.addWidget(brand_frame)

        self.btn_new_chat = QPushButton("+  Neuer Chat")
        self.btn_new_chat.setObjectName("btnNewChat")
        self.btn_new_chat.setCursor(Qt.PointingHandCursor)
        self.btn_new_chat.clicked.connect(self._new_chat)
        sidebar_layout.addWidget(self.btn_new_chat)

        nav_frame = QWidget()
        nav_layout = QVBoxLayout(nav_frame)
        nav_layout.setContentsMargins(0, 0, 0, 0)
        nav_layout.setSpacing(3)
        self.btn_dashboard = QPushButton("⌂  Übersicht")
        self.btn_dashboard.setObjectName("btnNav")
        self.btn_dashboard.setCursor(Qt.PointingHandCursor)
        self.btn_dashboard.clicked.connect(self.show_dashboard)
        nav_layout.addWidget(self.btn_dashboard)

        self.btn_chat = QPushButton("▣  Chat-Bereich")
        self.btn_chat.setObjectName("btnNav")
        self.btn_chat.setProperty("active", "true")
        self.btn_chat.setCursor(Qt.PointingHandCursor)
        self.btn_chat.clicked.connect(self.show_chat)
        nav_layout.addWidget(self.btn_chat)
        sidebar_layout.addWidget(nav_frame)

        tools_frame = QWidget()
        tools_layout = QVBoxLayout(tools_frame)
        tools_layout.setContentsMargins(0, 2, 0, 2)
        tools_layout.setSpacing(2)
        self.btn_sidebar_memory = QPushButton("🧠  Gedächtnis & Profil")
        self.btn_sidebar_memory.setObjectName("btnTool")
        self.btn_sidebar_memory.setCursor(Qt.PointingHandCursor)
        self.btn_sidebar_memory.clicked.connect(lambda: self._open_memory())
        tools_layout.addWidget(self.btn_sidebar_memory)

        self.btn_sidebar_training = QPushButton("⚡  Modelltraining")
        self.btn_sidebar_training.setObjectName("btnTool")
        self.btn_sidebar_training.setCursor(Qt.PointingHandCursor)
        self.btn_sidebar_training.clicked.connect(lambda: self._open_training())
        tools_layout.addWidget(self.btn_sidebar_training)

        self.btn_sidebar_data = QPushButton("✨  Offenbarung")
        self.btn_sidebar_data.setObjectName("btnTool")
        self.btn_sidebar_data.setCursor(Qt.PointingHandCursor)
        self.btn_sidebar_data.clicked.connect(lambda: self._open_data_viewer())
        tools_layout.addWidget(self.btn_sidebar_data)
        sidebar_layout.addWidget(tools_frame)

        history_header = QLabel("PROJEKTVERLAUF")
        history_header.setObjectName("historyHeader")
        sidebar_layout.addWidget(history_header)

        self.chat_search = QLineEdit()
        self.chat_search.setObjectName("chatSearch")
        self.chat_search.setPlaceholderText("Chats suchen...")
        self.chat_search.returnPressed.connect(self._search_conversations)
        self.chat_search.textChanged.connect(self._filter_conversation_list)
        sidebar_layout.addWidget(self.chat_search)

        self.chat_list = QListWidget()
        self.chat_list.setObjectName("chatList")
        self.chat_list.itemActivated.connect(self._load_conversation)
        self.chat_list.itemClicked.connect(self._load_conversation)
        self.chat_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.chat_list.customContextMenuRequested.connect(self._show_chat_menu)
        sidebar_layout.addWidget(self.chat_list, 1)

        self.settings_button = QPushButton("⚙  Einstellungen")
        self.settings_button.setObjectName("btnSettings")
        self.settings_button.setCursor(Qt.PointingHandCursor)
        self.settings_button.clicked.connect(self._open_settings)
        sidebar_layout.addWidget(self.settings_button)

        # ==========================================
        # ZENTRALER STACK (Chat & Dashboard)
        # ==========================================
        main = QWidget(root)
        main_layout = QVBoxLayout(main)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.central_stack = QStackedWidget(main)
        main_layout.addWidget(self.central_stack)

        # ------------------------------------------
        # SEITE 0: CHAT-ARBEITSBEREICH
        # ------------------------------------------
        chat_page = QWidget()
        chat_layout = QVBoxLayout(chat_page)
        chat_layout.setContentsMargins(14, 12, 14, 12)
        chat_layout.setSpacing(8)

        # Kopfbereich Chat
        header_frame = QFrame()
        header_frame.setObjectName("headerFrame")
        header_layout = QHBoxLayout(header_frame)
        header_layout.setContentsMargins(12, 7, 12, 7)
        header_layout.setSpacing(8)

        accent_bar = QFrame()
        accent_bar.setObjectName("accentBar")
        accent_bar.setFixedSize(3, 22)
        header_layout.addWidget(accent_bar)

        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        self.header_title = QLabel("💬 Neuer Chat")
        self.header_title.setObjectName("headerTitle")
        self.header_sub = QLabel("Lokale Arbeitsumgebung · Auto-Save")
        self.header_sub.setObjectName("headerSub")
        title_box.addWidget(self.header_title)
        title_box.addWidget(self.header_sub)
        header_layout.addLayout(title_box)

        header_layout.addStretch(1)

        self.status_label = QLabel("● Lokal bereit")
        self.status_label.setObjectName("status")
        header_layout.addWidget(self.status_label)

        self.open_image_button = QPushButton("Letztes Bild öffnen")
        self.open_image_button.setObjectName("btnHeaderAction")
        self.open_image_button.setCursor(Qt.PointingHandCursor)
        self.open_image_button.clicked.connect(self._open_last_image)
        self.open_image_button.hide()
        header_layout.addWidget(self.open_image_button)

        self.preview_image_button = QPushButton("Vorschau")
        self.preview_image_button.setObjectName("btnHeaderAction")
        self.preview_image_button.setCursor(Qt.PointingHandCursor)
        self.preview_image_button.clicked.connect(lambda: self._preview_last_image())
        self.preview_image_button.hide()
        header_layout.addWidget(self.preview_image_button)

        self.btn_header_speak = QPushButton("🔊 Vorlesen")
        self.btn_header_speak.setObjectName("btnHeaderAction")
        self.btn_header_speak.setCursor(Qt.PointingHandCursor)
        self.btn_header_speak.clicked.connect(self._speak_last_response)
        header_layout.addWidget(self.btn_header_speak)

        self.btn_header_stop_speak = QPushButton("⏹ Stopp")
        self.btn_header_stop_speak.setObjectName("btnHeaderActionStop")
        self.btn_header_stop_speak.setCursor(Qt.PointingHandCursor)
        self.btn_header_stop_speak.clicked.connect(self._stop_speech)
        self.btn_header_stop_speak.hide()
        header_layout.addWidget(self.btn_header_stop_speak)

        self.speech_indicator = QLabel("🔊 Spricht...")
        self.speech_indicator.setObjectName("speechIndicator")
        self.speech_indicator.hide()
        header_layout.addWidget(self.speech_indicator)

        self.btn_header_clear = QPushButton("🗑️ Leeren")
        self.btn_header_clear.setObjectName("btnHeaderAction")
        self.btn_header_clear.setCursor(Qt.PointingHandCursor)
        self.btn_header_clear.clicked.connect(self._new_chat)
        header_layout.addWidget(self.btn_header_clear)

        self.sidebar_toggle = QPushButton("Seitenleiste")
        self.sidebar_toggle.setObjectName("btnHeaderAction")
        self.sidebar_toggle.setCheckable(True)
        self.sidebar_toggle.setChecked(True)
        self.sidebar_toggle.toggled.connect(self.sidebar.setVisible)
        header_layout.addWidget(self.sidebar_toggle)

        chat_layout.addWidget(header_frame)

        # Chat-Transkript
        self.transcript = QTextBrowser()
        self.transcript.setObjectName("transcript")
        self.transcript.setOpenExternalLinks(False)
        self.transcript.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.transcript_stack = QStackedWidget()
        self.transcript_stack.addWidget(self.transcript)

        self.empty_chat_state = QWidget()
        empty_layout = QVBoxLayout(self.empty_chat_state)
        empty_layout.setContentsMargins(24, 24, 24, 24)
        empty_layout.addStretch(1)
        brand = QLabel("TET")
        brand.setObjectName("heroTitle")
        brand.setAlignment(Qt.AlignCenter)
        empty_layout.addWidget(brand)
        product_line = QLabel("LOKALER ARBEITSRAUM")
        product_line.setObjectName("heroTag")
        product_line.setAlignment(Qt.AlignCenter)
        empty_layout.addWidget(product_line)
        start_prompt = QLabel("Womit möchtest du anfangen?")
        start_prompt.setObjectName("heroSub")
        start_prompt.setAlignment(Qt.AlignCenter)
        empty_layout.addWidget(start_prompt)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        for label, prompt in (
            ("Befehle anzeigen", "/hilfe"),
            ("Text analysieren", "/analyse "),
            ("Text zusammenfassen", "/zusammenfassung "),
        ):
            button = QPushButton(label)
            button.setObjectName("btnCardAction")
            button.setMinimumHeight(38)
            button.clicked.connect(lambda checked=False, value=prompt: self._start_prompt(value))
            actions.addWidget(button)
        empty_layout.addLayout(actions)
        empty_layout.addStretch(1)
        self.transcript_stack.addWidget(self.empty_chat_state)
        self.transcript_stack.setCurrentWidget(self.empty_chat_state)
        chat_layout.addWidget(self.transcript_stack, 1)

        # Gedankenanzeige
        self.thoughts_label = QLabel("Bereit für deine Anfrage.")
        self.thoughts_label.setObjectName("thoughts")
        self.thoughts_label.setWordWrap(True)
        self.thoughts_label.setFixedHeight(26)
        chat_layout.addWidget(self.thoughts_label)

        # Composer / Eingabezeile
        composer_frame = QFrame()
        composer_frame.setObjectName("composerFrame")
        composer_layout = QHBoxLayout(composer_frame)
        composer_layout.setContentsMargins(6, 4, 6, 4)
        composer_layout.setSpacing(6)

        self.command_button = QPushButton("+")
        self.command_button.setObjectName("btnPlus")
        self.command_button.setFixedSize(32, 32)
        self.command_button.setToolTip("Schnellbefehle (+)")
        self.command_button.setCursor(Qt.PointingHandCursor)
        command_menu = QMenu(self.command_button)
        command_groups = {
            "Textanalyse": (
                ("Analyse", "/analyse "),
                ("Zusammenfassung", "/zusammenfassung "),
                ("Sprache erkennen", "/sprache "),
                ("Zusammenhänge", "/zusammenhang "),
            ),
            "Modelle und Engine": (
                ("RNN-Text fortsetzen", "/generiere "),
                ("Transformer", "/transformer "),
                ("Engine-Synthese", "/engine synth "),
                ("Engine-RL", "/engine rl "),
                ("Engine-Training", "/engine train "),
            ),
            "Daten": (
                ("Datenstatus", "/daten status"),
                ("Statistik", "/daten statistik "),
                ("Komprimieren", "/daten komprimieren "),
                ("Entpacken", "/daten entpacken "),
                ("Cache leeren", "/daten cache leeren"),
            ),

            "Bilder": (("Bild generieren", "/bild "),),
            "PC und Suche": (
                ("Systemhilfe", "/pc hilfe"),
                ("Systeminfo", "/pc systeminfo"),
                ("Apps", "/pc apps"),
                ("Websuche", "suche "),
                ("Code lokal suchen", "/code suche "),
            ),
        }
        for group_name, commands in command_groups.items():
            submenu = command_menu.addMenu(group_name)
            for label, command in commands:
                action = submenu.addAction(label)
                action.triggered.connect(lambda checked=False, value=command: self._insert_command(value))
        image_menu = None
        for menu_action in command_menu.actions():
            if menu_action.text() == "Bilder" and menu_action.menu() is not None:
                image_menu = menu_action.menu()
                break
        if image_menu is not None:
            image_menu.addSeparator()
            image_menu.addAction("Letztes Bild öffnen", lambda: self._open_last_image())
            image_menu.addAction("Letztes Bild anzeigen", lambda: self._preview_last_image())
        self.command_button.setMenu(command_menu)
        composer_layout.addWidget(self.command_button, alignment=Qt.AlignVCenter)

        self.input = ChatInput()
        self.input.setObjectName("chatInput")
        self.input.setPlaceholderText("Nachricht an TET eingeben...")
        self.input.setFixedHeight(48)
        self.input.submit_requested.connect(self._submit)
        composer_layout.addWidget(self.input, 1)

        self.send_button = QPushButton("Senden  ➤")
        self.send_button.setObjectName("btnSend")
        self.send_button.setFixedHeight(32)
        self.send_button.setCursor(Qt.PointingHandCursor)
        self.send_button.clicked.connect(self._submit)
        composer_layout.addWidget(self.send_button, alignment=Qt.AlignVCenter)

        chat_layout.addWidget(composer_frame)

        model_row = QHBoxLayout()
        model_row.setContentsMargins(2, 0, 2, 0)
        model_row.addWidget(QLabel("KI-Modell"))
        self.model_selector = QComboBox()
        self.model_selector.setObjectName("modelSelector")
        self.model_selector.setMinimumWidth(210)
        self._refresh_model_selector()
        self.model_selector.currentIndexChanged.connect(self._change_model)
        model_row.addWidget(self.model_selector)
        model_row.addStretch(1)
        chat_layout.addLayout(model_row)

        # Chat-Optionen Fußzeile
        footer = QHBoxLayout()
        footer.setContentsMargins(2, 0, 2, 0)
        footer.setSpacing(8)
        self.auto_tools = QCheckBox("Automatische Textauswertung")
        self.auto_tools.setChecked(bool(self._settings.get("auto_tools", True)))
        footer.addWidget(self.auto_tools)
        self.auto_speak = QCheckBox("Automatisch vorlesen")
        self.auto_speak.setChecked(bool(self._settings.get("auto_speak", False)))
        footer.addWidget(self.auto_speak)
        self.speak_button = QPushButton("Vorlesen")
        self.speak_button.setObjectName("btnToolSmall")
        self.speak_button.clicked.connect(self._speak_last_response)
        footer.addWidget(self.speak_button)
        footer.addStretch(1)
        hint = QLabel("Enter: Senden  ·  Shift+Enter: Neue Zeile  ·  '+' für Befehle")
        hint.setObjectName("footerHint")
        footer.addWidget(hint)
        chat_layout.addLayout(footer)

        self.central_stack.addWidget(chat_page)

        # ------------------------------------------
        # SEITE 1: DASHBOARD-ÜBERSICHT (wie in oberflaeche.py)
        # ------------------------------------------
        dashboard_page = QWidget()
        dash_scroll = QScrollArea(dashboard_page)
        dash_scroll.setWidgetResizable(True)
        dash_scroll.setFrameShape(QFrame.NoFrame)
        dash_content = QWidget()
        dash_layout = QVBoxLayout(dash_content)
        dash_layout.setContentsMargins(14, 12, 14, 12)
        dash_layout.setSpacing(10)

        # Hero
        hero = QFrame()
        hero.setObjectName("heroFrame")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(0, 0, 0, 4)
        hero_text = QVBoxLayout()
        hero_tag = QLabel("AI WORKSPACE")
        hero_tag.setObjectName("heroTag")
        hero_title = QLabel("Lokale KI-Übersicht")
        hero_title.setObjectName("heroTitle")
        hero_sub = QLabel("Modelle, Daten und Trainingsläufe an einem Ort verwalten.")
        hero_sub.setObjectName("heroSub")
        hero_text.addWidget(hero_tag)
        hero_text.addWidget(hero_title)
        hero_text.addWidget(hero_sub)
        hero_layout.addLayout(hero_text)
        hero_layout.addStretch(1)

        self.dashboard_status = QLabel(self._status_text())
        self.dashboard_status.setObjectName("dashboardStatusChip")
        hero_layout.addWidget(self.dashboard_status, alignment=Qt.AlignRight | Qt.AlignVCenter)
        dash_layout.addWidget(hero)

        # 4 Karten im 2x2 Grid
        grid = QGridLayout()
        grid.setSpacing(8)

        # Karte 1: KI-Modelle & Neuronen
        card1 = QFrame()
        card1.setObjectName("dashCard")
        c1_layout = QVBoxLayout(card1)
        c1_layout.setContentsMargins(12, 10, 12, 10)
        c1_layout.setSpacing(5)
        c1_title = QLabel("KI-Modelle & Neuronen")
        c1_title.setObjectName("cardTitle")
        c1_sub = QLabel("Neuronales Basis-RNN & Sprachtransformer")
        c1_sub.setObjectName("cardSub")
        self.dashboard_models_detail = QLabel(self._get_models_detail_text())
        self.dashboard_models_detail.setObjectName("cardDetail")
        c1_btns = QHBoxLayout()
        b_rnn = QPushButton("⚡  RNN trainieren")
        b_rnn.setObjectName("btnCardAction")
        b_rnn.clicked.connect(lambda: self._open_training())
        b_trans = QPushButton("🔮  Transformer trainieren")
        b_trans.setObjectName("btnCardActionTrans")
        b_trans.clicked.connect(lambda: self._open_training())
        c1_btns.addWidget(b_rnn)
        c1_btns.addWidget(b_trans)
        c1_btns.addStretch(1)
        c1_layout.addWidget(c1_title)
        c1_layout.addWidget(c1_sub)
        c1_layout.addWidget(self.dashboard_models_detail)
        c1_layout.addLayout(c1_btns)
        grid.addWidget(card1, 0, 0)

        # Karte 2: Daten & Wissen
        card2 = QFrame()
        card2.setObjectName("dashCard")
        c2_layout = QVBoxLayout(card2)
        c2_layout.setContentsMargins(12, 10, 12, 10)
        c2_layout.setSpacing(5)
        c2_title = QLabel("Daten & Wissen")
        c2_title.setObjectName("cardTitle")
        c2_sub = QLabel("Lokaler Wissensspeicher")
        c2_sub.setObjectName("cardSub")
        c2_detail = QLabel("wissen.txt · gelernt.txt · Gespräche · Vektor-Gedächtnis")
        c2_detail.setObjectName("cardDetail")
        b_prof = QPushButton("Profil und Fakten öffnen  ->")
        b_prof.setObjectName("btnCardAction")
        b_prof.clicked.connect(lambda: self._open_memory())
        c2_layout.addWidget(c2_title)
        c2_layout.addWidget(c2_sub)
        c2_layout.addWidget(c2_detail)
        c2_layout.addWidget(b_prof, alignment=Qt.AlignLeft)
        grid.addWidget(card2, 0, 1)

        # Karte 3: Pipelines
        card3 = QFrame()
        card3.setObjectName("dashCard")
        c3_layout = QVBoxLayout(card3)
        c3_layout.setContentsMargins(12, 10, 12, 10)
        c3_layout.setSpacing(5)
        c3_title = QLabel("Pipelines")
        c3_title.setObjectName("cardTitle")
        c3_sub = QLabel("End-to-End Workflow")
        c3_sub.setObjectName("cardSub")
        c3_detail = QLabel("Textanalyse · Generierung · Vektorgrafiken · Systemsteuerung")
        c3_detail.setObjectName("cardDetail")
        b_chat_open = QPushButton("Neuen Chat öffnen  ->")
        b_chat_open.setObjectName("btnCardAction")
        b_chat_open.clicked.connect(self.show_chat)
        c3_layout.addWidget(c3_title)
        c3_layout.addWidget(c3_sub)
        c3_layout.addWidget(c3_detail)
        c3_layout.addWidget(b_chat_open, alignment=Qt.AlignLeft)
        grid.addWidget(card3, 1, 0)

        # Karte 4: Monitoring
        card4 = QFrame()
        card4.setObjectName("dashCard")
        c4_layout = QVBoxLayout(card4)
        c4_layout.setContentsMargins(12, 10, 12, 10)
        c4_layout.setSpacing(5)
        c4_title = QLabel("Monitoring")
        c4_title.setObjectName("cardTitle")
        c4_sub = QLabel("Systemstatus und Diagnose")
        c4_sub.setObjectName("cardSub")
        self.dash_monitoring_detail = QLabel("Hintergrundtraining: pausiert · Ressourcen bereit")
        self.dash_monitoring_detail.setObjectName("cardDetail")
        b_status = QPushButton("Status aktualisieren  ->")
        b_status.setObjectName("btnCardAction")
        b_status.clicked.connect(self.refresh_dashboard)
        c4_layout.addWidget(c4_title)
        c4_layout.addWidget(c4_sub)
        c4_layout.addWidget(self.dash_monitoring_detail)
        c4_layout.addWidget(b_status, alignment=Qt.AlignLeft)
        grid.addWidget(card4, 1, 1)

        dash_layout.addLayout(grid)

        # Schnellzugriff
        quick_frame = QFrame()
        quick_frame.setObjectName("quickFrame")
        quick_layout = QVBoxLayout(quick_frame)
        quick_layout.setContentsMargins(12, 10, 12, 10)
        quick_layout.setSpacing(8)
        quick_label = QLabel("SCHNELLZUGRIFF")
        quick_label.setObjectName("quickHeader")
        quick_layout.addWidget(quick_label)

        q_grid = QGridLayout()
        q_grid.setSpacing(6)
        q_actions = [
            ("🖼️  Letztes Bild", lambda: self._open_last_image(), "#3b82f6"),
            ("⚡  RNN trainieren", lambda: self._open_training(), "#2563eb"),
            ("🔮  Transformer", lambda: self._open_training(), "#8b5cf6"),
            ("🧠  Profil & Fakten", lambda: self._open_memory(), "#06b6d4"),
            ("✨  Offenbarung", lambda: self._open_data_viewer(), "#f59e0b"),
            ("⚙  Einstellungen", lambda: self._open_settings(), "#64748b"),
            ("Deck öffnen", lambda: self._open_deck(), "#3b82f6"),
        ]
        for idx, (label, callback, color) in enumerate(q_actions):
            btn = QPushButton(label)
            btn.setObjectName("btnQuickAction")
            btn.setStyleSheet(f"background-color: #0f172a; border: 1px solid {color}88; color: #f8fafc; border-radius: 4px; font-weight: 600; padding: 6px 10px; font-size: 8.5pt;")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(callback)
            q_grid.addWidget(btn, idx // 3, idx % 3)
        quick_layout.addLayout(q_grid)
        dash_layout.addWidget(quick_frame)

        # Letzte Aktivität
        act_frame = QFrame()
        act_frame.setObjectName("actFrame")
        act_layout = QVBoxLayout(act_frame)
        act_layout.setContentsMargins(12, 8, 12, 8)
        act_layout.setSpacing(4)
        act_header = QLabel("LETZTE AKTIVITÄT")
        act_header.setObjectName("actHeader")
        self.dashboard_activity = QLabel("Bereit für eine neue lokale Arbeitssequenz.")
        self.dashboard_activity.setObjectName("actText")
        act_layout.addWidget(act_header)
        act_layout.addWidget(self.dashboard_activity)
        dash_layout.addWidget(act_frame)

        dash_scroll.setWidget(dash_content)
        dash_page_layout = QVBoxLayout(dashboard_page)
        dash_page_layout.setContentsMargins(0, 0, 0, 0)
        dash_page_layout.addWidget(dash_scroll)
        self.central_stack.addWidget(dashboard_page)

        # Haupt-Zusammenstellung
        layout.addWidget(sidebar)
        layout.addWidget(main, 1)
        self.setCentralWidget(root)
        self._apply_appearance()

    def _refresh_model_selector(self) -> None:
        result = tet_core.handle_command("/modell optionen", context={"source": "ui"})
        self.model_selector.blockSignals(True)
        self.model_selector.clear()
        for option in result.metadata.get("modell_optionen", []):
            self.model_selector.addItem(option["name"], option["wert"])
        selected = self.model_selector.findData(result.metadata.get("modell_override", ""))
        self.model_selector.setCurrentIndex(max(0, selected))
        self.model_selector.blockSignals(False)

    def _change_model(self, _index: int) -> None:
        value = self.model_selector.currentData()
        command = "/modell zurücksetzen" if not value else f"/modell setzen {value}"
        result = tet_core.handle_command(command, context={"source": "ui"})
        self.status_label.setText(result.text)
        self.thoughts_label.setText("Modellwahl gespeichert")

    def _submit(self) -> None:
        prompt = self.input.toPlainText().strip()
        if not prompt or self._active_task_id:
            return

        self.input.clear()
        self._messages.append({"rolle": "du", "text": prompt})
        self._append_message("Du", prompt)
        self._thoughts = []
        self.thoughts_label.setText("TET arbeitet...")
        self._set_busy(True)
        auto_tools = self.auto_tools.isChecked()

        self._task_sequence += 1
        task_id = f"chat_{self._task_sequence}"
        conversation = list(self._messages)

        def run_command(stop_event, update_progress):
            def on_thought(thought: str) -> None:
                self._thoughts.append(thought)
                update_progress({"thoughts": list(self._thoughts)})

            def confirm(action: str, command: str) -> bool:
                answer = {"approved": False}
                completed = threading.Event()
                self._confirmation_bridge.requested.emit(action, command, (answer, completed))
                if not completed.wait(timeout=120):
                    return False
                return answer["approved"]

            result = tet_core.handle_command(
                prompt,
                context={
                    "messages": conversation,
                    "source": "ui",
                    "project": self._project_context,
                    "settings": {"auto_tools": auto_tools},
                },
                on_thought=on_thought,
                confirm_callback=confirm,
            )
            update_progress({"result": result})

        self._active_task_id = task_id
        self._task_manager.register_task(task_id, "Chat", run_command)
        self._task_manager.start_task(task_id)
        self._poll_timer.start()

    def _poll_task(self) -> None:
        if not self._active_task_id:
            self._poll_timer.stop()
            return
        info = self._task_manager.get_info(self._active_task_id)
        if info is None:
            return

        thoughts = info.progress.get("thoughts", [])
        if thoughts:
            self.thoughts_label.setText("  ·  ".join(thoughts[-3:]))
        if info.status in (TaskStatus.IDLE, TaskStatus.RUNNING, TaskStatus.STOPPING):
            return

        result = info.progress.get("result")
        task_result = info.progress.get("task_result")
        task_error = info.progress.get("task_error")

        if task_error:
            self._append_message("System", f"Hintergrundaufgabe fehlgeschlagen: {task_error}")
            self.status_label.setText("Fehler bei der Hintergrundaufgabe")
        elif task_result:
            # Ergebnis aus einem Hintergrundtask (Textgenerierung, Bilderstellung)
            if isinstance(task_result, str) and task_result.startswith("erstellt: "):
                bildpfad = task_result.split("erstellt: ", 1)[1].strip()
                self._last_image_path = bildpfad
                if hasattr(self, "open_image_button"):
                    self.open_image_button.show()
                if hasattr(self, "preview_image_button"):
                    self.preview_image_button.show()
                self._append_message("KI", f"Bild erstellt: {bildpfad}")
                self._messages.append({"rolle": "ki", "text": f"Bild erstellt: {bildpfad}"})
            else:
                self._append_message("KI", task_result)
                self._messages.append({"rolle": "ki", "text": task_result})
            self.thoughts_label.setText("  ·  ".join(info.progress.get("thoughts", [])) or "Antwort abgeschlossen")
            try:
                tet_core.handle_command(
                    f"/speichern {self._chat_name}",
                    context={"messages": list(self._messages), "source": "ui"},
                )
            except Exception:
                self.status_label.setText("Antwort da, Speichern fehlgeschlagen")
            else:
                self.status_label.setText("Lokal bereit · Chat gespeichert")
                self.refresh_conversations()
                if self.auto_speak.isChecked():
                    self._speak_last_response()
        elif result is not None:
            # Normales CommandResult von handle_command
            self._messages.append({"rolle": result.sender.casefold(), "text": result.text})
            self._append_message(result.sender, result.text)
            if result.is_image and result.image_path:
                self._last_image_path = result.image_path
                self.open_image_button.show()
                self.preview_image_button.show()
            if result.report:
                self._append_message("Analyse", result.report)
            self.thoughts_label.setText("  ·  ".join(result.thoughts) or "Antwort abgeschlossen")
            try:
                tet_core.handle_command(
                    f"/speichern {self._chat_name}",
                    context={"messages": list(self._messages), "source": "ui"},
                )
            except Exception:
                self.status_label.setText("Antwort da, Speichern fehlgeschlagen")
            else:
                self.status_label.setText("Lokal bereit · Chat gespeichert")
                self.refresh_conversations()
                if self.auto_speak.isChecked():
                    self._speak_last_response()
        else:
            error = info.error or "Unbekannter Fehler"
            self._append_message("System", f"Die Anfrage ist fehlgeschlagen: {error}")
            self.status_label.setText("Fehler bei der Anfrage")

        self._active_task_id = None
        self._poll_timer.stop()
        self._set_busy(False)

    def _append_message(self, sender: str, text: str) -> None:
        self.transcript_stack.setCurrentWidget(self.transcript)
        safe_sender = html.escape(sender)
        safe_text = html.escape(text).replace("\n", "<br>")
        sender_norm = sender.casefold()
        is_user = sender_norm == "du"

        badge_colors = {
            "du": ("#2563eb", "#ffffff"),
            "ki": ("#059669", "#ffffff"),
            "pc": ("#4f46e5", "#ffffff"),
            "transformer": ("#7c3aed", "#ffffff"),
            "engine": ("#0891b2", "#ffffff"),
            "system": ("#475569", "#f8fafc"),
            "analyse": ("#0284c7", "#ffffff"),
        }
        badge_bg, badge_fg = badge_colors.get(sender_norm, ("#1e293b", "#cbd5e1"))

        card_bg = "rgba(30, 58, 138, 0.16)" if is_user else "rgba(15, 23, 42, 0.75)"
        border_col = "rgba(59, 130, 246, 0.35)" if is_user else "#1e293b"

        self.transcript.append(
            f'<div style="margin-bottom:8px; padding:8px 11px; background:{card_bg}; '
            f'border:1px solid {border_col}; border-radius:6px;">'
            f'<div style="margin-bottom:4px;">'
            f'<span style="background:{badge_bg}; color:{badge_fg}; font-weight:600; '
            f'font-size:7.5pt; padding:1px 6px; border-radius:3px; letter-spacing:0.3px;">{safe_sender}</span>'
            f'</div>'
            f'<div style="color:#e2e8f0; font-size:9.5pt; line-height:1.42;">{safe_text}</div>'
            f'</div>'
        )

    def _show_confirmation(self, action: str, command: str, state: Any) -> None:
        answer, completed = state
        answer["approved"] = QMessageBox.question(
            self,
            "PC-Aktion bestätigen",
            f"TET möchte eine Aktion ausführen.\n\nAktion: {action}\nBefehl: {command}",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        ) == QMessageBox.Yes
        completed.set()

    def _set_busy(self, busy: bool) -> None:
        self.send_button.setDisabled(busy)
        self.input.setDisabled(busy)
        self.model_selector.setDisabled(busy)
        self.status_label.setText("TET arbeitet..." if busy else "Lokal bereit")

    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self._tray = QSystemTrayIcon(self.style().standardIcon(QStyle.SP_ComputerIcon), self)
        self._tray.setToolTip("TET · lokale KI")
        menu = QMenu()
        menu.addAction("TET öffnen", lambda: self._restore_window())
        menu.addAction("Neuer Chat", lambda: self._new_chat_from_tray())
        menu.addSeparator()
        menu.addAction("Beenden", lambda: self._exit_from_tray())
        self._tray.setContextMenu(menu)
        self._tray.activated.connect(
            lambda reason: self._restore_window()
            if reason == QSystemTrayIcon.ActivationReason.DoubleClick else None
        )
        self._tray.show()

    def _register_global_hotkey(self) -> None:
        if sys.platform != "win32" or QApplication.platformName() == "offscreen":
            return
        try:
            import ctypes

            app = QApplication.instance()
            self._hotkey_filter = _HotkeyEventFilter(self._restore_window)
            if app:
                app.installNativeEventFilter(self._hotkey_filter)
            self._hotkey_registered = bool(
                ctypes.windll.user32.RegisterHotKey(int(self.winId()), 0x544554, 0x4003, ord("T"))
            )
            if not self._hotkey_registered:
                if app and self._hotkey_filter:
                    app.removeNativeEventFilter(self._hotkey_filter)
                self._hotkey_filter = None
                self.status_label.setText("Hotkey Strg+Alt+T ist bereits belegt")
        except (AttributeError, OSError, TypeError):
            self._hotkey_registered = False
            self.status_label.setText("Globaler Hotkey konnte nicht registriert werden")

    def _unregister_global_hotkey(self) -> None:
        if self._hotkey_registered:
            try:
                import ctypes

                ctypes.windll.user32.UnregisterHotKey(int(self.winId()), 0x544554)
            except (AttributeError, OSError, TypeError):
                pass
        app = QApplication.instance()
        if app and self._hotkey_filter:
            app.removeNativeEventFilter(self._hotkey_filter)
        self._hotkey_filter = None
        self._hotkey_registered = False

    def _restore_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _new_chat_from_tray(self) -> None:
        self._restore_window()
        self._new_chat()

    def _exit_from_tray(self) -> None:
        self._exit_requested = True
        self._unregister_global_hotkey()
        if self._tray:
            self._tray.hide()
        self.close()
        app = QApplication.instance()
        if app:
            app.quit()

    def closeEvent(self, event) -> None:
        if self._tray and self._tray.isVisible() and not self._exit_requested:
            self.hide()
            event.ignore()
            return
        self._unregister_global_hotkey()
        event.accept()

    def _new_chat(self) -> None:
        if self._active_task_id:
            return
        self._messages.clear()
        self.input.clear()
        self.transcript.clear()
        self.transcript_stack.setCurrentWidget(self.empty_chat_state)
        self._chat_name = datetime.now().strftime("Chat_%Y%m%d_%H%M%S_%f")
        self._project_context = None
        self.thoughts_label.setText("Neuer Chat")
        self.status_label.setText("Lokal bereit · Neuer Chat")
        self.chat_list.clearSelection()
        self.chat_search.clear()

    def refresh_conversations(self) -> None:
        result = tet_core.handle_command("/unterhaltungen", context={"source": "ui"})
        self._chat_metadata = result.metadata.get("conversation_metadata", {})
        self.chat_list.clear()
        for name in result.metadata.get("conversation_names", []):
            chat_name = str(name)
            metadata = self._chat_metadata.get(chat_name, {})
            prefix = "★ " if metadata.get("pinned") else ""
            group = metadata.get("projekt") or metadata.get("ordner")
            suffix = f"  ·  {group}" if group else ""
            item = QListWidgetItem(f"{prefix}{chat_name}{suffix}")
            item.setData(Qt.UserRole, chat_name)
            self.chat_list.addItem(item)

    def _filter_conversation_list(self, query: str) -> None:
        normalized = query.casefold().strip()
        for index in range(self.chat_list.count()):
            item = self.chat_list.item(index)
            item.setHidden(bool(normalized) and normalized not in item.text().casefold())

    def _search_conversations(self) -> None:
        query = self.chat_search.text().strip()
        if not query:
            self.refresh_conversations()
            return
        result = tet_core.handle_command(f"/chat suche {query}", context={"source": "ui"})
        self.chat_list.clear()
        for match in result.metadata.get("search_results", []):
            name = str(match.get("name", ""))
            item = QListWidgetItem(name)
            item.setData(Qt.UserRole, name)
            self.chat_list.addItem(item)

    def _load_conversation(self, item) -> None:
        name = str(item.data(Qt.UserRole) or item.text())
        result = tet_core.handle_command(f"/laden {name}", context={"source": "ui"})
        messages = result.metadata.get("loaded_messages")
        if messages is None:
            self.status_label.setText(result.text)
            return
        self._chat_name = name
        self._project_context = result.metadata.get("chat_metadata", {}).get("projekt")
        self._messages = list(messages)
        self.transcript.clear()
        for message in self._messages:
            self._append_message(str(message.get("rolle", "")), str(message.get("text", "")))
        self.transcript_stack.setCurrentWidget(self.transcript)
        self.status_label.setText(f"Chat geladen · {name}")
        self.thoughts_label.setText("Unterhaltung fortsetzen")

    def _show_chat_menu(self, position) -> None:
        item = self.chat_list.itemAt(position)
        if item is None:
            return
        self.chat_list.setCurrentItem(item)
        name = str(item.data(Qt.UserRole) or item.text())
        metadata = self._chat_metadata.get(name, {})
        menu = QMenu(self)
        menu.addAction("Öffnen", lambda: self._load_conversation(item))
        menu.addAction("Umbenennen", lambda: self._rename_conversation(name))
        menu.addAction("Lösen" if metadata.get("pinned") else "Anheften", lambda: self._toggle_chat_pin(name))
        menu.addAction("Projekt zuordnen", lambda: self._assign_chat_group(name, "projekt"))
        menu.addAction("Ordner zuordnen", lambda: self._assign_chat_group(name, "ordner"))
        menu.addAction("Exportieren", lambda: self._export_conversation(name))
        menu.addAction("Löschen", lambda: self._delete_conversation(name))
        menu.addSeparator()
        menu.addAction("Letzte Änderung rückgängig", self._undo_chat_change)
        menu.exec(self.chat_list.mapToGlobal(position))

    def _rename_conversation(self, name: str) -> None:
        new_name, accepted = QInputDialog.getText(self, "Chat umbenennen", "Neuer Name:", text=name)
        if not accepted or not new_name.strip():
            return
        result = tet_core.handle_command(
            f"/chat umbenennen {shlex.quote(name)} {shlex.quote(new_name.strip())}",
            context={"source": "ui"},
            confirm_callback=self._confirm_chat_action,
        )
        self.status_label.setText(result.text)
        if result.text.startswith("Unterhaltung umbenannt:") and self._chat_name == name:
            self._chat_name = result.text.split("->", 1)[1].strip()
        self.refresh_conversations()

    def _toggle_chat_pin(self, name: str) -> None:
        result = tet_core.handle_command(
            f"/chat pin {shlex.quote(name)}",
            context={"source": "ui"},
        )
        self.status_label.setText(result.text)
        self.refresh_conversations()

    def _assign_chat_group(self, name: str, group_type: str) -> None:
        title = "Projekt zuordnen" if group_type == "projekt" else "Chat-Ordner zuordnen"
        group_name, accepted = QInputDialog.getText(self, title, "Name:")
        if not accepted or not group_name.strip():
            return
        result = tet_core.handle_command(
            f"/chat {group_type} {shlex.quote(name)} {shlex.quote(group_name.strip())}",
            context={"source": "ui"},
        )
        self.status_label.setText(result.text)
        if self._chat_name == name and group_type == "projekt":
            self._project_context = group_name.strip()
        self.refresh_conversations()

    def _delete_conversation(self, name: str) -> None:
        result = tet_core.handle_command(
            f"/chat löschen {name}",
            context={"source": "ui"},
            confirm_callback=self._confirm_chat_action,
        )
        self.status_label.setText(result.text)
        if result.text.startswith("Unterhaltung gelöscht:") and self._chat_name == name:
            self._new_chat()
        self.refresh_conversations()

    def _undo_chat_change(self) -> None:
        result = tet_core.handle_command("/chat undo", context={"source": "ui"})
        self.status_label.setText(result.text)
        self.refresh_conversations()

    def _export_conversation(self, name: str) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Unterhaltung exportieren",
            f"{name}.json",
            "TET-Unterhaltung (*.json)",
        )
        if not path:
            return
        if not path.casefold().endswith(".json"):
            path += ".json"
        result = tet_core.handle_command(
            f"/chat export {shlex.quote(name)} {shlex.quote(path)}",
            context={"source": "ui"},
        )
        self.status_label.setText(result.text)

    def _import_conversation(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Unterhaltung importieren", "", "JSON-Datei (*.json)")
        if not path:
            return
        name, accepted = QInputDialog.getText(self, "Unterhaltung importieren", "Name für den Chat:")
        if not accepted or not name.strip():
            return
        result = tet_core.handle_command(
            f"/chat import {shlex.quote(path)} {shlex.quote(name.strip())}",
            context={"source": "ui"},
        )
        messages = result.metadata.get("loaded_messages")
        if messages is not None:
            self._chat_name = str(result.metadata["conversation_name"])
            self._messages = list(messages)
            self.transcript.clear()
            for message in self._messages:
                self._append_message(str(message.get("rolle", "")), str(message.get("text", "")))
            self.refresh_conversations()
        self.status_label.setText(result.text)

    def _confirm_chat_action(self, action: str, command: str) -> bool:
        return QMessageBox.question(
            self,
            "Änderung bestätigen",
            f"Aktion: {action}\n\n{command}",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        ) == QMessageBox.Yes

    def _insert_command(self, command: str) -> None:
        self.input.insertPlainText(command)
        self.input.setFocus()

    def _speak_last_response(self) -> None:
        result = tet_core.handle_command(
            "/sprich",
            context={"messages": self._messages, "settings": self._settings, "source": "ui"},
        )
        self.status_label.setText(result.text)
        self._update_speech_ui(True)

    def _stop_speech(self) -> None:
        result = tet_core.handle_command("/sprache stoppen", context={"source": "ui"})
        self.status_label.setText(result.text)
        self._update_speech_ui(False)

    def _check_speech_state(self) -> None:
        try:
            from sprach_ausgabe import ist_sprachausgabe_aktiv
            active = ist_sprachausgabe_aktiv()
        except Exception:
            active = False
        self._update_speech_ui(active)

    def _update_speech_ui(self, is_speaking: bool) -> None:
        if hasattr(self, "speech_indicator"):
            self.speech_indicator.setVisible(is_speaking)
        if hasattr(self, "btn_header_stop_speak"):
            self.btn_header_stop_speak.setVisible(is_speaking)


    def _open_last_image(self) -> None:
        result = tet_core.handle_command(
            "/bild öffnen",
            context={"image_path": self._last_image_path, "source": "ui"},
        )
        self.status_label.setText(result.text)

    def _preview_last_image(self) -> None:
        result = tet_core.handle_command(
            "/bild vorschau",
            context={"image_path": self._last_image_path, "source": "ui"},
        )
        svg = result.metadata.get("svg")
        if not svg:
            self.status_label.setText(result.text)
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Letztes Bild")
        dialog.resize(820, 620)
        layout = QVBoxLayout(dialog)
        preview = QSvgWidget(dialog)
        preview.load(QByteArray(svg.encode("utf-8")))
        layout.addWidget(preview)
        dialog.exec()

    def _open_memory(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Lokales Gedächtnis")
        dialog.resize(680, 500)
        layout = QVBoxLayout(dialog)
        profile = QLabel()
        profile.setWordWrap(True)
        entries = QListWidget()
        layout.addWidget(profile)
        layout.addWidget(entries, 1)

        actions = QHBoxLayout()
        edit_button = QPushButton("Bearbeiten")
        delete_button = QPushButton("Löschen")
        undo_button = QPushButton("Rückgängig")
        reset_button = QPushButton("Gedächtnis zurücksetzen")
        actions.addWidget(edit_button)
        actions.addWidget(delete_button)
        actions.addWidget(undo_button)
        actions.addStretch(1)
        actions.addWidget(reset_button)
        layout.addLayout(actions)

        def refresh() -> None:
            result = tet_core.handle_command("/gedaechtnis liste", context={"source": "ui"})
            details = result.metadata.get("profile", {})
            profile.setText(
                f"Name: {details.get('name') or 'nicht angegeben'}    "
                f"Wohnort: {details.get('wohnort') or 'nicht angegeben'}    "
                f"Interessen: {', '.join(details.get('interessen', [])) or 'keine'}"
            )
            entries.clear()
            for kind, values in (("fakt", result.metadata.get("facts", [])), ("notiz", result.metadata.get("notes", []))):
                for value in values:
                    item = entries.addItem(
                        f"{kind.capitalize()} {value['index'] + 1} · {value.get('text', '')}"
                    )
                    row = entries.item(entries.count() - 1)
                    row.setData(Qt.UserRole, (kind, value["index"], value.get("text", "")))

        def selected_entry():
            item = entries.currentItem()
            return item.data(Qt.UserRole) if item else None

        def edit_entry() -> None:
            value = selected_entry()
            if not value:
                return
            kind, index, old_text = value
            if "[maskiert]" in old_text:
                QMessageBox.warning(dialog, "Gedächtnis", "Dieser maskierte Eintrag kann hier nicht überschrieben werden.")
                return
            text, accepted = QInputDialog.getText(dialog, "Eintrag bearbeiten", "Neuer Text:", text=old_text)
            if not accepted or not text.strip():
                return
            result = tet_core.handle_command(
                f"/gedaechtnis {kind} bearbeiten {index} {text.strip()}",
                context={"source": "ui"},
                confirm_callback=self._confirm_chat_action,
            )
            self.status_label.setText(result.text)
            refresh()

        def delete_entry() -> None:
            value = selected_entry()
            if not value:
                return
            kind, index, _ = value
            result = tet_core.handle_command(
                f"/gedaechtnis {kind} löschen {index}",
                context={"source": "ui"},
                confirm_callback=self._confirm_chat_action,
            )
            self.status_label.setText(result.text)
            refresh()

        def undo_change() -> None:
            result = tet_core.handle_command("/gedaechtnis undo", context={"source": "ui"})
            self.status_label.setText(result.text)
            refresh()

        def reset_memory() -> None:
            result = tet_core.handle_command(
                "/gedaechtnis zurücksetzen",
                context={"source": "ui"},
                confirm_callback=self._confirm_chat_action,
            )
            self.status_label.setText(result.text)
            refresh()

        edit_button.clicked.connect(edit_entry)
        delete_button.clicked.connect(delete_entry)
        undo_button.clicked.connect(undo_change)
        reset_button.clicked.connect(reset_memory)
        refresh()
        dialog.exec()

    def _open_training(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Lokales Modelltraining")
        dialog.resize(700, 520)
        layout = QVBoxLayout(dialog)

        controls = QHBoxLayout()
        size = QComboBox()
        size.addItems(["nano", "small", "medium", "large"])
        epochs = QSpinBox()
        epochs.setRange(1, 100)
        epochs.setValue(5)
        controls.addWidget(QLabel("Modellgröße"))
        controls.addWidget(size)
        controls.addWidget(QLabel("Epochen"))
        controls.addWidget(epochs)
        controls.addStretch(1)
        layout.addLayout(controls)

        note = QLabel("Das Training speichert einen neuen Kandidaten unter engine_modelle/candidates. Originalgewichte werden nicht aktiviert oder überschrieben.")
        note.setWordWrap(True)
        layout.addWidget(note)
        status = QLabel("Kein Trainingsjob ausgewählt")
        candidate = QLabel("")
        progress = QProgressBar()
        logs = QTextBrowser()
        layout.addWidget(status)
        layout.addWidget(candidate)
        layout.addWidget(progress)
        layout.addWidget(logs, 1)

        buttons = QHBoxLayout()
        start_button = QPushButton("Kandidatentraining starten")
        stop_button = QPushButton("Training stoppen")
        stop_button.setEnabled(False)
        buttons.addWidget(start_button)
        buttons.addWidget(stop_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        active_task = {"id": None}
        timer = QTimer(dialog)
        timer.setInterval(500)

        def refresh_training() -> None:
            result = tet_core.handle_command("/training status", context={"source": "ui"})
            tasks = result.metadata.get("tasks", [])
            task = next((item for item in tasks if item["id"] == active_task["id"]), None)
            if task is None and active_task["id"] is None:
                task = next((item for item in reversed(tasks) if item["status"] == "running"), None)
                if task:
                    active_task["id"] = task["id"]
                    candidate.setText(str(task["progress"].get("candidate", "")))
            if task is None:
                return
            task_progress = task.get("progress", {})
            epoch = int(task_progress.get("epoch", 0))
            total = int(task_progress.get("epochs", 0))
            progress.setRange(0, total or 0)
            progress.setValue(epoch)
            metrics = []
            if total:
                metrics.append(f"Epoche {epoch}/{total}")
            if "loss" in task_progress:
                metrics.append(f"Loss {task_progress['loss']:.4f}")
            if "perplexity" in task_progress:
                metrics.append(f"PPL {task_progress['perplexity']:.1f}")
            status.setText(f"{task['name']} · {task['status']}" + (" · " + " · ".join(metrics) if metrics else ""))
            candidate_path = task_progress.get("candidate")
            if candidate_path:
                candidate.setText(f"Kandidat: {candidate_path}")
            log_tail = task_progress.get("log_tail", [])
            if log_tail:
                logs.setPlainText("\n".join(log_tail))
                logs.moveCursor(QTextCursor.End)
            running = task["status"] in {"running", "stopping"}
            start_button.setEnabled(not running)
            stop_button.setEnabled(running)
            if not running:
                timer.stop()

        def start_training() -> None:
            result = tet_core.handle_command(
                f"/training starten {size.currentText()} {epochs.value()}",
                context={"source": "ui"},
            )
            status.setText(result.text)
            if result.metadata.get("task_id"):
                active_task["id"] = result.metadata["task_id"]
                candidate.setText(f"Kandidat: {result.metadata['candidate_path']}")
                start_button.setEnabled(False)
                stop_button.setEnabled(True)
                timer.start()

        def stop_training() -> None:
            task_id = active_task["id"]
            if not task_id:
                return
            result = tet_core.handle_command(
                f"/training stoppen {task_id}",
                context={"source": "ui"},
                confirm_callback=self._confirm_chat_action,
            )
            status.setText(result.text)
            refresh_training()

        start_button.clicked.connect(start_training)
        stop_button.clicked.connect(stop_training)
        timer.timeout.connect(refresh_training)
        refresh_training()
        dialog.exec()

    def show_dashboard(self) -> None:
        self.central_stack.setCurrentIndex(1)
        self.btn_dashboard.setProperty("active", "true")
        self.btn_chat.setProperty("active", "false")
        self.btn_dashboard.style().unpolish(self.btn_dashboard)
        self.btn_dashboard.style().polish(self.btn_dashboard)
        self.btn_chat.style().unpolish(self.btn_chat)
        self.btn_chat.style().polish(self.btn_chat)
        self.refresh_dashboard()

    def show_chat(self) -> None:
        self.central_stack.setCurrentIndex(0)
        self.btn_chat.setProperty("active", "true")
        self.btn_dashboard.setProperty("active", "false")
        self.btn_chat.style().unpolish(self.btn_chat)
        self.btn_chat.style().polish(self.btn_chat)
        self.btn_dashboard.style().unpolish(self.btn_dashboard)
        self.btn_dashboard.style().polish(self.btn_dashboard)
        self.input.setFocus()

    def _status_text(self) -> str:
        try:
            result = tet_core.handle_command("/status", context={"source": "ui"})
            models = result.metadata.get("models", {}) if result.metadata else {}
            rnn_found = models.get("rnn", {}).get("vorhanden", False)
            tf_found = models.get("transformer", {}).get("vorhanden", False)
            rnn_state = "RNN (512 Neuronen)" if rnn_found else "RNN bereit"
            tf_state = "Transformer (128 Neuronen, Ep. 0)" if tf_found else "Transformer bereit"
            return f"{rnn_state} · {tf_state}"
        except Exception:
            return "RNN bereit · Transformer bereit"

    def _get_models_detail_text(self) -> str:
        try:
            result = tet_core.handle_command("/status", context={"source": "ui"})
            models = result.metadata.get("models", {}) if result.metadata else {}
            rnn_found = models.get("rnn", {}).get("vorhanden", False)
            tf_found = models.get("transformer", {}).get("vorhanden", False)
            rnn_info = "⚡ Basis-RNN: Bereit (512 Neuronen)" if rnn_found else "⚡ Basis-RNN: Modell vorhanden"
            tf_info = "🔮 Transformer: Bereit (128 Neuronen, Epoche 0)" if tf_found else "🔮 Transformer: Bereit"
            return f"{rnn_info}\n{tf_info}"
        except Exception:
            return "⚡ Basis-RNN: Bereit\n🔮 Transformer: Bereit"

    def refresh_dashboard(self) -> None:
        try:
            result = tet_core.handle_command("/status", context={"source": "ui"})
            data = result.metadata or {}
            cpu = data.get("cpu_percent")
            memory = data.get("memory", {})
            cpu_str = f"CPU: {cpu:.1f}%" if isinstance(cpu, (int, float)) else "CPU: aktiv"
            mem_str = f"RAM: {memory.get('percent', 0)}%" if memory else "RAM: aktiv"
            self.dash_monitoring_detail.setText(f"{cpu_str} · {mem_str} · Lokale Ressourcen aktiv")
            self.dashboard_status.setText(self._status_text())
            self.dashboard_models_detail.setText(self._get_models_detail_text())
            self.dashboard_activity.setText(f"Systemstatus erfasst ({datetime.now().strftime('%H:%M:%S')}) · Bereit für Anfragen.")
        except Exception:
            pass

    def _open_dashboard(self) -> None:
        self.show_dashboard()
        dialog = QDialog(self)
        dialog.setWindowTitle("TET-Systemstatus")
        dialog.resize(620, 520)
        layout = QVBoxLayout(dialog)
        heading = QLabel("System und Modelle")
        heading.setObjectName("pageTitle")
        layout.addWidget(heading)
        resources = QLabel()
        resources.setWordWrap(True)
        layout.addWidget(resources)
        model_list = QListWidget()
        tasks_list = QListWidget()
        layout.addWidget(QLabel("Lokale Checkpoints"))
        layout.addWidget(model_list, 1)
        layout.addWidget(QLabel("Laufende und letzte Aufgaben"))
        layout.addWidget(tasks_list, 1)

        def refresh() -> None:
            tasks = [
                {
                    "id": task.id,
                    "name": task.name,
                    "status": task.status.value,
                    "progress": dict(task.progress),
                    "error": task.error,
                }
                for task in self._task_manager.list_tasks()
            ]
            result = tet_core.handle_command(
                "/status",
                context={"source": "ui", "tasks": tasks},
            )
            data = result.metadata
            cpu = data.get("cpu_percent")
            memory = data.get("memory")
            cpu_text = f"{cpu:.1f}%" if isinstance(cpu, (int, float)) else "nicht verfügbar"
            memory_text = (
                f"{memory['percent']}% genutzt · {memory['available_gib']:.1f}/{memory['total_gib']:.1f} GiB frei"
                if memory else "nicht verfügbar"
            )
            resources.setText(
                f"CPU: {cpu_text} · {data.get('cpu_count') or 'unbekannt'} logische Kerne\n"
                f"RAM: {memory_text}\nGPU: {data.get('gpu', 'nicht abgefragt')}"
            )
            model_list.clear()
            for name, model in data.get("models", {}).items():
                state = "vorhanden" if model.get("vorhanden") else "nicht vorhanden"
                model_list.addItem(f"{name} · {state}")
            tasks_list.clear()
            for task in data.get("tasks", []):
                detail = task.get("progress", {}).get("log", "")
                tasks_list.addItem(f"{task['name']} · {task['status']}" + (f" · {detail}" if detail else ""))

        timer = QTimer(dialog)
        timer.setInterval(1000)
        timer.timeout.connect(refresh)
        refresh()
        timer.start()
        dialog.exec()

    def _open_data_viewer(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Offenbarung · Lokaler Datenbestand")
        dialog.resize(1040, 680)
        layout = QVBoxLayout(dialog)
        toolbar = QHBoxLayout()
        path_label = QLabel("Freigegebene lokale Dateien")
        previous_page = QPushButton("Zurück")
        next_page = QPushButton("Weiter")
        previous_page.setEnabled(False)
        next_page.setEnabled(False)
        refresh_button = QPushButton("Aktualisieren")
        toolbar.addWidget(path_label, 1)
        toolbar.addWidget(previous_page)
        toolbar.addWidget(next_page)
        toolbar.addWidget(refresh_button)
        layout.addLayout(toolbar)

        splitter = QSplitter(Qt.Horizontal)
        tree = QTreeWidget()
        tree.setHeaderLabels(["Datei", "Größe"])
        preview = QTextBrowser()
        preview.setOpenExternalLinks(False)
        page_state = {"path": None, "offset": 0, "next_offset": None, "total": 0}
        splitter.addWidget(tree)
        splitter.addWidget(preview)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter, 1)

        def load_page(offset: int) -> None:
            path = page_state["path"]
            if not path:
                return
            suffix = f" {offset}" if offset else ""
            result = tet_core.handle_command(f"/dateien lesen {path}{suffix}", context={"source": "ui"})
            content = result.metadata.get("content", result.text)
            page_state.update({
                "offset": result.metadata.get("offset", offset),
                "next_offset": result.metadata.get("next_offset"),
                "total": result.metadata.get("total_chars", len(content)),
            })
            start = page_state["offset"] + 1 if content else 0
            end = page_state["offset"] + len(content)
            path_label.setText(f"{result.metadata.get('path', path)} · {start}-{end}/{page_state['total']}")
            preview.setPlainText(content)
            previous_page.setEnabled(page_state["offset"] > 0)
            next_page.setEnabled(page_state["next_offset"] is not None)

        def show_file(item, column=0) -> None:
            path = item.data(0, Qt.UserRole)
            if not path:
                return
            page_state["path"] = path
            load_page(0)

        def refresh() -> None:
            result = tet_core.handle_command("/dateien liste", context={"source": "ui"})
            tree.clear()
            page_state.update({"path": None, "offset": 0, "next_offset": None, "total": 0})
            preview.clear()
            previous_page.setEnabled(False)
            next_page.setEnabled(False)
            for entry in result.metadata.get("files", []):
                parts = entry["path"].split("/")
                parent = None
                for index, part in enumerate(parts):
                    is_file = index == len(parts) - 1
                    siblings = tree.invisibleRootItem() if parent is None else parent
                    found = None
                    for child_index in range(siblings.childCount()):
                        child = siblings.child(child_index)
                        if child.text(0) == part:
                            found = child
                            break
                    if found is None:
                        size = f"{entry['bytes']} B" if is_file else ""
                        found = QTreeWidgetItem([part, size])
                        if parent is None:
                            tree.addTopLevelItem(found)
                        else:
                            parent.addChild(found)
                    parent = found
                parent.setData(0, Qt.UserRole, entry["path"])
            tree.expandAll()
            path_label.setText(f"{len(result.metadata.get('files', []))} freigegebene Dateien")

        tree.itemActivated.connect(show_file)
        previous_page.clicked.connect(lambda: load_page(max(0, page_state["offset"] - 10_000)))
        next_page.clicked.connect(lambda: load_page(page_state["next_offset"] or 0))
        refresh_button.clicked.connect(refresh)
        refresh()
        dialog.exec()

    def _open_settings(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Einstellungen")
        dialog.setMinimumWidth(430)
        form = QFormLayout(dialog)

        auto_tools = QCheckBox("Automatische Textauswertung")
        auto_tools.setChecked(bool(self._settings.get("auto_tools", True)))
        auto_speak = QCheckBox("Sprachausgabe automatisch starten")
        auto_speak.setChecked(bool(self._settings.get("auto_speak", False)))
        speech_recognition = QCheckBox("Offline-Spracherkennung")
        speech_recognition.setChecked(bool(self._settings.get("speech_recognition_enabled", False)))
        speech_recognition.setEnabled(False)
        speech_recognition.setToolTip("Offline-Spracherkennung wird in einem späteren Meilenstein ergänzt.")
        allow_safe_pc = QCheckBox("Unkritische PC-Aktionen ohne Rückfrage erlauben")
        allow_safe_pc.setChecked(bool(self._settings.get("allow_all_pc_actions", False)))
        security_status = tet_core.handle_command("/pc sicherheit status", context={"source": "ui"})
        emergency_blocked = "Not-Aus=an" in security_status.text or "Widerruf=an" in security_status.text
        emergency_state = {"blocked": emergency_blocked}
        emergency_label = QLabel(security_status.text)
        emergency_button = QPushButton("PC-Steuerung freigeben" if emergency_blocked else "Not-Aus aktivieren")

        def toggle_emergency_stop() -> None:
            if emergency_state["blocked"] and QMessageBox.question(
                dialog,
                "Sicherheitsfreigabe bestätigen",
                "Soll der Not-Aus aufgehoben werden? Riskante Aktionen benötigen weiterhin eine Einzelbestätigung.",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            ) != QMessageBox.Yes:
                return
            command = "/pc sicherheit freigeben" if emergency_state["blocked"] else "/pc sicherheit aktivieren"
            tet_core.handle_command(command, context={"source": "ui"})
            refreshed_status = tet_core.handle_command("/pc sicherheit status", context={"source": "ui"})
            emergency_state["blocked"] = "Not-Aus=an" in refreshed_status.text or "Widerruf=an" in refreshed_status.text
            emergency_label.setText(refreshed_status.text)
            emergency_button.setText("PC-Steuerung freigeben" if emergency_state["blocked"] else "Not-Aus aktivieren")

        emergency_button.clicked.connect(lambda: toggle_emergency_stop())

        theme = QComboBox()
        theme.addItem("Dunkel", "dunkel")
        theme.addItem("Hell", "hell")
        theme.setCurrentIndex(max(0, theme.findData(self._settings.get("theme_mode", "dunkel"))))
        font_size = QSpinBox()
        font_size.setRange(8, 24)
        font_size.setValue(int(self._settings.get("font_size", 10)))
        colors = {
            "background_color": str(self._settings.get("background_color", "#0b1220")),
            "accent_color": str(self._settings.get("accent_color", "#2563eb")),
        }
        background_button = QPushButton(colors["background_color"])
        accent_button = QPushButton(colors["accent_color"])

        def choose_color(key: str, button: QPushButton) -> None:
            from PySide6.QtGui import QColor

            color = QColorDialog.getColor(QColor(colors[key]), dialog)
            if color.isValid():
                colors[key] = color.name()
                button.setText(color.name())

        background_button.clicked.connect(lambda: choose_color("background_color", background_button))
        accent_button.clicked.connect(lambda: choose_color("accent_color", accent_button))
        sammler_kontakt = QLineEdit(str(self._settings.get("sammler_kontakt", "")))
        sammler_kontakt.setPlaceholderText("z. B. tet@example.de – Pflicht für den Datensammler")
        sammler_kontakt.setToolTip(
            "Kontaktadresse im User-Agent des Datensammlers. Ohne Angabe startet der Sammler nicht."
        )
        tts_voice_combo = QComboBox()
        tts_voice_combo.addItem("System-Standard", "")
        try:
            from sprach_ausgabe import ermittle_verfuegbare_stimmen
            verfuegbare_stimmen = ermittle_verfuegbare_stimmen()
            for v in verfuegbare_stimmen:
                display_name = f"{v['name']} ({v['kultur']})"
                tts_voice_combo.addItem(display_name, v['name'])
        except Exception:
            pass
        current_voice = self._settings.get("tts_voice", "")
        idx = tts_voice_combo.findData(current_voice)
        if idx >= 0:
            tts_voice_combo.setCurrentIndex(idx)

        tts_rate_spin = QSpinBox()
        tts_rate_spin.setRange(-10, 10)
        tts_rate_spin.setValue(int(self._settings.get("tts_rate", 0)))
        tts_rate_spin.setToolTip("Sprechtempo: -10 (sehr langsam) bis +10 (sehr schnell), 0 = Normal.")

        form.addRow(auto_tools)
        form.addRow(auto_speak)
        form.addRow("Stimme (SAPI)", tts_voice_combo)
        form.addRow("Sprechtempo", tts_rate_spin)
        form.addRow(speech_recognition)
        form.addRow(allow_safe_pc)
        form.addRow("PC-Sicherheit", emergency_label)
        form.addRow(emergency_button)
        form.addRow("Farbschema", theme)
        form.addRow("Schriftgröße", font_size)
        form.addRow("Hintergrundfarbe", background_button)
        form.addRow("Akzentfarbe", accent_button)
        form.addRow("Sammler-Kontakt", sammler_kontakt)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.rejected.connect(dialog.reject)
        buttons.accepted.connect(dialog.accept)
        form.addRow(buttons)
        if dialog.exec() != QDialog.Accepted:
            return

        updates = {
            "auto_tools": auto_tools.isChecked(),
            "auto_speak": auto_speak.isChecked(),
            "tts_voice": tts_voice_combo.currentData(),
            "tts_rate": tts_rate_spin.value(),
            "speech_recognition_enabled": False,
            "allow_all_pc_actions": allow_safe_pc.isChecked(),
            "theme_mode": theme.currentData(),
            "font_size": font_size.value(),
            "background_color": background_button.text(),
            "accent_color": accent_button.text(),
            "sammler_kontakt": sammler_kontakt.text().strip(),
        }
        result = tet_core.handle_command(
            "/einstellungen speichern",
            context={"source": "ui", "settings_updates": updates},
        )
        if not result.text.endswith("gespeichert."):
            QMessageBox.warning(self, "Einstellungen", result.text)
            return
        self._settings.update(updates)
        self.auto_tools.setChecked(updates["auto_tools"])
        self.auto_speak.setChecked(updates["auto_speak"])
        self._apply_appearance()
        self.status_label.setText(result.text)

    def _apply_appearance(self) -> None:
        font_size = int(self._settings.get("font_size", 10))
        bg_primary = str(self._settings.get("background_color", "#090d16"))
        if bg_primary == "#0b1220":
            bg_primary = "#090d16"
        accent = str(self._settings.get("accent_color", "#3b82f6"))

        self.setStyleSheet(f"""
            QMainWindow {{
                background-color: {bg_primary};
                color: #f8fafc;
            }}
            QWidget {{
                font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, 'Segoe UI Emoji', sans-serif;
                font-size: {font_size}pt;
                color: #cbd5e1;
            }}
            QWidget#sidebar {{
                background-color: #0c1220;
                border-right: 1px solid #1a2438;
            }}
            QLabel#brand {{
                color: #f8fafc;
                font-size: 10pt;
                font-weight: 700;
                letter-spacing: 0.5px;
            }}
            QLabel#brandSub {{
                color: #64748b;
                font-size: 7.5pt;
                letter-spacing: 0.3px;
            }}
            QPushButton#btnNewChat {{
                background-color: #2563eb;
                color: #ffffff;
                font-size: 9pt;
                font-weight: 600;
                border: none;
                border-radius: 5px;
                padding: 6px 10px;
                text-align: center;
            }}
            QPushButton#btnNewChat:hover {{
                background-color: #1d4ed8;
            }}
            QPushButton#btnNav {{
                background-color: transparent;
                color: #94a3b8;
                font-size: 8.5pt;
                border: none;
                border-radius: 4px;
                text-align: left;
                padding: 5px 10px;
            }}
            QPushButton#btnNav:hover {{
                background-color: #152033;
                color: #f8fafc;
            }}
            QPushButton#btnNav[active="true"] {{
                background-color: #1e293b;
                color: #38bdf8;
                font-weight: 600;
            }}
            QPushButton#btnTool {{
                background-color: #0f172a;
                color: #94a3b8;
                font-size: 8.5pt;
                border: 1px solid #1e293b;
                border-radius: 4px;
                text-align: left;
                padding: 5px 8px;
            }}
            QPushButton#btnTool:hover {{
                background-color: #1a253c;
                color: #f8fafc;
                border-color: #334155;
            }}
            QPushButton#btnToolSmall {{
                background-color: #0f172a;
                color: #94a3b8;
                font-size: 8pt;
                font-weight: 600;
                border: 1px solid #1e293b;
                border-radius: 4px;
                padding: 3px 8px;
            }}
            QPushButton#btnToolSmall:hover {{
                background-color: #1e293b;
                color: #f8fafc;
            }}
            QLabel#historyHeader, QLabel#quickHeader, QLabel#actHeader {{
                color: #64748b;
                font-size: 7.5pt;
                font-weight: 700;
                letter-spacing: 0.6px;
                margin-top: 4px;
            }}
            QLineEdit#chatSearch {{
                background-color: #090d16;
                color: #f8fafc;
                border: 1px solid #1e293b;
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 8.5pt;
            }}
            QLineEdit#chatSearch:focus {{
                border: 1px solid #3b82f6;
            }}
            QListWidget#chatList {{
                background-color: #090d16;
                color: #cbd5e1;
                border: 1px solid #1a2438;
                border-radius: 4px;
                padding: 2px;
            }}
            QListWidget#chatList::item {{
                padding: 4px 8px;
                border-radius: 3px;
                font-size: 8.5pt;
            }}
            QListWidget#chatList::item:hover {{
                background-color: #152033;
                color: #ffffff;
            }}
            QListWidget#chatList::item:selected {{
                background-color: #1e293b;
                color: #38bdf8;
                font-weight: 600;
            }}
            QPushButton#btnSettings {{
                background-color: #0f172a;
                color: #94a3b8;
                border: 1px solid #1e293b;
                border-radius: 4px;
                padding: 5px;
                font-size: 8.5pt;
            }}
            QPushButton#btnSettings:hover {{
                background-color: #1a253c;
                color: #ffffff;
            }}
            QFrame#headerFrame {{
                background-color: #0c1220;
                border: 1px solid #1a2438;
                border-radius: 6px;
            }}
            QFrame#accentBar {{
                background-color: #3b82f6;
                border-radius: 1px;
            }}
            QLabel#headerTitle {{
                color: #f8fafc;
                font-size: 11pt;
                font-weight: 700;
            }}
            QLabel#headerSub {{
                color: #64748b;
                font-size: 7.5pt;
            }}
            QLabel#status {{
                color: #38bdf8;
                font-size: 8pt;
                font-weight: 500;
                background-color: #090d16;
                border: 1px solid #1e293b;
                border-radius: 10px;
                padding: 2px 8px;
            }}
            QPushButton#btnHeaderAction {{
                background-color: #0f172a;
                color: #94a3b8;
                border: 1px solid #1e293b;
                border-radius: 4px;
                padding: 3px 8px;
                font-size: 8pt;
            }}
            QPushButton#btnHeaderAction:hover {{
                background-color: #1e293b;
                color: #ffffff;
                border-color: #334155;
            }}
            QPushButton#btnHeaderActionStop {{
                background-color: #7f1d1d;
                color: #fca5a5;
                border: 1px solid #b91c1c;
                border-radius: 4px;
                padding: 3px 8px;
                font-size: 8pt;
                font-weight: 600;
            }}
            QPushButton#btnHeaderActionStop:hover {{
                background-color: #991b1b;
                color: #ffffff;
            }}
            QLabel#speechIndicator {{
                color: #38bdf8;
                font-size: 8pt;
                font-weight: 600;
                background-color: #0c1a30;
                border: 1px solid #2563eb;
                border-radius: 10px;
                padding: 2px 8px;
            }}
            QTextBrowser#transcript {{
                background-color: #080c16;
                color: #cbd5e1;
                border: 1px solid #1a2438;
                border-radius: 6px;
                padding: 10px;
                line-height: 1.4;
            }}
            QLabel#thoughts {{
                background-color: #090d16;
                color: #64748b;
                border: 1px solid #1a2438;
                border-radius: 4px;
                padding: 2px 8px;
                font-size: 8pt;
            }}
            QFrame#composerFrame {{
                background-color: #0c1220;
                border: 1px solid #1e293b;
                border-radius: 6px;
            }}
            QFrame#composerFrame:focus-within {{
                border-color: #3b82f6;
            }}
            QTextEdit#chatInput {{
                background-color: transparent;
                color: #f8fafc;
                border: none;
                font-size: 9.5pt;
                padding: 2px 4px;
            }}
            QPushButton#btnPlus {{
                background-color: #0f172a;
                color: #38bdf8;
                font-size: 11pt;
                font-weight: bold;
                border: 1px solid #1e293b;
                border-radius: 4px;
            }}
            QPushButton#btnPlus:hover {{
                background-color: #1a253c;
                color: #ffffff;
            }}
            QPushButton#btnSend {{
                background-color: #2563eb;
                color: #ffffff;
                font-size: 9pt;
                font-weight: 600;
                border: none;
                border-radius: 4px;
                padding: 4px 12px;
            }}
            QPushButton#btnSend:hover {{
                background-color: #1d4ed8;
            }}
            QLabel#footerHint {{
                color: #475569;
                font-size: 7.5pt;
            }}
            QCheckBox {{
                color: #94a3b8;
                font-size: 8pt;
            }}
            QLabel#heroTag {{
                color: #38bdf8;
                font-size: 7.5pt;
                font-weight: 700;
                letter-spacing: 0.6px;
            }}
            QLabel#heroTitle {{
                color: #f8fafc;
                font-size: 14pt;
                font-weight: 700;
            }}
            QLabel#heroSub {{
                color: #64748b;
                font-size: 8pt;
            }}
            QLabel#dashboardStatusChip {{
                background-color: #0c1220;
                border: 1px solid #1e293b;
                color: #38bdf8;
                font-size: 8pt;
                font-weight: 600;
                border-radius: 10px;
                padding: 3px 10px;
            }}
            QFrame#dashCard {{
                background-color: #0c1220;
                border: 1px solid #1a2438;
                border-radius: 6px;
            }}
            QLabel#cardTitle {{
                color: #f8fafc;
                font-size: 9.5pt;
                font-weight: 700;
            }}
            QLabel#cardSub {{
                color: #64748b;
                font-size: 7.5pt;
            }}
            QLabel#cardDetail {{
                color: #94a3b8;
                font-size: 8pt;
            }}
            QPushButton#btnCardAction {{
                background-color: #1e293b;
                border: 1px solid #334155;
                color: #f8fafc;
                font-size: 8pt;
                font-weight: 600;
                border-radius: 4px;
                padding: 4px 8px;
            }}
            QPushButton#btnCardAction:hover {{
                background-color: #2563eb;
                border-color: #3b82f6;
            }}
            QPushButton#btnCardActionTrans {{
                background-color: #1e293b;
                border: 1px solid #6d28d9;
                color: #c084fc;
                font-size: 8pt;
                font-weight: 600;
                border-radius: 4px;
                padding: 4px 8px;
            }}
            QPushButton#btnCardActionTrans:hover {{
                background-color: #7c3aed;
                color: #ffffff;
            }}
            QFrame#quickFrame, QFrame#actFrame {{
                background-color: #0c1220;
                border: 1px solid #1a2438;
                border-radius: 6px;
            }}
            QLabel#actText {{
                color: #94a3b8;
                font-size: 8.5pt;
            }}
            QScrollBar:vertical {{
                background: #080c16;
                width: 6px;
                margin: 0px;
                border: none;
                border-radius: 3px;
            }}
            QScrollBar::handle:vertical {{
                background: #1e293b;
                min-height: 20px;
                border-radius: 3px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: #3b82f6;
            }}
            QScrollBar:horizontal {{
                background: #080c16;
                height: 6px;
                margin: 0px;
                border: none;
                border-radius: 3px;
            }}
            QScrollBar::handle:horizontal {{
                background: #1e293b;
                min-width: 20px;
                border-radius: 3px;
            }}
            QScrollBar::handle:horizontal:hover {{
                background: #3b82f6;
            }}
            QScrollBar::add-line, QScrollBar::sub-line {{
                width: 0px;
                height: 0px;
                border: none;
            }}
            QMenu {{
                background-color: #0c1220;
                color: #cbd5e1;
                border: 1px solid #1e293b;
                border-radius: 5px;
                padding: 4px;
            }}
            QMenu::item {{
                padding: 4px 14px;
                border-radius: 3px;
                font-size: 8.5pt;
            }}
            QMenu::item:selected {{
                background-color: #1e293b;
                color: #38bdf8;
            }}
        """)
def _poll_task(self) -> None:
        """Task-Status abfragen und UI aktualisieren.

        Wird vom QTimer alle 2 Sekunden aufgerufen.
        Zeigt auch Auto-Pilot-Task-Ergebnisse an.
        """
        if self._active_task_id is None:
            return

        task = self._task_manager.get_task(self._active_task_id)
        if task is None:
            # Task ist fertig oder wurde gelöscht
            self._active_task_id = None
            self.progress_bar.setVisible(False)
            self.status_label.setText("Lokal bereit")
            # Auto-Pilot-Ergebnis im Transcript anzeigen, wenn vorhanden
            if hasattr(self, "_auto_pilot_task_id") and self._auto_pilot_task_id:
                self._show_auto_pilot_result()
                self._auto_pilot_task_id = None
            return

        # Fortschritt anzeigen
        self.progress_bar.setValue(task.progress)
        self.progress_bar.setVisible(True)

        if task.status == TaskStatus.RUNNING:
            self.status_label.setText(
                f"Task läuft · {task.progress}% · {task.name}"
            )
        elif task.status == TaskStatus.COMPLETED:
            self.progress_bar.setVisible(False)
            self.status_label.setText(f"Task abgeschlossen: {task.result}")
            self._active_task_id = None
            # Auto-Pilot-Ergebnis im Transcript anzeigen
            if hasattr(self, "_auto_pilot_task_id") and self._auto_pilot_task_id:
                self._show_auto_pilot_result()
                self._auto_pilot_task_id = None
        elif task.status == TaskStatus.FAILED:
            self.progress_bar.setVisible(False)
            self.status_label.setText(f"Task fehlgeschlagen: {task.error}")
            self._active_task_id = None