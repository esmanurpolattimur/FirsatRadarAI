"""Ayarlar: bildirimler (bölüm 8.3), uygulama davranışı, yedekleme."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QTime
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton, QSpinBox,
    QTimeEdit,
)

import config
from app.core import autostart
from app.database.models import OpportunityCategory
from app.database.repository import SettingsRepository
from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import Card, scroll_page
from app.ui.data import UIData
from app.ui.pages.base import Page


def _num(st: dict, key: str, default):
    value = st.get(key)
    return default if value is None else value  # 0 geçerli bir değerdir


def _time(value: str | None, default: str) -> QTime:
    t_ = QTime.fromString(value or default, "HH:mm")
    return t_ if t_.isValid() else QTime.fromString(default, "HH:mm")


class SettingsPage(Page):
    title = "Ayarlar"
    subtitle = "Bildirim, uygulama ve veri ayarları."

    def __init__(self, data: UIData) -> None:
        super().__init__(data)
        from PySide6.QtWidgets import QVBoxLayout, QWidget

        content = QWidget()
        content.setObjectName("Page")
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(14)

        # --- Bildirimler
        notif = Card("Bildirimler")
        form = QFormLayout()
        form.setHorizontalSpacing(18)
        self.enabled = QCheckBox("Masaüstü bildirimlerini göster")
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
        app_card = Card("Uygulama")
        aform = QFormLayout()
        self.tray = QCheckBox("Pencere kapatılınca sistem tepsisine küçült (arka planda takip sürer)")
        self.autostart = QCheckBox("Windows açılışında başlat")
        if not autostart.is_supported():
            self.autostart.setEnabled(False)
            self.autostart.setToolTip("Yalnızca Windows'ta kullanılabilir.")
        aform.addRow("", self.tray)
        aform.addRow("", self.autostart)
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
        save.clicked.connect(self.save)
        save_row.addWidget(self.status, 1)
        save_row.addStretch(1)
        save_row.addWidget(save)
        lay.addLayout(save_row)

        # --- Yedekleme
        backup = Card("Yedekleme")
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
        self.root.addWidget(scroll_page(content), 1)

    def refresh(self) -> None:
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
