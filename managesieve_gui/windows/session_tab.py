"""Per-server session tab widget encapsulating connection, script list, editor, and log."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Optional

from PySide6.QtCore import QByteArray, QSettings, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ..client import ManageSieveClient, ManageSieveError, ScriptInfo
from ..profiles import ConnectionProfile
from ..templates import TEMPLATES
from ..ui.editor import EditorContainer
from ..worker import run_async
from .dialogs import CapabilitiesDialog, DiffDialog
from .rule_builder import RuleBuilderDialog


class ServerSessionTab(QWidget):
    """A self-contained ManageSieve connection tab."""

    state_changed = Signal()
    status_message = Signal(str)

    def __init__(self, profile: ConnectionProfile, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.profile = profile
        self.client = ManageSieveClient()
        self.scripts: list[ScriptInfo] = []
        self.current_script: Optional[str] = None
        self.server_content: str = ""
        self.busy: bool = False
        self._suppress_selection: bool = False

        self._keepalive_timer = QTimer(self)
        self._keepalive_timer.setInterval(120_000)
        self._keepalive_timer.timeout.connect(self._on_keepalive_tick)

        self._build_ui()
        self._restore_splitters()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        self._h_splitter = QSplitter(Qt.Orientation.Horizontal, self)

        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(4, 4, 4, 4)
        left_layout.addWidget(QLabel("Server Scripts"))

        self.script_list = QListWidget()
        self.script_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.script_list.currentItemChanged.connect(self._on_script_selected)
        left_layout.addWidget(self.script_list, 1)

        self._v_splitter = QSplitter(Qt.Orientation.Vertical)
        self.editor_container = EditorContainer()
        self.editor = self.editor_container.editor
        self.editor.setEnabled(False)
        self.editor.document().modificationChanged.connect(lambda _m: self.state_changed.emit())
        self.editor.cursorPositionChanged.connect(lambda: self.state_changed.emit())

        self.output_log = QPlainTextEdit()
        self.output_log.setReadOnly(True)
        self.output_log.setMaximumBlockCount(500)
        self.output_log.setPlaceholderText("Server messages and syntax check output appear here.")

        self._v_splitter.addWidget(self.editor_container)
        self._v_splitter.addWidget(self.output_log)
        self._v_splitter.setStretchFactor(0, 4)
        self._v_splitter.setStretchFactor(1, 1)

        self._h_splitter.addWidget(left_panel)
        self._h_splitter.addWidget(self._v_splitter)
        self._h_splitter.setStretchFactor(0, 1)
        self._h_splitter.setStretchFactor(1, 3)

        root.addWidget(self._h_splitter)

    def _restore_splitters(self) -> None:
        settings = QSettings()
        h_state = settings.value("window/h_splitter")
        if isinstance(h_state, QByteArray):
            self._h_splitter.restoreState(h_state)
        v_state = settings.value("window/v_splitter")
        if isinstance(v_state, QByteArray):
            self._v_splitter.restoreState(v_state)

    def save_splitters(self) -> None:
        settings = QSettings()
        settings.setValue("window/h_splitter", self._h_splitter.saveState())
        settings.setValue("window/v_splitter", self._v_splitter.saveState())

    # ------------------------------------------------------------------
    # Status & diagnostics
    # ------------------------------------------------------------------

    @property
    def is_connected(self) -> bool:
        return self.client.connected and self.client.authenticated

    def tab_title(self) -> str:
        mod = "*" if self.current_script and self.editor.document().isModified() else ""
        return f"{self.profile.name}{mod}"

    def connection_summary(self) -> str:
        if self.is_connected:
            return f"Connected: {self.profile.username}@{self.profile.host}:{self.profile.port}"
        return f"Disconnected ({self.profile.host})"

    def log(self, message: str) -> None:
        self.output_log.appendPlainText(message)

    def _set_busy(self, busy: bool, msg: str = "") -> None:
        self.busy = busy
        self.status_message.emit(msg)
        self.script_list.setEnabled(not busy and self.is_connected)
        self.editor.setEnabled(not busy and self.is_connected and self.current_script is not None)
        self.state_changed.emit()

    @staticmethod
    def extract_diagnostic_lines(message: str) -> tuple[list[int], list[int]]:
        errors: list[int] = []
        warnings: list[int] = []
        for raw_line in message.splitlines():
            match = re.search(r"\bline\s+(\d+)\b", raw_line, re.IGNORECASE)
            if not match:
                continue
            ln = int(match.group(1))
            if "warning" in raw_line.lower():
                if ln not in warnings:
                    warnings.append(ln)
            else:
                if ln not in errors:
                    errors.append(ln)
        return errors, warnings

    def _apply_diagnostics(self, message: str) -> None:
        if not self.editor.isEnabled():
            return
        errors, warnings = self.extract_diagnostic_lines(message)
        if errors or warnings:
            jump_to = errors[0] if errors else warnings[0]
            self.editor.highlight_diagnostic_lines(errors, warnings, jump_to=jump_to)

    def _handle_error(self, exc: Exception) -> None:
        self._set_busy(False)
        msg = str(exc)
        self.log(f"Error: {msg}")
        self._apply_diagnostics(msg)
        if isinstance(exc, ManageSieveError) and exc.status == "BYE":
            self._reset_disconnected()
        QMessageBox.critical(self, f"ManageSieve Error ({self.profile.name})", msg)

    def _reset_disconnected(self) -> None:
        self._keepalive_timer.stop()
        self.client.close()
        self.scripts.clear()
        self.current_script = None
        self.server_content = ""
        self._suppress_selection = True
        self.script_list.clear()
        self._suppress_selection = False
        self.editor.clear()
        self.editor.document().setModified(False)
        self.editor.setEnabled(False)
        self.script_list.setEnabled(False)
        self.state_changed.emit()

    # ------------------------------------------------------------------
    # Connection & Keep-Alive
    # ------------------------------------------------------------------

    def connect_and_load(self, password: str) -> None:
        self._set_busy(True, f"Connecting to {self.profile.host}:{self.profile.port}...")

        def task() -> list[ScriptInfo]:
            self.client.connect(
                host=self.profile.host,
                port=self.profile.port,
                tls_mode=self.profile.tls_mode,
                verify_tls=self.profile.verify_tls,
                client_cert=self.profile.client_cert or None,
            )
            self.client.authenticate(
                self.profile.username,
                password,
                method=self.profile.auth_method,
            )
            return self.client.list_scripts()

        def done(scripts: list[ScriptInfo]) -> None:
            self.log(
                f"Connected to {self.profile.host}:{self.profile.port} "
                f"({self.client.capabilities.implementation or 'ManageSieve'})"
            )
            self._keepalive_timer.start()
            self._apply_script_list(scripts)
            self._set_busy(False)

        run_async(task, done, self._handle_error, self)

    def disconnect_session(self) -> None:
        self._keepalive_timer.stop()
        self.client.logout()
        self._reset_disconnected()
        self.log("Disconnected.")

    def _on_keepalive_tick(self) -> None:
        if self.busy or not self.is_connected:
            return
        run_async(
            self.client.noop,
            lambda _res: None,
            self._on_keepalive_error,
            self,
        )

    def _on_keepalive_error(self, exc: Exception) -> None:
        self.log(f"Keep-alive failed: {exc}")
        if isinstance(exc, ManageSieveError) and exc.status == "BYE":
            self._reset_disconnected()

    # ------------------------------------------------------------------
    # Unsaved changes & quota
    # ------------------------------------------------------------------

    def confirm_discard_changes(self) -> bool:
        if self.current_script is None or not self.editor.document().isModified():
            return True
        reply = QMessageBox.question(
            self,
            "Unsaved Changes",
            f"Script '{self.current_script}' in '{self.profile.name}' has unsaved changes. Save before continuing?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if reply == QMessageBox.StandardButton.Cancel:
            return False
        if reply == QMessageBox.StandardButton.Save:
            return self._save_current_sync()
        return True

    def _put_with_quota_check(self, name: str, content: str) -> Optional[str]:
        size_bytes = len(content.encode("utf-8"))
        if not self.client.have_space(name, size_bytes):
            raise ManageSieveError(
                f"Server reports insufficient quota space for '{name}' ({size_bytes} bytes).",
                code="QUOTA",
            )
        return self.client.put_script(name, content)

    def _save_current_sync(self) -> bool:
        if self.current_script is None:
            return True
        content = self.editor.toPlainText()
        try:
            warning = self._put_with_quota_check(self.current_script, content)
        except Exception as exc:
            QMessageBox.critical(self, "Save Failed", str(exc))
            return False
        self.server_content = content
        self.editor.document().setModified(False)
        self.log(f"Saved '{self.current_script}'." + (f" Warning: {warning}" if warning else ""))
        return True

    # ------------------------------------------------------------------
    # Script operations
    # ------------------------------------------------------------------

    def refresh_scripts(self) -> None:
        if not self.is_connected or self.busy:
            return
        current_name = self.current_script
        self._set_busy(True, "Refreshing script list...")

        def task() -> tuple[list[ScriptInfo], Optional[str]]:
            scripts = self.client.list_scripts()
            refreshed_content: Optional[str] = None
            if current_name and any(s.name == current_name for s in scripts):
                refreshed_content = self.client.get_script(current_name)
            return scripts, refreshed_content

        def done(result: tuple[list[ScriptInfo], Optional[str]]) -> None:
            scripts, refreshed_content = result
            self._apply_script_list(scripts, preserve_selection=current_name)
            if current_name and refreshed_content is not None and self.current_script == current_name:
                if not self.editor.document().isModified():
                    if refreshed_content != self.editor.toPlainText():
                        self.editor.setPlainText(refreshed_content)
                        self.editor.document().setModified(False)
                        self.log(f"Reloaded '{current_name}' from server.")
                    self.server_content = refreshed_content
                elif refreshed_content != self.server_content:
                    self.server_content = refreshed_content
                    self.log(
                        f"Notice: '{current_name}' changed on server while local edits exist "
                        "(use Reload Script or Compare with Server)."
                    )
            self._set_busy(False)

        run_async(task, done, self._handle_error, self)

    def _apply_script_list(
        self,
        scripts: list[ScriptInfo],
        preserve_selection: Optional[str] = None,
    ) -> None:
        self.scripts = scripts
        self._suppress_selection = True
        self.script_list.clear()

        target_row = -1
        active_row = -1
        for idx, s in enumerate(scripts):
            label = f"{s.name} [active]" if s.active else s.name
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, s.name)
            if s.active:
                font = item.font()
                font.setBold(True)
                item.setFont(font)
                active_row = idx
            self.script_list.addItem(item)
            if preserve_selection and s.name == preserve_selection:
                target_row = idx

        if target_row < 0:
            target_row = active_row if active_row >= 0 else (0 if scripts else -1)

        self._suppress_selection = False
        if target_row >= 0:
            self.script_list.setCurrentRow(target_row)
        else:
            self.current_script = None
            self.server_content = ""
            self.editor.clear()
            self.editor.document().setModified(False)
            self.state_changed.emit()

    def _on_script_selected(
        self,
        current: Optional[QListWidgetItem],
        previous: Optional[QListWidgetItem],
    ) -> None:
        if self._suppress_selection or current is None:
            return
        name = str(current.data(Qt.ItemDataRole.UserRole))
        if name == self.current_script:
            return
        if not self.confirm_discard_changes():
            self._suppress_selection = True
            self.script_list.setCurrentItem(previous)
            self._suppress_selection = False
            return
        self._load_script(name)

    def _load_script(self, name: str) -> None:
        self._set_busy(True, f"Loading '{name}'...")
        run_async(
            lambda: self.client.get_script(name),
            lambda content: self._on_script_loaded(name, content),
            self._handle_error,
            self,
        )

    def _on_script_loaded(self, name: str, content: str) -> None:
        self.current_script = name
        self.server_content = content
        self.editor.setPlainText(content)
        self.editor.document().setModified(False)
        self._set_busy(False)

    def new_script(self) -> None:
        if not self.is_connected or self.busy:
            return
        name, ok = QInputDialog.getText(self, "New Script", "Script name:")
        name = name.strip()
        if not ok or not name:
            return
        if any(s.name == name for s in self.scripts):
            QMessageBox.warning(self, "Duplicate Name", f"Script '{name}' already exists.")
            return
        if not self.confirm_discard_changes():
            return

        initial_content = TEMPLATES["Empty Script"]
        self._set_busy(True, f"Creating '{name}'...")

        def task() -> list[ScriptInfo]:
            self._put_with_quota_check(name, initial_content)
            return self.client.list_scripts()

        def done(scripts: list[ScriptInfo]) -> None:
            self.current_script = None
            self._apply_script_list(scripts, preserve_selection=name)
            self._load_script(name)
            self.log(f"Created script '{name}'.")

        run_async(task, done, self._handle_error, self)

    def save_script(self) -> None:
        if self.current_script is None or self.busy:
            return
        name = self.current_script
        content = self.editor.toPlainText()
        self._set_busy(True, f"Saving '{name}'...")

        def done(warning: Optional[str]) -> None:
            self.server_content = content
            self.editor.document().setModified(False)
            msg = f"Saved '{name}'."
            if warning:
                msg += f" Server notice: {warning}"
            self.log(msg)
            self._set_busy(False)

        run_async(
            lambda: self._put_with_quota_check(name, content),
            done,
            self._handle_error,
            self,
        )

    def reload_script(self) -> None:
        if self.current_script is None or self.busy:
            return
        if not self.confirm_discard_changes():
            return
        self._load_script(self.current_script)

    def check_syntax(self) -> None:
        if self.current_script is None or self.busy:
            return
        content = self.editor.toPlainText()
        self._set_busy(True, "Checking script syntax on server...")

        def done(warning: Optional[str]) -> None:
            self.editor.clear_error_line()
            if warning:
                self._apply_diagnostics(warning)
                self.log(f"Syntax OK (with notice): {warning}")
            else:
                self.log("Syntax check passed: no errors.")
            self._set_busy(False)

        run_async(
            lambda: self.client.check_script(content),
            done,
            self._handle_error,
            self,
        )

    def set_active(self) -> None:
        if self.current_script is None or self.busy:
            return
        name = self.current_script
        self._set_busy(True, f"Activating '{name}'...")

        def task() -> list[ScriptInfo]:
            self.client.set_active(name)
            return self.client.list_scripts()

        def done(scripts: list[ScriptInfo]) -> None:
            self._apply_script_list(scripts, preserve_selection=name)
            self.log(f"Activated '{name}'.")
            self._set_busy(False)

        run_async(task, done, self._handle_error, self)

    def deactivate_all(self) -> None:
        if not self.is_connected or self.busy:
            return
        self._set_busy(True, "Deactivating all scripts...")

        def task() -> list[ScriptInfo]:
            self.client.set_active("")
            return self.client.list_scripts()

        def done(scripts: list[ScriptInfo]) -> None:
            self._apply_script_list(scripts, preserve_selection=self.current_script)
            self.log("Deactivated all scripts.")
            self._set_busy(False)

        run_async(task, done, self._handle_error, self)

    def rename_script(self) -> None:
        if self.current_script is None or self.busy:
            return
        old_name = self.current_script
        new_name, ok = QInputDialog.getText(self, "Rename Script", "New name:", text=old_name)
        new_name = new_name.strip()
        if not ok or not new_name or new_name == old_name:
            return
        if not self.confirm_discard_changes():
            return

        self._set_busy(True, f"Renaming '{old_name}' to '{new_name}'...")

        def task() -> list[ScriptInfo]:
            self.client.rename_script(old_name, new_name)
            return self.client.list_scripts()

        def done(scripts: list[ScriptInfo]) -> None:
            self.current_script = new_name
            self._apply_script_list(scripts, preserve_selection=new_name)
            self.log(f"Renamed '{old_name}' to '{new_name}'.")
            self._set_busy(False)

        run_async(task, done, self._handle_error, self)

    def delete_script(self) -> None:
        if self.current_script is None or self.busy:
            return
        name = self.current_script
        reply = QMessageBox.question(
            self,
            "Delete Script",
            f"Permanently delete script '{name}' from '{self.profile.name}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self._set_busy(True, f"Deleting '{name}'...")

        def task() -> list[ScriptInfo]:
            self.client.delete_script(name)
            return self.client.list_scripts()

        def done(scripts: list[ScriptInfo]) -> None:
            self.current_script = None
            self.server_content = ""
            self.editor.clear()
            self.editor.document().setModified(False)
            self._apply_script_list(scripts)
            self.log(f"Deleted '{name}'.")
            self._set_busy(False)

        run_async(task, done, self._handle_error, self)

    def import_file(self) -> None:
        if not self.editor.isEnabled():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Import Sieve Script", "", "Sieve Scripts (*.sieve *.siv);;All Files (*)"
        )
        if not path:
            return
        content = Path(path).read_text(encoding="utf-8", errors="replace")
        self.editor.setPlainText(content)
        self.editor.document().setModified(True)

    def export_file(self) -> None:
        if self.current_script is None:
            return
        default_name = f"{self.current_script}.sieve"
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Sieve Script", default_name, "Sieve Scripts (*.sieve);;All Files (*)"
        )
        if not path:
            return
        Path(path).write_text(self.editor.toPlainText(), encoding="utf-8")

    def compare_with_server(self) -> None:
        if self.current_script is None:
            return
        dlg = DiffDialog(
            self.current_script,
            self.server_content,
            self.editor.toPlainText(),
            self,
        )
        dlg.exec()

    def open_rule_builder(self) -> None:
        if not self.editor.isEnabled():
            return
        dlg = RuleBuilderDialog(self)
        if dlg.exec() != RuleBuilderDialog.DialogCode.Accepted:
            return
        code = dlg.generated_code
        reqs = dlg.generated_requires
        if reqs:
            current_text = self.editor.toPlainText()
            missing = [r for r in reqs if f'"{r}"' not in current_text]
            if missing:
                req_str = ", ".join(f'"{r}"' for r in missing)
                code = f"require [{req_str}];\n\n{code}"
        self.editor.insertPlainText(code)

    def show_capabilities(self) -> None:
        if not self.is_connected:
            return
        CapabilitiesDialog(self.client.capabilities, self).exec()
