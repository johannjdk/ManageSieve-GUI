"""Native Qt dialogs for ManageSieve connection profiles and server capabilities."""

from __future__ import annotations

import difflib
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import secrets
from ..client import AuthMethod, ServerCapabilities, TlsMode
from ..profiles import ConnectionProfile, ProfileStore


class ConnectDialog(QDialog):
    """Dialog to manage connection profiles and connect to a ManageSieve server."""

    def __init__(
        self,
        store: ProfileStore,
        session_passwords: dict[str, str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Connect to ManageSieve Server")
        self.resize(620, 360)

        self._store = store
        self._session_passwords = session_passwords
        self._profiles = self._store.load_all()
        self.selected_profile: Optional[ConnectionProfile] = None
        self.entered_password: str = ""

        root = QHBoxLayout(self)

        # Left column: saved profiles
        left = QVBoxLayout()
        left.addWidget(QLabel("Saved Profiles:"))
        self._profile_list = QListWidget()
        left.addWidget(self._profile_list, 1)

        btn_row = QHBoxLayout()
        self._new_btn = QPushButton("New")
        self._delete_btn = QPushButton("Delete")
        btn_row.addWidget(self._new_btn)
        btn_row.addWidget(self._delete_btn)
        left.addLayout(btn_row)
        root.addLayout(left, 2)

        # Right column: profile details & credentials
        right = QVBoxLayout()
        form_group = QGroupBox("Connection Details")
        form = QFormLayout(form_group)

        self._name_edit = QLineEdit()
        self._name_edit.setPlaceholderText("e.g. Work Mail")
        self._host_edit = QLineEdit()
        self._host_edit.setPlaceholderText("mail.example.com")
        self._port_spin = QSpinBox()
        self._port_spin.setRange(1, 65535)
        self._port_spin.setValue(4190)

        self._tls_combo = QComboBox()
        self._tls_combo.addItem("STARTTLS (Recommended)", TlsMode.STARTTLS.value)
        self._tls_combo.addItem("Direct TLS", TlsMode.TLS.value)
        self._tls_combo.addItem("Plain (Unencrypted)", TlsMode.PLAIN.value)

        self._verify_tls_check = QCheckBox("Verify TLS certificate")
        self._verify_tls_check.setChecked(True)

        self._auth_combo = QComboBox()
        self._auth_combo.addItem("Auto", AuthMethod.AUTO.value)
        self._auth_combo.addItem("PLAIN", AuthMethod.PLAIN.value)
        self._auth_combo.addItem("LOGIN", AuthMethod.LOGIN.value)
        self._auth_combo.addItem("EXTERNAL (Client Cert)", AuthMethod.EXTERNAL.value)
        self._auth_combo.addItem("OAUTHBEARER", AuthMethod.OAUTHBEARER.value)
        self._auth_combo.addItem("XOAUTH2", AuthMethod.XOAUTH2.value)

        cert_row = QHBoxLayout()
        cert_row.setContentsMargins(0, 0, 0, 0)
        self._cert_edit = QLineEdit()
        self._cert_edit.setPlaceholderText("Optional PEM certificate path")
        self._cert_browse_btn = QPushButton("Browse...")
        cert_row.addWidget(self._cert_edit, 1)
        cert_row.addWidget(self._cert_browse_btn)
        cert_container = QWidget()
        cert_container.setLayout(cert_row)

        self._user_edit = QLineEdit()
        self._user_edit.setPlaceholderText("user@example.com")
        self._pass_edit = QLineEdit()
        self._pass_edit.setEchoMode(QLineEdit.EchoMode.Password)

        self._remember_check = QCheckBox("Save password in system keyring")
        if not secrets.is_keyring_available():
            self._remember_check.setEnabled(False)
            self._remember_check.setToolTip(
                "No system keyring backend found (install 'keyring' or 'secret-tool')."
            )

        form.addRow("Profile Name:", self._name_edit)
        form.addRow("Host:", self._host_edit)
        form.addRow("Port:", self._port_spin)
        form.addRow("Security:", self._tls_combo)
        form.addRow("", self._verify_tls_check)
        form.addRow("Auth Method:", self._auth_combo)
        form.addRow("Client Cert:", cert_container)
        form.addRow("Username:", self._user_edit)
        form.addRow("Password / Token:", self._pass_edit)
        form.addRow("", self._remember_check)
        right.addWidget(form_group, 1)

        buttons = QDialogButtonBox()
        self._save_btn = buttons.addButton("Save Profile", QDialogButtonBox.ButtonRole.ActionRole)
        self._connect_btn = buttons.addButton("Connect", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
        right.addWidget(buttons)
        root.addLayout(right, 3)

        self._new_btn.clicked.connect(self._on_new)
        self._delete_btn.clicked.connect(self._on_delete)
        self._profile_list.currentRowChanged.connect(self._on_select_row)
        self._tls_combo.currentIndexChanged.connect(self._on_tls_changed)
        self._auth_combo.currentIndexChanged.connect(self._on_auth_changed)
        self._cert_browse_btn.clicked.connect(self._on_browse_cert)
        self._save_btn.clicked.connect(self._on_save)
        buttons.accepted.connect(self._on_connect)
        buttons.rejected.connect(self.reject)

        self.resize(660, 440)
        self._populate_list()

    def _populate_list(self) -> None:
        self._profile_list.clear()
        for p in self._profiles:
            item = QListWidgetItem(p.label())
            self._profile_list.addItem(item)

        last_name = self._store.last_profile_name()
        target_row = 0 if self._profiles else -1
        for i, p in enumerate(self._profiles):
            if p.name == last_name:
                target_row = i
                break
        if target_row >= 0:
            self._profile_list.setCurrentRow(target_row)

    def _on_select_row(self, row: int) -> None:
        if row < 0 or row >= len(self._profiles):
            return
        p = self._profiles[row]
        self._name_edit.setText(p.name)
        self._host_edit.setText(p.host)
        self._port_spin.setValue(p.port)
        idx = self._tls_combo.findData(p.tls_mode.value)
        if idx >= 0:
            self._tls_combo.setCurrentIndex(idx)
        self._verify_tls_check.setChecked(p.verify_tls)
        auth_idx = self._auth_combo.findData(p.auth_method.value)
        if auth_idx >= 0:
            self._auth_combo.setCurrentIndex(auth_idx)
        self._cert_edit.setText(p.client_cert)
        self._user_edit.setText(p.username)

        pw = self._session_passwords.get(p.name, "")
        if not pw and p.remember_password and secrets.is_keyring_available():
            pw = secrets.get_password(p.name, p.host, p.username) or ""
        self._pass_edit.setText(pw)
        if secrets.is_keyring_available():
            self._remember_check.setChecked(p.remember_password)
        self._on_tls_changed()
        self._on_auth_changed()

    def _on_tls_changed(self) -> None:
        mode = TlsMode(self._tls_combo.currentData())
        has_tls = mode != TlsMode.PLAIN
        self._verify_tls_check.setEnabled(has_tls)
        self._cert_edit.setEnabled(has_tls)
        self._cert_browse_btn.setEnabled(has_tls)

    def _on_auth_changed(self) -> None:
        auth = AuthMethod(self._auth_combo.currentData())
        needs_secret = auth != AuthMethod.EXTERNAL
        self._pass_edit.setEnabled(needs_secret)
        if secrets.is_keyring_available():
            self._remember_check.setEnabled(needs_secret)

    def _on_browse_cert(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Client Certificate", "", "PEM Files (*.pem *.crt);;All Files (*)"
        )
        if path:
            self._cert_edit.setText(path)

    def _on_new(self) -> None:
        self._profile_list.clearSelection()
        self._name_edit.clear()
        self._host_edit.clear()
        self._port_spin.setValue(4190)
        self._tls_combo.setCurrentIndex(0)
        self._verify_tls_check.setChecked(True)
        self._auth_combo.setCurrentIndex(0)
        self._cert_edit.clear()
        self._user_edit.clear()
        self._pass_edit.clear()
        self._remember_check.setChecked(False)
        self._name_edit.setFocus()

    def _on_delete(self) -> None:
        row = self._profile_list.currentRow()
        if row < 0 or row >= len(self._profiles):
            return
        removed = self._profiles.pop(row)
        self._session_passwords.pop(removed.name, None)
        secrets.delete_password(removed.name, removed.host, removed.username)
        self._store.save_all(self._profiles)
        self._populate_list()

    def _build_profile_from_form(self) -> Optional[ConnectionProfile]:
        host = self._host_edit.text().strip()
        if not host:
            QMessageBox.warning(self, "Invalid Input", "Please enter a server host.")
            self._host_edit.setFocus()
            return None
        name = self._name_edit.text().strip() or host
        return ConnectionProfile(
            name=name,
            host=host,
            port=self._port_spin.value(),
            username=self._user_edit.text().strip(),
            tls_mode=TlsMode(self._tls_combo.currentData()),
            verify_tls=self._verify_tls_check.isChecked(),
            auth_method=AuthMethod(self._auth_combo.currentData()),
            client_cert=self._cert_edit.text().strip(),
            remember_password=self._remember_check.isChecked(),
        )

    def _upsert_profile(self, profile: ConnectionProfile) -> None:
        for i, existing in enumerate(self._profiles):
            if existing.name == profile.name:
                self._profiles[i] = profile
                break
        else:
            self._profiles.append(profile)
        self._store.save_all(self._profiles)
        self._populate_list()
        for i, p in enumerate(self._profiles):
            if p.name == profile.name:
                self._profile_list.setCurrentRow(i)
                break

    def _sync_keyring(self, profile: ConnectionProfile, password: str) -> None:
        if not secrets.is_keyring_available() or not profile.username:
            return
        if profile.remember_password and password:
            secrets.set_password(profile.name, profile.host, profile.username, password)
        elif not profile.remember_password:
            secrets.delete_password(profile.name, profile.host, profile.username)

    def _on_save(self) -> None:
        profile = self._build_profile_from_form()
        if profile is None:
            return
        self._upsert_profile(profile)
        self._sync_keyring(profile, self._pass_edit.text())

    def _on_connect(self) -> None:
        profile = self._build_profile_from_form()
        if profile is None:
            return
        if not profile.username and profile.auth_method != AuthMethod.EXTERNAL:
            QMessageBox.warning(self, "Invalid Input", "Please enter a username.")
            self._user_edit.setFocus()
            return
        password = self._pass_edit.text()
        if not password and profile.auth_method != AuthMethod.EXTERNAL:
            QMessageBox.warning(self, "Invalid Input", "Please enter a password or token.")
            self._pass_edit.setFocus()
            return

        self._upsert_profile(profile)
        self._store.set_last_profile_name(profile.name)
        self._sync_keyring(profile, password)
        self._session_passwords[profile.name] = password
        self.selected_profile = profile
        self.entered_password = password
        self.accept()


class CapabilitiesDialog(QDialog):
    """Displays server ManageSieve capabilities and supported Sieve extensions."""

    def __init__(self, caps: ServerCapabilities, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Server Capabilities")
        self.resize(520, 420)

        layout = QVBoxLayout(self)

        table = QTableWidget(len(caps.raw), 2, self)
        table.setHorizontalHeaderLabels(["Capability", "Value"])
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.horizontalHeader().setStretchLastSection(True)

        for row, (key, val) in enumerate(sorted(caps.raw.items())):
            key_item = QTableWidgetItem(key)
            val_item = QTableWidgetItem(val)
            key_item.setFlags(key_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            val_item.setFlags(val_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            table.setItem(row, 0, key_item)
            table.setItem(row, 1, val_item)

        table.resizeColumnToContents(0)
        layout.addWidget(table)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)


class DiffDialog(QDialog):
    """Shows a unified diff between the server script and local editor content."""

    def __init__(
        self,
        script_name: str,
        server_text: str,
        local_text: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Compare with Server: {script_name}")
        self.resize(680, 480)

        layout = QVBoxLayout(self)
        diff_lines = list(
            difflib.unified_diff(
                server_text.splitlines(),
                local_text.splitlines(),
                fromfile=f"server/{script_name}",
                tofile=f"local/{script_name}",
                lineterm="",
            )
        )

        view = QPlainTextEdit()
        view.setReadOnly(True)
        view.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        view.setPlainText("\n".join(diff_lines) if diff_lines else "No differences.")
        layout.addWidget(view)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)
