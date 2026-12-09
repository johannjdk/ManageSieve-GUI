"""Application entry point for ManageSieve GUI."""

from __future__ import annotations

from pathlib import Path
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from . import __app_name__, __organization__, __version__
from .windows.main_window import MainWindow

_DESKTOP_ID = "io.github.johannjdk.ManageSieveGui"


def _load_app_icon() -> QIcon:
    icon = QIcon.fromTheme(_DESKTOP_ID)
    if not icon.isNull():
        return icon
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    png_path = base / "assets" / "managesieve-gui.png"
    if png_path.is_file():
        return QIcon(str(png_path))
    return QIcon()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setOrganizationName(__organization__)
    app.setApplicationVersion(__version__)
    app.setDesktopFileName(_DESKTOP_ID)

    icon = _load_app_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)

    window = MainWindow()
    window.show()
    return app.exec()
