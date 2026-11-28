"""Masaüstü uygulamasını başlatır."""

from __future__ import annotations

import sys

from PySide6.QtCore import QObject, Qt, Signal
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


class _MainThreadNotifier(QObject):
    """Bildirimleri ana (arayüz) iş parçacığında gösterir; zamanlayıcı başka iş parçacığında çalışır."""

    _show = Signal(object)

    def __init__(self, inner, db=None) -> None:
        super().__init__()
        self.inner = inner
        self.db = db
        self.name = getattr(inner, "name", "notifier")
        self._show.connect(self._deliver, Qt.ConnectionType.QueuedConnection)

    def _deliver(self, toast) -> None:
        try:
            self.inner.show(toast)
        except Exception as e:  # noqa: BLE001 - geçmişte "gösterilemedi" olarak görünsün
            from app.notifications.notification_manager import record_delivery_failure

            if self.db is not None:
                record_delivery_failure(self.db, getattr(toast, "notification_id", None), e)

    def show(self, toast) -> None:
        self._show.emit(toast)


def run_gui(ctx: AppContext, minimized: bool = False) -> int:
    if sys.platform == "win32":
        # Görev çubuğunda Python yerine uygulamanın kendi simgesi görünsün.
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(config.APP_ID)
        except Exception:  # noqa: BLE001
            pass
    from app.collectors.source_manager import SourceManager
    from app.notifications.windows_toast import choose_notifier
    from app.scheduler.scheduler_manager import SchedulerManager

    app = create_qt_app()
    # Tek kopya: iki kopya iki zamanlayıcı demektir (çift tarama, çift bildirim).
    from PySide6.QtCore import QLockFile
    from PySide6.QtWidgets import QMessageBox

    lock = QLockFile(str(config.DATA_DIR / "firsatradar.lock"))
    lock.setStaleLockTime(0)  # çöken kopyanın kilidi (süreç yoksa) kendiliğinden temizlenir
    if not lock.tryLock(200):
        if not minimized:
            QMessageBox.information(None, config.APP_NAME,
                                    "FırsatRadar AI zaten çalışıyor. Sistem tepsisindeki simgeden açabilirsiniz.")
        return 0
    source_manager = SourceManager(ctx.db)
    from app.ai.prediction import PredictionEngine

    scheduler = SchedulerManager(source_manager, ctx.notifications, PredictionEngine(ctx.db))
    window = MainWindow(UIData(ctx.db), source_manager, ctx.notifications)
    if ctx.notifications is not None:
        icon = config.CACHE_DIR / "ui" / "app_icon.png"
        app_icon().pixmap(256, 256).save(str(icon))
        ctx.notifications.notifier = _MainThreadNotifier(
            choose_notifier(window.tray, on_click=window.show_opportunity_from_notification, icon_path=icon), ctx.db)
    if minimized and window.tray is not None:
        window.hide()
    else:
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
        lock.unlock()
