"""Ana pencere: sol navigasyon + sayfa yığını + sistem tepsisi."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QAction, QCloseEvent
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow, QMenu,
    QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget,
)

import config
from app.core.logger import get_logger
from app.database.models import OpportunityCategory as C
from app.database.repository import SettingsRepository
from app.ui.components.icons import app_icon
from app.ui.data import UIData
from app.ui.pages.applications import ApplicationsPage
from app.ui.pages.calendar_page import CalendarPage
from app.ui.pages.dashboard import DashboardPage
from app.ui.pages.for_you import ForYouPage
from app.ui.pages.notifications_page import NotificationsPage
from app.ui.pages.opportunities import OpportunitiesPage
from app.ui.pages.opportunity_detail import OpportunityDetailDialog
from app.ui.pages.portfolio import PortfolioPage
from app.ui.pages.preparation import PreparationPage
from app.ui.pages.settings_page import SettingsPage
from app.ui.pages.sources import SourcesPage
from app.ui.workers import EventBridge

log = get_logger("ui")


class MainWindow(QMainWindow):
    def __init__(self, data: UIData, source_manager=None, notifications=None) -> None:
        super().__init__()
        self.data = data
        self.source_manager = source_manager
        self.notifications = notifications
        from app.applications.application_manager import ApplicationManager

        self.app_manager = ApplicationManager(data.db)
        self.bridge = EventBridge()
        self.bridge.scan_finished.connect(self._on_scan_finished)
        self.bridge.matches_updated.connect(self._refresh_current)
        self.bridge.notifications_changed.connect(self._on_notifications_changed)
        # Tarama sırasında yüzlerce "yeni ilan" olayı gelebilir: yenilemeyi tek seferde toplu yap.
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(800)
        self._refresh_timer.timeout.connect(self._refresh_current)
        self.bridge.data_changed.connect(self._refresh_timer.start)
        self._really_quit = False
        self._tray_hint_shown = False
        self.setWindowTitle(config.APP_NAME)
        self.setWindowIcon(app_icon())
        self.resize(1280, 820)
        self.setMinimumSize(QSize(960, 620))

        self.pages: dict[str, QWidget] = {}
        self.stack = QStackedWidget()
        self.nav = QListWidget()
        self.nav.setObjectName("Nav")
        self.nav.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self._build_pages()

        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(232)
        sl = QVBoxLayout(sidebar)
        sl.setContentsMargins(0, 0, 0, 10)
        sl.setSpacing(0)
        brand = QLabel(config.APP_NAME)
        brand.setObjectName("Brand")
        sub = QLabel("Kişisel fırsat asistanı")
        sub.setObjectName("BrandSub")
        sl.addWidget(brand)
        sl.addWidget(sub)
        sl.addWidget(self.nav, 1)
        ver = QLabel(f"Sürüm {config.APP_VERSION}")
        ver.setObjectName("BrandSub")
        sl.addWidget(ver)

        central = QWidget()
        cl = QHBoxLayout(central)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        cl.addWidget(sidebar)
        cl.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self.statusBar().setStyleSheet("QStatusBar { color: #8b95b2; }")
        self.nav.currentRowChanged.connect(self._on_nav)
        self.nav.setCurrentRow(0)
        self._setup_tray()
        self._on_notifications_changed()

    # ------------------------------------------------------------------ #
    def _add(self, key: str, label: str, page: QWidget) -> None:
        self.pages[key] = page
        self.stack.addWidget(page)
        item = QListWidgetItem(label)
        item.setData(Qt.ItemDataRole.UserRole, key)
        item.setSizeHint(QSize(200, 36))
        self.nav.addItem(item)
        if hasattr(page, "open_opportunity"):
            page.open_opportunity.connect(self.show_opportunity)
        if hasattr(page, "navigate"):
            page.navigate.connect(self.navigate_to)
        if hasattr(page, "open_application"):
            page.open_application.connect(self.open_application)

    def _build_pages(self) -> None:
        d = self.data
        self._add("dashboard", "Dashboard", DashboardPage(d))
        self._add("discover", "Fırsat keşfet", OpportunitiesPage(
            d, "Fırsat keşfet", "Bütün kaynaklardan toplanan ilanlar. Çift tıklayarak ayrıntıyı aç."))
        self._add("competitions", "Yarışmalar", OpportunitiesPage(
            d, "Yarışmalar", "Hackathon, ideathon, datathon ve teknoloji yarışmaları.", [C.COMPETITION, C.EVENT]))
        self._add("internships", "Stajlar", OpportunitiesPage(
            d, "Stajlar", "Staj, genç yetenek ve yeni mezun programları.", [C.INTERNSHIP]))
        self._add("entrepreneurship", "Girişimcilik", OpportunitiesPage(
            d, "Girişimcilik", "Kuluçka, hızlandırma, hibe, yatırım ve proje destek çağrıları.",
            [C.ENTREPRENEURSHIP, C.RESEARCH_GRANT]))
        self._add("academy", "Akademi", OpportunitiesPage(
            d, "Akademi", "Eğitim, bootcamp, burs ve araştırma programları.", [C.EDUCATION, C.SCHOLARSHIP, C.RESEARCH]))
        self._add("for_you", "Sana özel", ForYouPage(d, self.app_manager))
        self._add("preparation", "Hazırlık merkezi", PreparationPage(d, self.source_manager))
        self._add("calendar", "Takvim", CalendarPage(d))
        self._add("applications", "Başvurularım", ApplicationsPage(d, self.app_manager))
        self._add("portfolio", "Profil ve projeler", PortfolioPage(d))
        self._add("sources", "Kaynak yönetimi", SourcesPage(d, self.source_manager))
        self._add("notifications", "Bildirimler", NotificationsPage(d, self.notifications))
        self._add("settings", "Ayarlar", SettingsPage(d))

    def _on_nav(self, row: int) -> None:
        self.stack.setCurrentIndex(row)
        page = self.stack.currentWidget()
        if hasattr(page, "refresh"):
            try:
                page.refresh()
            except Exception:
                log.exception("Sayfa yenilenemedi: %s", type(page).__name__)

    def _on_scan_finished(self, summary) -> None:
        self.statusBar().showMessage(summary.message, 15000)
        self._refresh_current()

    def _refresh_current(self) -> None:
        page = self.stack.currentWidget()
        # Kullanıcı formda düzenleme yaparken sayfayı yenileme (yazılanlar kaybolmasın).
        if page in (self.pages.get("portfolio"), self.pages.get("settings")):
            return
        if getattr(page, "has_unsaved_input", lambda: False)():
            return
        if hasattr(page, "refresh"):
            try:
                page.refresh()
            except Exception:
                log.exception("Sayfa yenilenemedi")

    def _on_notifications_changed(self) -> None:
        """Menüde okunmamış bildirim sayısını gösterir."""
        if self.notifications is None:
            return
        count = self.notifications.unread_count()
        idx = list(self.pages).index("notifications")
        self.nav.item(idx).setText(f"Bildirimler ({count})" if count else "Bildirimler")
        if self.stack.currentWidget() is self.pages["notifications"]:
            self.pages["notifications"].refresh()

    def show_opportunity_from_notification(self, opportunity_id: int) -> None:
        self.show_normal()
        if self.notifications is not None:
            from sqlalchemy import select

            from app.database.models import Notification

            with self.data.db.session() as s:
                ids = list(s.scalars(select(Notification.id).where(Notification.opportunity_id == opportunity_id,
                                                                    Notification.read_at.is_(None))))
            self.notifications.mark_read(ids)
        self.show_opportunity(opportunity_id)

    def navigate_to(self, key: str) -> None:
        keys = list(self.pages)
        if key in keys:
            self.nav.setCurrentRow(keys.index(key))

    def show_opportunity(self, opportunity_id: int) -> None:
        row = self.data.opportunity_detail(opportunity_id)
        if row is None:
            return
        OpportunityDetailDialog(row, self.data.timezone(), self, self.app_manager, self.open_application).exec()

    def open_application(self, application_id: int) -> None:
        self.navigate_to("applications")
        page = self.pages["applications"]
        page.filter.setCurrentIndex(3)  # "Hepsi": yeni eklenen her durumda görünsün
        page.refresh(application_id)

    # ------------------------------------------------------------------ #
    # Sistem tepsisi
    # ------------------------------------------------------------------ #
    def _setup_tray(self) -> None:
        self.tray: QSystemTrayIcon | None = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            log.info("Sistem tepsisi kullanılamıyor; pencere kapatılınca uygulama kapanır.")
            return
        self.tray = QSystemTrayIcon(app_icon(), self)
        self.tray.setToolTip(config.APP_NAME)
        menu = QMenu()
        show = QAction("Göster", self)
        show.triggered.connect(self.show_normal)
        quit_ = QAction("Çıkış", self)
        quit_.triggered.connect(self.quit_app)
        menu.addAction(show)
        menu.addSeparator()
        menu.addAction(quit_)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: self.show_normal() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()

    def show_normal(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self._on_nav(self.nav.currentRow())

    def quit_app(self) -> None:
        self._really_quit = True
        self.close()
        QApplication.quit()

    def _minimize_to_tray_enabled(self) -> bool:
        with self.data.db.session() as s:
            return bool(SettingsRepository(s).get("app.minimize_to_tray"))

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if not self._really_quit and self.tray is not None and self._minimize_to_tray_enabled():
            event.ignore()
            self.hide()
            if not self._tray_hint_shown:
                self.tray.showMessage(config.APP_NAME, "Uygulama arka planda çalışmaya devam ediyor. "
                                      "Kapatmak için tepsi simgesinden Çıkış'ı seçin.",
                                      QSystemTrayIcon.MessageIcon.Information, 4000)
                self._tray_hint_shown = True
            return
        if self.tray is not None:
            self.tray.hide()
        self.bridge.close()
        event.accept()
        # Tepsiye küçültme kapalıysa pencereyi kapatmak uygulamadan çıkmak demektir; aksi halde
        # setQuitOnLastWindowClosed(False) yüzünden görünmez bir süreç çalışmaya devam ederdi.
        QApplication.quit()
