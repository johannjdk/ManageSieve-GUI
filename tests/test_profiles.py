"""Unit tests for ConnectionProfile and ProfileStore."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from PySide6.QtCore import QSettings

from managesieve_gui.client import TlsMode
from managesieve_gui.profiles import ConnectionProfile, ProfileStore


class ProfileStoreTests(unittest.TestCase):
    def test_save_and_load_profiles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ini_path = str(Path(tmp) / "profiles.ini")
            settings = QSettings(ini_path, QSettings.Format.IniFormat)
            store = ProfileStore(settings)

            profiles = [
                ConnectionProfile(
                    name="Work",
                    host="mail.work.example",
                    port=4190,
                    username="alice@work.example",
                    tls_mode=TlsMode.STARTTLS,
                    verify_tls=True,
                ),
                ConnectionProfile(
                    name="Home",
                    host="imap.home.example",
                    port=4191,
                    username="alice",
                    tls_mode=TlsMode.TLS,
                    verify_tls=False,
                ),
            ]
            store.save_all(profiles)
            store.set_last_profile_name("Home")

            reloaded_store = ProfileStore(QSettings(ini_path, QSettings.Format.IniFormat))
            loaded = reloaded_store.load_all()
            self.assertEqual(len(loaded), 2)
            self.assertEqual(loaded[0], profiles[0])
            self.assertEqual(loaded[1], profiles[1])
            self.assertEqual(reloaded_store.last_profile_name(), "Home")


if __name__ == "__main__":
    unittest.main()
