from __future__ import annotations

from PySide6.QtWidgets import QFileDialog, QFormLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton

import config
from app.database.repository import SettingsRepository
from app.ui.components.widgets import Card
from app.ui.data import UIData
from app.ui.pages.base import Page


class SettingsPage(Page):
    title = "Ayarlar"
    subtitle = "Uygulama ve veri ayarları. Bildirim ve profil ayarlarının düzenlenmesi sonraki aşamalarda eklenecek."

    def __init__(self, data: UIData) -> None:
        super().__init__(data)
        self.info = Card("Uygulama")
        self.form = QFormLayout()
        self.info.body.addLayout(self.form)
        self.root.addWidget(self.info)

        backup = Card("Yedekleme")
        row = QHBoxLayout()
        b1 = QPushButton("Şimdi yedekle")
        b1.setObjectName("Primary")
        b1.clicked.connect(self._backup)
        b2 = QPushButton("Yedekten geri yükle…")
        b2.clicked.connect(self._restore)
        row.addWidget(b1)
        row.addWidget(b2)
        row.addStretch(1)
        backup.body.addLayout(row)
        self.root.addWidget(backup)
        self.root.addStretch(1)

    def refresh(self) -> None:
        while self.form.rowCount():
            self.form.removeRow(0)
        with self.data.db.session() as s:
            st = SettingsRepository(s).all()
        quiet = st["notifications.quiet_hours"]
        for k, v in (("Sürüm", config.APP_VERSION), ("Veri klasörü", str(config.DATA_DIR)),
                     ("Saat dilimi", st["timezone"]),
                     ("Pencere kapatılınca tepsiye küçült", "Açık" if st["app.minimize_to_tray"] else "Kapalı"),
                     ("Windows ile başlat", "Açık" if st["app.start_with_windows"] else "Kapalı"),
                     ("Sessiz saatler", f"{quiet['start']} – {quiet['end']}"),
                     ("Günlük bildirim sınırı", str(st["notifications.daily_limit"])),
                     ("Bildirim için en düşük uygunluk", f"{st['notifications.min_match_score']}/100")):
            key = QLabel(k)
            key.setObjectName("Muted")
            val = QLabel(v)
            val.setWordWrap(True)
            self.form.addRow(key, val)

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
            from pathlib import Path

            self.data.db.restore(Path(path))
            QMessageBox.information(self, "Geri yükleme", "Yedek geri yüklendi.")
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Geri yükleme başarısız", str(e))
