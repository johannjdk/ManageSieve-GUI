"""Connection profile persistence using native QSettings."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import QSettings

from .client import AuthMethod, TlsMode


@dataclass
class ConnectionProfile:
    """Saved ManageSieve server connection profile."""

    name: str
    host: str
    port: int = 4190
    username: str = ""
    tls_mode: TlsMode = TlsMode.STARTTLS
    verify_tls: bool = True
    auth_method: AuthMethod = AuthMethod.AUTO
    client_cert: str = ""
    remember_password: bool = False

    def label(self) -> str:
        return f"{self.name} ({self.username}@{self.host}:{self.port})" if self.username else f"{self.name} ({self.host}:{self.port})"


class ProfileStore:
    """Load and save connection profiles via QSettings."""

    _GROUP = "profiles"
    _LAST_KEY = "last_profile"

    def __init__(self, settings: Optional[QSettings] = None) -> None:
        self._settings = settings or QSettings()

    def load_all(self) -> list[ConnectionProfile]:
        profiles: list[ConnectionProfile] = []
        size = self._settings.beginReadArray(self._GROUP)
        try:
            for i in range(size):
                self._settings.setArrayIndex(i)
                name = str(self._settings.value("name", "") or "")
                host = str(self._settings.value("host", "") or "")
                if not name or not host:
                    continue
                port = int(self._settings.value("port", 4190))
                username = str(self._settings.value("username", "") or "")
                raw_tls = str(self._settings.value("tls_mode", TlsMode.STARTTLS.value) or TlsMode.STARTTLS.value)
                try:
                    tls_mode = TlsMode(raw_tls)
                except ValueError:
                    tls_mode = TlsMode.STARTTLS
                verify_raw = self._settings.value("verify_tls", True)
                verify_tls = verify_raw if isinstance(verify_raw, bool) else str(verify_raw).lower() != "false"
                raw_auth = str(self._settings.value("auth_method", AuthMethod.AUTO.value) or AuthMethod.AUTO.value)
                try:
                    auth_method = AuthMethod(raw_auth)
                except ValueError:
                    auth_method = AuthMethod.AUTO
                client_cert = str(self._settings.value("client_cert", "") or "")
                rem_raw = self._settings.value("remember_password", False)
                remember_password = rem_raw if isinstance(rem_raw, bool) else str(rem_raw).lower() == "true"
                profiles.append(
                    ConnectionProfile(
                        name=name,
                        host=host,
                        port=port,
                        username=username,
                        tls_mode=tls_mode,
                        verify_tls=verify_tls,
                        auth_method=auth_method,
                        client_cert=client_cert,
                        remember_password=remember_password,
                    )
                )
        finally:
            self._settings.endArray()
        return profiles

    def save_all(self, profiles: list[ConnectionProfile]) -> None:
        self._settings.beginWriteArray(self._GROUP, len(profiles))
        try:
            for i, p in enumerate(profiles):
                self._settings.setArrayIndex(i)
                self._settings.setValue("name", p.name)
                self._settings.setValue("host", p.host)
                self._settings.setValue("port", p.port)
                self._settings.setValue("username", p.username)
                self._settings.setValue("tls_mode", p.tls_mode.value)
                self._settings.setValue("verify_tls", p.verify_tls)
                self._settings.setValue("auth_method", p.auth_method.value)
                self._settings.setValue("client_cert", p.client_cert)
                self._settings.setValue("remember_password", p.remember_password)
        finally:
            self._settings.endArray()
        self._settings.sync()

    def last_profile_name(self) -> str:
        return str(self._settings.value(self._LAST_KEY, "") or "")

    def set_last_profile_name(self, name: str) -> None:
        self._settings.setValue(self._LAST_KEY, name)
        self._settings.sync()
