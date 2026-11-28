"""Masaüstü uygulamasını başlatır."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

import config
from app.core.application import AppContext
from app.ui.components.icons import app_icon, write_arrow_icons
from app.ui.data import UIData
from app.ui.main_window import MainWindow
from app.ui.theme import build_stylesheet


def create_qt_app(argv: list[str] | None = None) -> QApplication:
    app = QApplication.instance() or QApplication(argv or sys.argv)
    app.setApplicationName(config.APP_ID)
    app.setApplicationDisplayName(config.APP_NAME)
    app.setOrganizationName(config.APP_ID)
    app.setWindowIcon(app_icon())
    app.setStyle("Fusion")
    up, down = write_arrow_icons(config.CACHE_DIR / "ui")
    app.setStyleSheet(build_stylesheet(up, down))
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
    from app.collectors.source_manager import SourceManager
    from app.scheduler.scheduler_manager import SchedulerManager

    app = create_qt_app()
    source_manager = SourceManager(ctx.db)
    scheduler = SchedulerManager(source_manager)
    window = MainWindow(UIData(ctx.db), source_manager)
    window.show()
    if window.tray is None:
        app.setQuitOnLastWindowClosed(True)
    scheduler.start()
    if ctx.matcher is not None:
        # Açılışta puanları güncelle (profil veya kurallar değişmiş olabilir); arayüzü bekletmez.
        import threading

        threading.Thread(target=ctx.matcher.match, name="initial-match", daemon=True).start()
    try:
        return app.exec()
    finally:
        scheduler.shutdown()
