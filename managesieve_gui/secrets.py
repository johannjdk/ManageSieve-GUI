"""Optional system keyring integration for storing ManageSieve passwords."""

from __future__ import annotations

import shutil
import subprocess
from typing import Optional

_SERVICE_NAME = "managesieve-gui"

try:
    import keyring as _keyring  # type: ignore[import-not-found]
except ImportError:
    _keyring = None


def _has_secret_tool() -> bool:
    return shutil.which("secret-tool") is not None


def is_keyring_available() -> bool:
    """Return True if a system keyring backend is available."""
    return _keyring is not None or _has_secret_tool()


def _account_key(profile_name: str, host: str, username: str) -> str:
    return f"{profile_name}|{username}@{host}"


def get_password(profile_name: str, host: str, username: str) -> Optional[str]:
    """Retrieve a stored password from the system keyring, if available."""
    key = _account_key(profile_name, host, username)
    if _keyring is not None:
        try:
            return _keyring.get_password(_SERVICE_NAME, key)
        except Exception:
            return None

    if _has_secret_tool():
        try:
            proc = subprocess.run(
                ["secret-tool", "lookup", "service", _SERVICE_NAME, "account", key],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout:
                return proc.stdout.rstrip("\n")
        except (OSError, subprocess.SubprocessError):
            return None
    return None


def set_password(profile_name: str, host: str, username: str, password: str) -> bool:
    """Store a password in the system keyring. Returns True on success."""
    key = _account_key(profile_name, host, username)
    if _keyring is not None:
        try:
            _keyring.set_password(_SERVICE_NAME, key, password)
            return True
        except Exception:
            return False

    if _has_secret_tool():
        try:
            proc = subprocess.run(
                [
                    "secret-tool",
                    "store",
                    "--label",
                    f"ManageSieve GUI ({username}@{host})",
                    "service",
                    _SERVICE_NAME,
                    "account",
                    key,
                ],
                input=password,
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
            return proc.returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False
    return False


def delete_password(profile_name: str, host: str, username: str) -> None:
    """Remove a stored password from the system keyring if present."""
    key = _account_key(profile_name, host, username)
    if _keyring is not None:
        try:
            _keyring.delete_password(_SERVICE_NAME, key)
        except Exception:
            pass
        return

    if _has_secret_tool():
        try:
            subprocess.run(
                ["secret-tool", "clear", "service", _SERVICE_NAME, "account", key],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            pass
