"""Ayarlar: bildirimler (bölüm 8.3), uygulama davranışı, yedekleme."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QTime, QTimer
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton, QSpinBox,
    QTimeEdit, QVBoxLayout, QWidget,
)

import config
from app.core import autostart
from app.database.models import OpportunityCategory
from app.database.repository import SettingsRepository
from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import Card, ScrollPage, page_header
from app.ui.data import UIData
from app.portfolio.profile_manager import ProfileManager
from app.ui.pages.portfolio import ProfileTab, SkillsTab
from app.ui.pages.sources import SourcesPage


def _num(st: dict, key: str, default):
    value = st.get(key)
    return default if value is None else value  # 0 geçerli bir değerdir


def _time(value: str | None, default: str) -> QTime:
    t_ = QTime.fromString(value or default, "HH:mm")
    return t_ if t_.isValid() else QTime.fromString(default, "HH:mm")


class SettingsPage(ScrollPage):
    """Ayarlar (tasarım: firsat_radar_ui.py → settings): profil, beceriler, bildirim ve uygulama tercihleri,
    veri kaynakları ve yedekleme."""

    def __init__(self, data: UIData, source_manager=None, window=None) -> None:
        super().__init__()
        self.data = data
        self.window_ref = window
        lay = self.body
        lay.addWidget(page_header("Ayarlar", "Profilini, bildirimlerini ve veri kaynaklarını yönet."))
        self.sections: dict[str, QWidget] = {}

        # --- Profil ve beceriler (eşleştirmede kullanılır)
        self.profile_tab = ProfileTab(ProfileManager(data.db))
        self.skills_tab = SkillsTab(ProfileManager(data.db))
        self.profile_tab.profile_reset.connect(self.skills_tab.load)
        self.sections["profile"] = self._section("Profil bilgileri", "Ad soyad, üniversite ve bölüm, hedefler. "
                                                 "Fırsat eşleştirmesinde kullanılır.")
        lay.addWidget(self.profile_tab)
        self.sections["skills"] = self._section("İlgi alanları ve beceriler",
                                                "Seviyeler ve önem katsayıları uygunluk puanını etkiler.")
        lay.addWidget(self.skills_tab)

        # --- Bildirimler
        notif = Card("Bildirim tercihleri")
        self.sections["notifications"] = notif
        form = QFormLayout()
        form.setHorizontalSpacing(18)
        self.enabled = QCheckBox("Masaüstü bildirimlerini göster (yeni fırsat, son başvuru ve tahmini açılış bildirimleri)")
        self.quiet_start = QTimeEdit()
        self.quiet_end = QTimeEdit()
        for w in (self.quiet_start, self.quiet_end):
            w.setDisplayFormat("HH:mm")
            w.setFixedWidth(100)
        quiet = QHBoxLayout()
        quiet.addWidget(self.quiet_start)
        quiet.addWidget(QLabel("–"))
        quiet.addWidget(self.quiet_end)
        quiet.addStretch(1)
        self.daily_limit = QSpinBox()
        self.daily_limit.setRange(0, 100)
        self.daily_limit.setSpecialValueText("Sınırsız")
        self.min_score = QSpinBox()
        self.min_score.setRange(0, 100)
        self.min_score.setSuffix(" / 100")
        self.reminder_score = QSpinBox()
        self.reminder_score.setRange(0, 100)
        self.reminder_score.setSuffix(" / 100")
        self.reminder_hour = QSpinBox()
        self.reminder_hour.setRange(0, 23)
        self.reminder_hour.setSuffix(":00")
        for w in (self.daily_limit, self.min_score, self.reminder_score, self.reminder_hour):
            w.setFixedWidth(160)
        form.addRow("", self.enabled)
        form.addRow("Sessiz saatler", quiet)
        form.addRow("Günlük bildirim sınırı", self.daily_limit)
        form.addRow("“Çok uygun” eşiği", self.min_score)
        form.addRow("Son tarih hatırlatma eşiği", self.reminder_score)
        form.addRow("Hatırlatma saati", self.reminder_hour)
        notif.body.addLayout(form)
        hint = QLabel("Son başvuru hatırlatmaları (7, 3, 1 gün kala ve son gün) takip ettiğin başvurular ile "
                      "hatırlatma eşiğinin üstündeki fırsatlar için gönderilir. Kritik bildirimler (son gün) günlük sınıra "
                      "takılmaz.")
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        notif.body.addWidget(hint)
        cats_title = QLabel("Kategoriler")
        cats_title.setStyleSheet("font-weight: 600; margin-top: 4px;")
        notif.body.addWidget(cats_title)
        grid = QGridLayout()
        self.categories: dict[str, QCheckBox] = {}
        for i, cat in enumerate(OpportunityCategory):
            cb = QCheckBox(L.CATEGORY[cat])
            self.categories[cat.value] = cb
            grid.addWidget(cb, i // 3, i % 3)
        notif.body.addLayout(grid)
        lay.addWidget(notif)

        # --- Uygulama
        app_card = Card("Uygulama tercihleri")
        self.sections["app"] = app_card
        aform = QFormLayout()
        self.tray = QCheckBox("Pencere kapatılınca sistem tepsisine küçült (arka planda takip sürer)")
        self.autostart = QCheckBox("Windows açılışında başlat")
        if not autostart.is_supported():
            self.autostart.setEnabled(False)
            self.autostart.setToolTip("Yalnızca Windows'ta kullanılabilir.")
        self.light_theme = QCheckBox("Açık tema (kapalıysa koyu tema)")
        self.auto_update = QCheckBox("Yeni sürümleri otomatik denetle (açılışta ve günde bir)")
        aform.addRow("", self.tray)
        aform.addRow("", self.autostart)
        aform.addRow("", self.light_theme)
        aform.addRow("", self.auto_update)
        urow = QHBoxLayout()
        self.update_btn = QPushButton("Güncellemeleri denetle")
        self.update_btn.clicked.connect(self._check_updates)
        self.update_status = QLabel()
        self.update_status.setObjectName("Muted")
        self.update_status.setWordWrap(True)
        urow.addWidget(self.update_btn)
        urow.addWidget(self.update_status, 1)
        aform.addRow("", urow)
        self.info = QLabel()
        self.info.setObjectName("Muted")
        self.info.setWordWrap(True)
        aform.addRow("", self.info)
        app_card.body.addLayout(aform)
        lay.addWidget(app_card)

        save_row = QHBoxLayout()
        self.status = QLabel()
        self.status.setWordWrap(True)
        save = QPushButton("Ayarları kaydet")
        save.setObjectName("Primary")
        save.setToolTip("Bildirim ve uygulama tercihlerini kaydeder. Profil kendi düğmesiyle kaydedilir.")
        save.clicked.connect(self.save)
        save_row.addWidget(self.status, 1)
        save_row.addStretch(1)
        save_row.addWidget(save)
        lay.addLayout(save_row)

        # --- Veri kaynakları
        src = Card("Veri kaynakları")
        self.sections["sources"] = src
        sub = QLabel("Fırsatların toplandığı internet kaynakları, tarama sıklıkları ve sağlık durumları.")
        sub.setObjectName("Muted")
        sub.setWordWrap(True)
        src.body.addWidget(sub)
        self.sources = SourcesPage(data, source_manager)
        src.body.addWidget(self.sources)
        lay.addWidget(src)

        # --- Yedekleme
        backup = Card("Yedekleme")
        self.sections["backup"] = backup
        row = QHBoxLayout()
        b1 = QPushButton("Şimdi yedekle")
        b1.clicked.connect(self._backup)
        b2 = QPushButton("Yedekten geri yükle…")
        b2.clicked.connect(self._restore)
        row.addWidget(b1)
        row.addWidget(b2)
        row.addStretch(1)
        backup.body.addLayout(row)
        lay.addWidget(backup)
        lay.addStretch(1)

    def _section(self, title: str, subtitle: str) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 6, 0, 0)
        v.setSpacing(2)
        a = QLabel(title)
        a.setObjectName("SectionTitle")
        b = QLabel(subtitle)
        b.setObjectName("Muted")
        b.setWordWrap(True)
        v.addWidget(a)
        v.addWidget(b)
        self.body.addWidget(w)
        return w

    def show_section(self, key: str) -> None:
        w = self.sections.get(key)
        if w is not None:
            QTimer.singleShot(0, lambda: self.scroll_to(w))

    def refresh(self) -> None:
        self.profile_tab.load()
        self.skills_tab.load()
        self.sources.refresh()
        with self.data.db.session() as s:
            st = SettingsRepository(s).all()
        quiet = st.get("notifications.quiet_hours") or {}
        self.enabled.setChecked(bool(st["notifications.enabled"]))
        self.quiet_start.setTime(_time(quiet.get("start"), "23:00"))
        self.quiet_end.setTime(_time(quiet.get("end"), "08:00"))
        self.daily_limit.setValue(int(_num(st, "notifications.daily_limit", 10)))
        self.min_score.setValue(int(_num(st, "notifications.min_match_score", 70)))
        self.reminder_hour.setValue(int(_num(st, "notifications.reminder_hour", 9)))
        self.reminder_score.setValue(int(_num(st, "notifications.reminder_min_score", 80)))
        cats = st.get("notifications.categories") or {}
        for key, cb in self.categories.items():
            cb.setChecked(cats.get(key, True))
        self.tray.setChecked(bool(st["app.minimize_to_tray"]))
        enabled = autostart.is_enabled() if autostart.is_supported() else bool(st["app.start_with_windows"])
        self.autostart.setChecked(enabled)
        self.light_theme.setChecked(t.CURRENT == "light")
        self.auto_update.setChecked(bool(st.get("app.auto_update_check", True)))
        self.info.setText(f"Sürüm {config.APP_VERSION} · Veri klasörü: {config.DATA_DIR} · Saat dilimi: {st['timezone']}")
        self.status.clear()

    def save(self) -> None:
        if self.quiet_start.time() == self.quiet_end.time():
            quiet = {"start": None, "end": None}
        else:
            quiet = {"start": self.quiet_start.time().toString("HH:mm"), "end": self.quiet_end.time().toString("HH:mm")}
        values = {
            "notifications.enabled": self.enabled.isChecked(),
            "notifications.quiet_hours": quiet,
            "notifications.daily_limit": self.daily_limit.value(),
            "notifications.min_match_score": self.min_score.value(),
            "notifications.reminder_hour": self.reminder_hour.value(),
            "notifications.reminder_min_score": self.reminder_score.value(),
            "notifications.categories": {k: cb.isChecked() for k, cb in self.categories.items()},
            "app.minimize_to_tray": self.tray.isChecked(),
            "app.start_with_windows": self.autostart.isChecked(),
            "app.auto_update_check": self.auto_update.isChecked(),
        }
        message, ok = "Ayarlar kaydedildi.", True
        if autostart.is_supported():
            try:
                if autostart.is_enabled() != self.autostart.isChecked():
                    autostart.set_enabled(self.autostart.isChecked())
            except OSError as e:
                message, ok = f"Ayarlar kaydedildi ancak Windows başlangıç kaydı değiştirilemedi: {e}", False
        with self.data.db.session() as s:
            repo = SettingsRepository(s)
            for k, v in values.items():
                repo.set(k, v)
        from app.core.event_bus import bus

        bus.publish("settings.changed")
        self.status.setStyleSheet(f"color: {t.GREEN if ok else t.AMBER};")
        self.status.setText(message)
        theme = "light" if self.light_theme.isChecked() else "dark"
        if theme != t.CURRENT and self.window_ref is not None:
            win = self.window_ref
            QTimer.singleShot(0, lambda: win.set_theme(theme))  # arayüz yeniden kurulur

    def _check_updates(self) -> None:
        if self.window_ref is None:
            return
        self.update_btn.setEnabled(False)
        self.update_status.setText("Denetleniyor…")

        def done(message: str) -> None:
            self.update_btn.setEnabled(True)
            self.update_status.setText(message)

        self.window_ref.check_for_updates(manual=True, done=done)

    def _backup(self) -> None:
        try:
            path = self.data.db.backup(config.BACKUP_DIR)
            QMessageBox.information(self, "Yedekleme", f"Yedek alındı:\n{path}")
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Yedekleme başarısız", str(e))

    def _restore(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Yedek seç", str(config.BACKUP_DIR), "SQLite (*.db)")
        if not path:
            return
        if QMessageBox.question(self, "Geri yükle",
                                "Mevcut veriler bu yedekle değiştirilecek (önce otomatik yedek alınır). Devam edilsin mi?"
                                ) != QMessageBox.StandardButton.Yes:
            return
        try:
            safety = self.data.db.restore(Path(path), pre_restore_dir=config.BACKUP_DIR / "geri_yukleme_oncesi")
            QMessageBox.information(
                self, "Geri yükleme",
                "Yedek geri yüklendi. Bütün ekranların ve zamanlanmış işlerin güncel veriyle çalışması için "
                "uygulamayı kapatıp yeniden açın."
                + (f"\n\nGeri yükleme öncesi verilerin şuraya yedeklendi:\n{safety}" if safety else ""))
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Geri yükleme başarısız", str(e))
