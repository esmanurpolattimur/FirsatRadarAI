"""Masaüstü uygulamasını başlatır."""

from __future__ import annotations

import sys

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QApplication

import config
from app.core.application import AppContext
from app.ui import theme
from app.ui.components.icons import app_icon, write_ui_icons
from app.ui.data import UIData
from app.ui.main_window import MainWindow


def create_qt_app(argv: list[str] | None = None) -> QApplication:
    app = QApplication.instance() or QApplication(argv or sys.argv)
    app.setApplicationName(config.APP_ID)
    app.setApplicationDisplayName(config.APP_NAME)
    app.setOrganizationName(config.APP_ID)
    app.setWindowIcon(app_icon())
    app.setStyle("Fusion")
    apply_app_style(app)
    # Tepsiye küçültülünce son pencere gizlense de uygulama kapanmasın.
    app.setQuitOnLastWindowClosed(False)
    return app


_fonts_loaded = False


def load_fonts() -> None:
    """assets/fonts altındaki yazı tiplerini (Urbanist, OFL lisanslı) uygulamaya bir kez yükler.
    Dosyalar yoksa Qt, stil sayfasındaki yedek yazı tiplerine (Segoe UI…) düşer."""
    global _fonts_loaded
    if _fonts_loaded:
        return
    from PySide6.QtGui import QFontDatabase

    for path in sorted((config.ASSETS_DIR / "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(path))
    _fonts_loaded = True


def apply_app_style(app: QApplication) -> None:
    """Geçerli temanın stil sayfasını uygular (tema değişince yeniden çağrılır)."""
    from PySide6.QtGui import QFont

    load_fonts()
    font = QFont(theme.FONT_NAME, 10)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    app.setFont(font)
    app.setStyleSheet(theme.build_stylesheet(write_ui_icons(config.CACHE_DIR / "ui")))


def load_theme(db) -> str:
    """Kayıtlı temayı (varsayılan: açık tema) uygular."""
    from app.database.repository import SettingsRepository

    with db.session() as s:
        name = SettingsRepository(s).get("app.theme") or "light"
    return theme.apply(name)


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
    from app.core.windows_integration import register_app_id, set_process_app_id

    set_process_app_id()  # görev çubuğunda uygulamanın kendi simgesi
    from app.collectors.source_manager import SourceManager
    from app.notifications.windows_toast import choose_notifier
    from app.scheduler.scheduler_manager import SchedulerManager

    load_theme(ctx.db)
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
        register_app_id(icon)  # Windows bildirimlerinde uygulama adı ve simgesi
        ctx.notifications.notifier = _MainThreadNotifier(
            choose_notifier(window.tray, on_click=window.show_opportunity_from_notification, icon_path=icon), ctx.db)
    if minimized and window.tray is not None:
        window.hide()
    else:
        window.show()
        from PySide6.QtCore import QTimer

        QTimer.singleShot(0, window.check_first_run)  # boş ya da örnek profil: karşılama penceresi
    window.start_update_checks()  # yeni sürüm varsa sorar (ayarlardan kapatılabilir)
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
