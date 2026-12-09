"""Main application window with tab-based multi-server ManageSieve sessions."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QByteArray, QSettings, Qt
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QStyle,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from .. import __app_name__, __version__
from ..profiles import ProfileStore
from ..templates import TEMPLATES
from .dialogs import ConnectDialog
from .session_tab import ServerSessionTab


class MainWindow(QMainWindow):
    """Native Qt main window supporting multiple concurrent ManageSieve server tabs."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(__app_name__)
        self.resize(1040, 680)

        self._store = ProfileStore()
        self._session_passwords: dict[str, str] = {}

        self._build_ui()
        self._build_actions()
        self._build_menus_and_toolbar()
        self._restore_geometry()
        self._update_ui_state()

    def _build_ui(self) -> None:
        self._stack = QStackedWidget(self)

        # Empty state when no server tabs are open
        empty_page = QWidget()
        empty_layout = QVBoxLayout(empty_page)
        empty_layout.addStretch(1)
        hint = QLabel("No active server connections.")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(hint)
        connect_btn = QPushButton("Connect to Server...")
        connect_btn.clicked.connect(self._on_connect)
        empty_layout.addWidget(connect_btn, 0, Qt.AlignmentFlag.AlignCenter)
        empty_layout.addStretch(1)

        self._tabs = QTabWidget()
        self._tabs.setTabsClosable(True)
        self._tabs.setMovable(True)
        self._tabs.setDocumentMode(True)
        self._tabs.currentChanged.connect(lambda _idx: self._update_ui_state())
        self._tabs.tabCloseRequested.connect(self._on_close_tab)

        self._stack.addWidget(empty_page)
        self._stack.addWidget(self._tabs)
        self.setCentralWidget(self._stack)

        # Status bar
        self._conn_label = QLabel("Disconnected")
        self._cursor_label = QLabel("")
        self._mod_label = QLabel("")
        self.statusBar().addWidget(self._conn_label, 1)
        self.statusBar().addPermanentWidget(self._mod_label)
        self.statusBar().addPermanentWidget(self._cursor_label)

    def _icon(self, sp: QStyle.StandardPixmap):
        return self.style().standardIcon(sp)

    def _build_actions(self) -> None:
        self._act_connect = QAction(self._icon(QStyle.StandardPixmap.SP_DriveNetIcon), "Connect...", self)
        self._act_connect.setShortcut(QKeySequence("Ctrl+Shift+C"))
        self._act_connect.triggered.connect(self._on_connect)

        self._act_close_tab = QAction("Close Tab", self)
        self._act_close_tab.setShortcut(QKeySequence.StandardKey.Close)
        self._act_close_tab.triggered.connect(self._on_close_current_tab)

        self._act_refresh = QAction(self._icon(QStyle.StandardPixmap.SP_BrowserReload), "Refresh", self)
        self._act_refresh.setShortcut(QKeySequence("Ctrl+R"))
        self._act_refresh.triggered.connect(lambda: self._call_session("refresh_scripts"))

        self._act_new = QAction(self._icon(QStyle.StandardPixmap.SP_FileIcon), "New Script...", self)
        self._act_new.setShortcut(QKeySequence.StandardKey.New)
        self._act_new.triggered.connect(lambda: self._call_session("new_script"))

        self._act_save = QAction(self._icon(QStyle.StandardPixmap.SP_DialogSaveButton), "Save to Server", self)
        self._act_save.setShortcut(QKeySequence.StandardKey.Save)
        self._act_save.triggered.connect(lambda: self._call_session("save_script"))

        self._act_reload_script = QAction("Reload Script", self)
        self._act_reload_script.setShortcut(QKeySequence("F5"))
        self._act_reload_script.triggered.connect(lambda: self._call_session("reload_script"))

        self._act_import = QAction("Import from File...", self)
        self._act_import.triggered.connect(lambda: self._call_session("import_file"))

        self._act_export = QAction("Export to File...", self)
        self._act_export.triggered.connect(lambda: self._call_session("export_file"))

        self._act_quit = QAction("Quit", self)
        self._act_quit.setShortcut(QKeySequence.StandardKey.Quit)
        self._act_quit.triggered.connect(self.close)

        self._act_undo = QAction("Undo", self)
        self._act_undo.setShortcut(QKeySequence.StandardKey.Undo)
        self._act_undo.triggered.connect(lambda: self._call_editor("undo"))

        self._act_redo = QAction("Redo", self)
        self._act_redo.setShortcut(QKeySequence.StandardKey.Redo)
        self._act_redo.triggered.connect(lambda: self._call_editor("redo"))

        self._act_cut = QAction("Cut", self)
        self._act_cut.setShortcut(QKeySequence.StandardKey.Cut)
        self._act_cut.triggered.connect(lambda: self._call_editor("cut"))

        self._act_copy = QAction("Copy", self)
        self._act_copy.setShortcut(QKeySequence.StandardKey.Copy)
        self._act_copy.triggered.connect(lambda: self._call_editor("copy"))

        self._act_paste = QAction("Paste", self)
        self._act_paste.setShortcut(QKeySequence.StandardKey.Paste)
        self._act_paste.triggered.connect(lambda: self._call_editor("paste"))

        self._act_find = QAction("Find / Replace...", self)
        self._act_find.setShortcut(QKeySequence.StandardKey.Find)
        self._act_find.triggered.connect(self._on_open_find)

        self._act_toggle_comment = QAction("Toggle Comment", self)
        self._act_toggle_comment.setShortcut(QKeySequence("Ctrl+/"))
        self._act_toggle_comment.triggered.connect(lambda: self._call_editor("toggle_comment"))

        self._act_rule_builder = QAction("Rule Builder...", self)
        self._act_rule_builder.setShortcut(QKeySequence("Ctrl+B"))
        self._act_rule_builder.triggered.connect(lambda: self._call_session("open_rule_builder"))

        self._act_check = QAction(self._icon(QStyle.StandardPixmap.SP_DialogApplyButton), "Check Syntax", self)
        self._act_check.setShortcut(QKeySequence("Ctrl+K"))
        self._act_check.triggered.connect(lambda: self._call_session("check_syntax"))

        self._act_diff = QAction("Compare with Server...", self)
        self._act_diff.setShortcut(QKeySequence("Ctrl+D"))
        self._act_diff.triggered.connect(lambda: self._call_session("compare_with_server"))

        self._act_activate = QAction(self._icon(QStyle.StandardPixmap.SP_ArrowForward), "Set Active", self)
        self._act_activate.triggered.connect(lambda: self._call_session("set_active"))

        self._act_deactivate = QAction("Deactivate All", self)
        self._act_deactivate.triggered.connect(lambda: self._call_session("deactivate_all"))

        self._act_rename = QAction("Rename...", self)
        self._act_rename.triggered.connect(lambda: self._call_session("rename_script"))

        self._act_delete = QAction(self._icon(QStyle.StandardPixmap.SP_TrashIcon), "Delete", self)
        self._act_delete.setShortcut(QKeySequence.StandardKey.Delete)
        self._act_delete.triggered.connect(lambda: self._call_session("delete_script"))

        self._act_capabilities = QAction("Server Capabilities...", self)
        self._act_capabilities.triggered.connect(lambda: self._call_session("show_capabilities"))

        self._act_about = QAction("About", self)
        self._act_about.triggered.connect(self._on_about)

    def _build_menus_and_toolbar(self) -> None:
        menubar = self.menuBar()

        file_menu = menubar.addMenu("&File")
        file_menu.addAction(self._act_connect)
        file_menu.addAction(self._act_close_tab)
        file_menu.addSeparator()
        file_menu.addAction(self._act_new)
        file_menu.addAction(self._act_save)
        file_menu.addAction(self._act_reload_script)
        file_menu.addSeparator()
        file_menu.addAction(self._act_import)
        file_menu.addAction(self._act_export)
        file_menu.addSeparator()
        file_menu.addAction(self._act_quit)

        edit_menu = menubar.addMenu("&Edit")
        edit_menu.addAction(self._act_undo)
        edit_menu.addAction(self._act_redo)
        edit_menu.addSeparator()
        edit_menu.addAction(self._act_cut)
        edit_menu.addAction(self._act_copy)
        edit_menu.addAction(self._act_paste)
        edit_menu.addSeparator()
        edit_menu.addAction(self._act_find)
        edit_menu.addAction(self._act_toggle_comment)
        edit_menu.addSeparator()
        edit_menu.addAction(self._act_rule_builder)

        tpl_menu = edit_menu.addMenu("Insert Template")
        for title, body in TEMPLATES.items():
            act = tpl_menu.addAction(title)
            act.triggered.connect(lambda _checked=False, b=body: self._insert_template(b))

        script_menu = menubar.addMenu("&Script")
        script_menu.addAction(self._act_check)
        script_menu.addAction(self._act_diff)
        script_menu.addSeparator()
        script_menu.addAction(self._act_activate)
        script_menu.addAction(self._act_deactivate)
        script_menu.addSeparator()
        script_menu.addAction(self._act_rename)
        script_menu.addAction(self._act_delete)

        server_menu = menubar.addMenu("S&erver")
        server_menu.addAction(self._act_refresh)
        server_menu.addAction(self._act_capabilities)

        help_menu = menubar.addMenu("&Help")
        help_menu.addAction(self._act_about)

        toolbar = QToolBar("Main Toolbar", self)
        toolbar.setObjectName("MainToolbar")
        toolbar.setMovable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        toolbar.addAction(self._act_connect)
        toolbar.addAction(self._act_refresh)
        toolbar.addSeparator()
        toolbar.addAction(self._act_new)
        toolbar.addAction(self._act_save)
        toolbar.addAction(self._act_check)
        toolbar.addSeparator()
        toolbar.addAction(self._act_activate)
        toolbar.addAction(self._act_delete)
        self.addToolBar(toolbar)

    # ------------------------------------------------------------------
    # Tab & session management
    # ------------------------------------------------------------------

    def _current_session(self) -> Optional[ServerSessionTab]:
        widget = self._tabs.currentWidget()
        return widget if isinstance(widget, ServerSessionTab) else None

    def _call_session(self, method_name: str) -> None:
        session = self._current_session()
        if session is not None:
            getattr(session, method_name)()

    def _call_editor(self, method_name: str) -> None:
        session = self._current_session()
        if session is not None and session.editor.isEnabled():
            getattr(session.editor, method_name)()

    def _on_open_find(self) -> None:
        session = self._current_session()
        if session is not None and session.editor.isEnabled():
            session.editor_container.find_bar.open_find()

    def _insert_template(self, body: str) -> None:
        session = self._current_session()
        if session is not None and session.editor.isEnabled():
            session.editor.insertPlainText(body)

    def _on_connect(self) -> None:
        dlg = ConnectDialog(self._store, self._session_passwords, self)
        if dlg.exec() != ConnectDialog.DialogCode.Accepted:
            return
        profile = dlg.selected_profile
        password = dlg.entered_password
        if profile is None:
            return

        session = ServerSessionTab(profile, self)
        session.state_changed.connect(self._update_ui_state)
        session.status_message.connect(self._on_session_status)
        session.script_list.customContextMenuRequested.connect(
            lambda pos, s=session: self._on_script_context_menu(s, pos)
        )

        idx = self._tabs.addTab(session, session.tab_title())
        self._tabs.setTabToolTip(idx, f"{profile.username}@{profile.host}:{profile.port}")
        self._tabs.setCurrentIndex(idx)
        self._stack.setCurrentIndex(1)
        self._update_ui_state()

        session.connect_and_load(password)

    def _on_close_current_tab(self) -> None:
        idx = self._tabs.currentIndex()
        if idx >= 0:
            self._on_close_tab(idx)

    def _on_close_tab(self, index: int) -> bool:
        widget = self._tabs.widget(index)
        if not isinstance(widget, ServerSessionTab):
            return True
        if not widget.confirm_discard_changes():
            return False
        widget.save_splitters()
        widget.disconnect_session()
        self._tabs.removeTab(index)
        widget.deleteLater()
        if self._tabs.count() == 0:
            self._stack.setCurrentIndex(0)
        self._update_ui_state()
        return True

    def _on_session_status(self, msg: str) -> None:
        if msg:
            self.statusBar().showMessage(msg)
        else:
            self.statusBar().clearMessage()

    def _on_script_context_menu(self, session: ServerSessionTab, pos) -> None:
        if not session.is_connected or session.script_list.itemAt(pos) is None:
            return
        menu = QMenu(self)
        menu.addAction(self._act_activate)
        menu.addAction(self._act_reload_script)
        menu.addSeparator()
        menu.addAction(self._act_rename)
        menu.addAction(self._act_delete)
        menu.exec(session.script_list.mapToGlobal(pos))

    def _update_ui_state(self) -> None:
        # Refresh all tab titles
        for i in range(self._tabs.count()):
            w = self._tabs.widget(i)
            if isinstance(w, ServerSessionTab):
                self._tabs.setTabText(i, w.tab_title())

        session = self._current_session()
        has_tab = session is not None
        connected = bool(session and session.is_connected)
        has_script = bool(session and connected and session.current_script is not None)
        idle = not (session and session.busy)

        self._act_connect.setEnabled(True)
        self._act_close_tab.setEnabled(has_tab)
        self._act_refresh.setEnabled(idle and connected)
        self._act_new.setEnabled(idle and connected)
        self._act_capabilities.setEnabled(idle and connected)
        self._act_deactivate.setEnabled(idle and connected)

        self._act_save.setEnabled(idle and has_script)
        self._act_reload_script.setEnabled(idle and has_script)
        self._act_check.setEnabled(idle and has_script)
        self._act_diff.setEnabled(has_script)
        self._act_toggle_comment.setEnabled(has_script)
        self._act_rule_builder.setEnabled(has_script)
        self._act_activate.setEnabled(idle and has_script)
        self._act_rename.setEnabled(idle and has_script)
        self._act_delete.setEnabled(idle and has_script)
        self._act_export.setEnabled(has_script)
        self._act_import.setEnabled(idle and has_script)
        self._act_find.setEnabled(has_script)

        for act in (self._act_undo, self._act_redo, self._act_cut, self._act_copy, self._act_paste):
            act.setEnabled(has_script)

        if session is None:
            self._conn_label.setText("Disconnected")
            self._mod_label.setText("")
            self._cursor_label.setText("")
            self.setWindowTitle(__app_name__)
            return

        self._conn_label.setText(session.connection_summary())
        if session.current_script is not None:
            mod = session.editor.document().isModified()
            self._mod_label.setText("Modified" if mod else "")
            cursor = session.editor.textCursor()
            self._cursor_label.setText(f"Ln {cursor.blockNumber() + 1}, Col {cursor.positionInBlock() + 1}")
            self.setWindowTitle(
                f"{__app_name__} - {session.profile.name} - {session.current_script}{'*' if mod else ''}"
            )
        else:
            self._mod_label.setText("")
            self._cursor_label.setText("")
            self.setWindowTitle(f"{__app_name__} - {session.profile.name}")

    def _on_about(self) -> None:
        QMessageBox.about(
            self,
            f"About {__app_name__}",
            f"<b>{__app_name__}</b> v{__version__}<br><br>"
            "Lightweight native Qt client for ManageSieve.<br>"
            'Source: <a href="https://github.com/johannjdk/ManageSieve-GUI">'
            "github.com/johannjdk/ManageSieve-GUI</a>",
        )

    # ------------------------------------------------------------------
    # Window lifecycle & settings
    # ------------------------------------------------------------------

    def _restore_geometry(self) -> None:
        settings = QSettings()
        geom = settings.value("window/geometry")
        if isinstance(geom, QByteArray):
            self.restoreGeometry(geom)

    def closeEvent(self, event: QCloseEvent) -> None:
        for i in range(self._tabs.count() - 1, -1, -1):
            if not self._on_close_tab(i):
                event.ignore()
                return
        settings = QSettings()
        settings.setValue("window/geometry", self.saveGeometry())
        super().closeEvent(event)
