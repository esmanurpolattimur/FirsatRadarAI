from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QInputDialog, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from app.collectors.source_manager import ScanSummary, SourceManager
from app.database.models import ScanStatus
from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import Notice
from app.ui.data import UIData
from app.ui.pages.tables import fill_table, make_table
from app.ui.workers import TaskThread

HEADERS = ["Kaynak", "Amaç", "Erişim", "Güven", "Durum", "Entegrasyon", "Sıklık", "Son başarılı tarama", "Son hata"]


class SourcesPage(QWidget):
    """Kaynak yönetimi paneli; Ayarlar → “Veri kaynakları” kartının içinde gösterilir."""

    def __init__(self, data: UIData, source_manager: SourceManager | None = None) -> None:
        super().__init__()
        self.data = data
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(0, 0, 0, 0)
        self.root.setSpacing(10)
        self.sm = source_manager
        self.rows = []
        self._thread: TaskThread | None = None
        self.root.addWidget(Notice(
            "“Entegrasyon: Hazır” kaynaklar otomatik taranır. “Bekliyor” olanların adaptörü henüz yazılmadı; "
            "bu kaynaklardaki ilanları “Bağlantı ekle” ile elle ekleyebilirsiniz. Kullanım koşulları "
            "otomatik toplamaya izin vermeyen kaynaklar (ör. LinkedIn) pasif tutulur; robots.txt kurallarına "
            "uyulur, CAPTCHA veya oturum duvarı aşılmaz."))

        bar = QHBoxLayout()
        self.scan_one = QPushButton("Seçili kaynağı tara")
        self.scan_one.clicked.connect(self._scan_selected)
        self.scan_all = QPushButton("Tüm kaynakları tara")
        self.scan_all.setObjectName("Primary")
        self.scan_all.clicked.connect(self._scan_all)
        self.add_link = QPushButton("Bağlantı ekle…")
        self.add_link.clicked.connect(self._add_link)
        self.status = QLabel()
        self.status.setObjectName("Muted")
        self.status.setWordWrap(True)
        bar.addWidget(self.scan_all)
        bar.addWidget(self.scan_one)
        bar.addWidget(self.add_link)
        bar.addWidget(self.status, 1)
        self.root.addLayout(bar)
        for b in (self.scan_one, self.scan_all, self.add_link):
            b.setEnabled(self.sm is not None)

        self.table = make_table(HEADERS, stretch_col=1)
        self.table.setMinimumHeight(330)
        self.root.addWidget(self.table, 1)

    def refresh(self) -> None:
        self.rows = [r for r in self.data.sources() if r.key != "manual"]
        rows = self.rows
        tz = self.data.timezone()
        fill_table(
            self.table,
            [[s.name, s.purpose, s.access_method, s.trust_level, "Aktif" if s.is_active else "Pasif",
              "Hazır" if s.integration_verified else "Bekliyor", f"{s.scan_interval_hours} saat",
              L.fmt_datetime(s.last_success_at, tz) if s.last_success_at else "—",
              (s.last_error or "—").splitlines()[0][:80]] for s in rows],
            colors=lambda r, c: (
                (t.GREEN if rows[r].is_active else t.GRAY) if c == 4 else
                (t.GREEN if rows[r].integration_verified else t.AMBER) if c == 5 else
                (t.RED if rows[r].last_error else None) if c == 8 else None),
            tooltips=lambda r, c: rows[r].url if c == 0 else (
                rows[r].terms_note if c == 4 else (rows[r].last_error if c == 8 else None)),
        )

    # ------------------------------------------------------------------ #
    def _busy(self, text: str) -> bool:
        if self._thread is not None and self._thread.isRunning():
            return False
        for b in (self.scan_one, self.scan_all, self.add_link):
            b.setEnabled(False)
        self.status.setStyleSheet("")
        self.status.setText(text)
        return True

    def _start(self, fn, text: str) -> None:
        if self.sm is None or not self._busy(text):
            return
        self._thread = TaskThread(fn, self)
        self._thread.succeeded.connect(self._done)
        self._thread.failed.connect(self._failed)
        self._thread.start()

    def _scan_selected(self) -> None:
        sel = self.table.selectionModel().selectedRows()
        if not sel:
            self.status.setText("Önce tablodan bir kaynak seçin.")
            return
        src = self.rows[sel[0].row()]
        if src.key == "tubitak_archive":
            self.status.setText("Arşiv taraması Hazırlık Merkezi ekranındaki “Geçmişi güncelle” ile yapılır.")
            return
        if not src.integration_verified:
            self.status.setText(f"{src.name} için adaptör henüz yok; bu kaynak taranamaz.")
            return
        self._start(lambda: [self.sm.run_source(src.key, force=True)], f"{src.name} taranıyor…")

    def _scan_all(self) -> None:
        self._start(self.sm.run_all, "Hazır kaynaklar taranıyor… Bu birkaç dakika sürebilir.")

    def _add_link(self) -> None:
        url, ok = QInputDialog.getText(self, "Bağlantı ekle", "İlan sayfasının adresi:", QLineEdit.EchoMode.Normal)
        if ok and url.strip():
            self._start(lambda: [self.sm.add_manual_link(url.strip())], "Bağlantı okunuyor…")

    def _done(self, summaries: list[ScanSummary]) -> None:
        self._enable()
        failed = any(s.status == ScanStatus.FAILED for s in summaries)
        self.status.setStyleSheet(f"color: {t.RED if failed else t.GREEN};")
        self.status.setText(" · ".join(s.message for s in summaries) or "Taranacak kaynak yok.")
        self.refresh()

    def _failed(self, message: str) -> None:
        self._enable()
        self.status.setStyleSheet(f"color: {t.RED};")
        self.status.setText(f"İşlem başarısız: {message}")

    def _enable(self) -> None:
        for b in (self.scan_one, self.scan_all, self.add_link):
            b.setEnabled(self.sm is not None)
