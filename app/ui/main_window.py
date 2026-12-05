"""Ana pencere (pastel tasarım): solda yüzen siyah hap menü (ikonlu), altta sarı profil kartı;
üstte hap arama çubuğu, tema ve bildirim düğmeleri; sağda sayfa yığını.
Sistem tepsisi, bildirime tıklayınca fırsat açma ve arka plan yenilemesi burada yönetilir."""

from __future__ import annotations

from PySide6.QtCore import QObject, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QCloseEvent
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMenu, QPushButton,
    QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget,
)

import config
from app.core.logger import get_logger
from app.database.repository import SettingsRepository
from app.ui import theme as t
from app.ui.components.icons import app_icon, nav_icon
from app.ui.components.widgets import TextLabel
from app.ui.data import UIData
from app.ui.workers import EventBridge

log = get_logger("ui")

# (anahtar, menü yazısı) — simgeler kodla çizilir (components/icons.nav_icon).
NAV_ITEMS = [
    ("dashboard", "Ana Panel"),
    ("discover", "Fırsat Keşfet"),
    ("for_you", "Sana Özel"),
    ("preparation", "Hazırlık Merkezi"),
    ("calendar", "Takvim"),
    ("applications", "Başvuru Takibi"),
    ("portfolio", "Proje Portföyü"),
    ("notifications", "Bildirimler"),
    ("settings", "Ayarlar"),
]


def _brand_pixmap():
    """Menüdeki marka noktası: sarı daire üstüne siyah radar."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QPainter, QPen, QPixmap

    pm = QPixmap(76, 76)
    pm.setDevicePixelRatio(2.0)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(t.BUTTER))
    p.drawEllipse(QPointF(19, 19), 19, 19)
    p.setPen(QPen(QColor(t.INK), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(QPointF(19, 19), 10, 10)
    p.drawEllipse(QPointF(19, 19), 4.5, 4.5)
    p.drawLine(QPointF(19, 19), QPointF(26, 13.5))
    p.setBrush(QColor(t.INK))
    p.drawEllipse(QPointF(24, 23), 1.8, 1.8)
    p.end()
    return pm


class NavBar(QObject):
    """Menü düğmeleri. Liste bileşeni gibi count/item/setCurrentRow/currentRow sunar."""

    currentRowChanged = Signal(int)  # noqa: N815

    def __init__(self) -> None:
        super().__init__()
        self.buttons: list[QPushButton] = []
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self._row = -1

    def add(self, text: str, key: str | None = None) -> QPushButton:
        b = QPushButton(text)
        b.setObjectName("Nav")
        if key:
            b.setIcon(nav_icon(key, t.NAV_TEXT, t.NAV_ACTIVE_TEXT))
            b.setIconSize(QSize(20, 20))
        b.setCheckable(True)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        idx = len(self.buttons)
        b.clicked.connect(lambda _=False, i=idx: self.setCurrentRow(i))
        self.group.addButton(b)
        self.buttons.append(b)
        return b

    def count(self) -> int:
        return len(self.buttons)

    def item(self, i: int) -> QPushButton:
        return self.buttons[i]

    def currentRow(self) -> int:  # noqa: N802
        return self._row

    def setCurrentRow(self, i: int) -> None:  # noqa: N802
        if 0 <= i < len(self.buttons):
            self.buttons[i].setChecked(True)
            self._row = i
            self.currentRowChanged.emit(i)


class ProfileCard(QFrame):
    clicked = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("RailCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Profili düzenle")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(2)
        self.name = TextLabel("")
        self.name.setObjectName("CardTitle")
        self.dept = TextLabel("")
        self.dept.setStyleSheet("font-size: 9pt;")
        self.dept.setWordWrap(True)
        lay.addWidget(self.name)
        lay.addWidget(self.dept)

    def set_profile(self, profile: dict | None) -> None:
        p = profile or {}
        self.name.setText(p.get("full_name") or "Profilini tamamla")
        self.dept.setText(p.get("department") or "")

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(e)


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
        self.resize(1360, 860)
        self.setMinimumSize(QSize(1040, 680))
        self._build_ui()
        self._setup_tray()
        self._on_notifications_changed()

    # ------------------------------------------------------------------ #
    # Arayüz kurulumu (tema değişince yeniden kurulur)
    # ------------------------------------------------------------------ #
    def _build_ui(self, start_key: str = "dashboard") -> None:
        self.pages: dict[str, QWidget] = {}
        self.stack = QStackedWidget()
        self.nav = NavBar()

        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(232)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 20, 14, 16)
        sl.setSpacing(3)
        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        brand_row.setContentsMargins(4, 0, 0, 0)
        dot = QLabel()
        dot.setObjectName("BrandDot")
        dot.setFixedSize(38, 38)
        dot.setPixmap(_brand_pixmap())
        dot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_box = QVBoxLayout()
        brand_box.setSpacing(0)
        brand = QLabel("FırsatRadar")
        brand.setObjectName("Brand")
        tagline = QLabel("Keşfet, hazırlan, başvur")
        tagline.setObjectName("BrandSub")
        brand_box.addWidget(brand)
        brand_box.addWidget(tagline)
        brand_row.addWidget(dot)
        brand_row.addLayout(brand_box, 1)
        sl.addLayout(brand_row)
        sl.addSpacing(22)
        for key, label in NAV_ITEMS:
            sl.addWidget(self.nav.add(label, key))
        sl.addStretch(1)
        self.profile_card = ProfileCard()
        self.profile_card.clicked.connect(lambda: self.navigate_to("settings", section="profile"))
        sl.addWidget(self.profile_card)
        ver = QLabel(f"Sürüm {config.APP_VERSION}")
        ver.setObjectName("BrandSub")
        ver.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sl.addSpacing(4)
        sl.addWidget(ver)

        main = QWidget()
        main.setObjectName("Main")
        ml = QVBoxLayout(main)
        ml.setContentsMargins(22, 4, 10, 0)
        ml.setSpacing(16)
        head = QHBoxLayout()
        head.setSpacing(10)
        self.search = QLineEdit()
        self.search.setObjectName("Search")
        self.search.setPlaceholderText("Fırsat, kurum veya konu ara… (hackathon, staj, yapay zekâ)")
        self.search.setClearButtonEnabled(True)
        self.search.returnPressed.connect(self._search)
        head.addWidget(self.search, 1)
        self.theme_btn = QPushButton("☾" if t.CURRENT == "light" else "☼")
        self.theme_btn.setObjectName("IconButton")
        self.theme_btn.setToolTip("Koyu temaya geç" if t.CURRENT == "light" else "Açık temaya geç")
        self.theme_btn.clicked.connect(lambda: self.set_theme("dark" if t.CURRENT == "light" else "light"))
        self.bell_btn = QPushButton()
        self.bell_btn.setIcon(nav_icon("notifications", t.TEXT, t.TEXT))
        self.bell_btn.setIconSize(QSize(20, 20))
        self.bell_btn.setObjectName("IconButton")
        self.bell_btn.setToolTip("Bildirimler")
        self.bell_btn.clicked.connect(lambda: self.navigate_to("notifications"))
        head.addWidget(self.theme_btn)
        head.addWidget(self.bell_btn)
        ml.addLayout(head)
        ml.addWidget(self.stack, 1)

        central = QWidget()
        central.setObjectName("Central")
        cl = QHBoxLayout(central)
        cl.setContentsMargins(16, 16, 12, 12)
        cl.setSpacing(0)
        cl.addWidget(side)
        cl.addWidget(main, 1)
        old = self.takeCentralWidget()
        self.setCentralWidget(central)
        if old is not None:
            old.hide()
            old.deleteLater()

        self._build_pages()
        self.nav.currentRowChanged.connect(self._on_nav)
        self.navigate_to(start_key)
        self._update_profile_card()

    def _add(self, key: str, page: QWidget) -> None:
        self.pages[key] = page
        self.stack.addWidget(page)
        if hasattr(page, "open_opportunity"):
            page.open_opportunity.connect(self.show_opportunity)
        if hasattr(page, "navigate"):
            page.navigate.connect(self.navigate_to)
        if hasattr(page, "open_application"):
            page.open_application.connect(self.open_application)

    def _build_pages(self) -> None:
        from app.ui.pages.applications import ApplicationsPage
        from app.ui.pages.calendar_page import CalendarPage
        from app.ui.pages.dashboard import DashboardPage
        from app.ui.pages.discover import DiscoverPage
        from app.ui.pages.for_you import ForYouPage
        from app.ui.pages.notifications_page import NotificationsPage
        from app.ui.pages.portfolio import PortfolioPage
        from app.ui.pages.preparation import PreparationPage
        from app.ui.pages.settings_page import SettingsPage

        d = self.data
        pages = {
            "dashboard": DashboardPage(d),
            "discover": DiscoverPage(d),
            "for_you": ForYouPage(d, self.app_manager),
            "preparation": PreparationPage(d, self.source_manager),
            "calendar": CalendarPage(d),
            "applications": ApplicationsPage(d, self.app_manager),
            "portfolio": PortfolioPage(d),
            "notifications": NotificationsPage(d, self.notifications),
            "settings": SettingsPage(d, self.source_manager, self),
        }
        for key, _label in NAV_ITEMS:
            self._add(key, pages[key])

    # ------------------------------------------------------------------ #
    def _on_nav(self, row: int) -> None:
        self.stack.setCurrentIndex(row)
        page = self.stack.currentWidget()
        if hasattr(page, "refresh"):
            try:
                page.refresh()
            except Exception:
                log.exception("Sayfa yenilenemedi: %s", type(page).__name__)
        self._update_profile_card()

    def _update_profile_card(self) -> None:
        try:
            self.profile_card.set_profile(self.data.profile())
        except Exception:  # noqa: BLE001
            log.exception("Profil kartı güncellenemedi")

    def _search(self) -> None:
        self.navigate_to("discover")
        self.pages["discover"].set_query(self.search.text().strip())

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
        """Zil düğmesinde ve menüde okunmamış bildirim sayısını gösterir."""
        if self.notifications is None:
            return
        count = self.notifications.unread_count()
        idx = [k for k, _ in NAV_ITEMS].index("notifications")
        base = dict(NAV_ITEMS)["notifications"]
        self.nav.item(idx).setText(f"{base}  ({count})" if count else base)
        self.bell_btn.setText(f" {count}" if count else "")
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

    def navigate_to(self, key: str, section: str | None = None) -> None:
        if key in ("sources", "profile"):  # kaynak yönetimi ve profil Ayarlar'ın içinde
            key, section = "settings", key
        keys = [k for k, _ in NAV_ITEMS]
        if key in keys:
            self.nav.setCurrentRow(keys.index(key))
            if section and hasattr(self.pages[key], "show_section"):
                self.pages[key].show_section(section)

    def check_first_run(self) -> str | None:
        """Profil boşsa ya da eski sürümlerin örnek profili duruyorsa karşılama penceresini gösterir.
        Kullanıcının seçimini döner (pencere gösterilmediyse None)."""
        from app.portfolio.profile_manager import ProfileManager, ProfileStatus
        from app.ui.pages.welcome import CREATE_PROFILE, WelcomeDialog

        pm = ProfileManager(self.data.db)
        status = pm.status()
        if status == ProfileStatus.READY:
            return None
        dlg = WelcomeDialog(pm, status, self)
        dlg.exec()
        if dlg.choice == CREATE_PROFILE:
            self.navigate_to("settings", section="profile")
        else:
            self._refresh_current()
        self._update_profile_card()
        return dlg.choice

    # ------------------------------------------------------------------ #
    # Otomatik güncelleme
    # ------------------------------------------------------------------ #
    def start_update_checks(self) -> None:
        """Açılıştan kısa süre sonra ve uygulama açık kaldıkça günde bir yeni sürümü denetler."""
        self._update_timer = QTimer(self)
        self._update_timer.setInterval(24 * 3600 * 1000)
        self._update_timer.timeout.connect(lambda: self.check_for_updates(manual=False))
        self._update_timer.start()
        QTimer.singleShot(8000, lambda: self.check_for_updates(manual=False))

    def check_for_updates(self, manual: bool = False, done=None) -> None:
        """Arka planda denetler. Otomatik denetimde kapalı ayarı, atlanan sürümü ve hataları sessizce
        geçer; elle denetimde sonucu `done(mesaj)` ile bildirir."""
        from app.core import updater
        from app.ui.workers import TaskThread

        with self.data.db.session() as s:
            repo = SettingsRepository(s)
            enabled, skipped = repo.get("app.auto_update_check"), repo.get("update.skipped_version")
        if not manual and not enabled:
            return
        if getattr(self, "_update_task", None) is not None and self._update_task.isRunning():
            return

        def finished(info) -> None:
            if info is None:
                if done:
                    done(f"En güncel sürümü kullanıyorsun ({config.APP_VERSION}).")
                return
            if not manual and skipped == info.version:
                return
            if done:
                done(f"Yeni sürüm bulundu: {info.version}.")
            self.show_update(info)

        def failed(message: str) -> None:
            log.info("Güncelleme denetimi başarısız: %s", message)
            if done:
                done(message)

        self._update_task = TaskThread(updater.check_for_update, self)
        self._update_task.succeeded.connect(finished)
        self._update_task.failed.connect(failed)
        self._update_task.start()

    def show_update(self, info) -> str:
        from app.ui.pages.update_dialog import UpdateDialog

        def skip(version: str) -> None:
            with self.data.db.session() as s:
                SettingsRepository(s).set("update.skipped_version", version)

        dlg = UpdateDialog(info, self, on_skip=skip, quit_app=self.quit_app)
        dlg.exec()
        return dlg.choice

    def show_opportunity(self, opportunity_id: int) -> None:
        from app.ui.pages.opportunity_detail import OpportunityDetailDialog

        row = self.data.opportunity_detail(opportunity_id)
        if row is None:
            return
        OpportunityDetailDialog(row, self.data.timezone(), self, self.app_manager, self.open_application).exec()

    def open_application(self, application_id: int) -> None:
        self.navigate_to("applications")
        page = self.pages["applications"]
        page.filter.setCurrentIndex(page.filter.count() - 1)  # "Hepsi": yeni eklenen her durumda görünsün
        page.refresh(application_id)

    # ------------------------------------------------------------------ #
    # Tema
    # ------------------------------------------------------------------ #
    def set_theme(self, name: str) -> None:
        from app.ui.app import apply_app_style

        with self.data.db.session() as s:
            SettingsRepository(s).set("app.theme", name)
        t.apply(name)
        apply_app_style(QApplication.instance())
        key = [k for k, _ in NAV_ITEMS][max(0, self.nav.currentRow())]
        self._build_ui(start_key=key)
        self._on_notifications_changed()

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
