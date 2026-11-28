"""Masaüstü uygulamasını başlatır."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

import config
from app.core.application import AppContext
from app.ui.components.icons import app_icon
from app.ui.data import UIData
from app.ui.main_window import MainWindow
from app.ui.theme import STYLESHEET


def create_qt_app(argv: list[str] | None = None) -> QApplication:
    app = QApplication.instance() or QApplication(argv or sys.argv)
    app.setApplicationName(config.APP_ID)
    app.setApplicationDisplayName(config.APP_NAME)
    app.setOrganizationName(config.APP_ID)
    app.setWindowIcon(app_icon())
    app.setStyle("Fusion")
    app.setStyleSheet(STYLESHEET)
    # Tepsiye küçültülünce son pencere gizlense de uygulama kapanmasın.
    app.setQuitOnLastWindowClosed(False)
    return app


def run_gui(ctx: AppContext) -> int:
    if sys.platform == "win32":
        # Görev çubuğunda Python yerine uygulamanın kendi simgesi görünsün.
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(config.APP_ID)
        except Exception:  # noqa: BLE001
            pass
    app = create_qt_app()
    window = MainWindow(UIData(ctx.db))
    window.show()
    if window.tray is None:
        app.setQuitOnLastWindowClosed(True)
    return app.exec()
