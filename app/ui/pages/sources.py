from __future__ import annotations

from app.ui import labels as L
from app.ui import theme as t
from app.ui.data import UIData
from app.ui.pages.base import Page
from app.ui.pages.tables import fill_table, make_table
from app.ui.components.widgets import Notice

HEADERS = ["Kaynak", "Amaç", "Erişim", "Güven", "Durum", "Entegrasyon", "Sıklık", "Son başarılı tarama", "Son hata"]


class SourcesPage(Page):
    title = "Kaynak yönetimi"
    subtitle = "Fırsatların toplandığı internet kaynakları, tarama sıklıkları ve sağlık durumları."

    def __init__(self, data: UIData) -> None:
        super().__init__(data)
        self.root.addWidget(Notice(
            "“Entegrasyon: Bekliyor” olan kaynaklardan henüz veri toplanmıyor. Adaptörler Aşama 4'te yazılıp "
            "gerçek veriyle test edildikçe “Doğrulandı” olur. Kullanım koşulları otomatik toplamaya izin "
            "vermeyen kaynaklar (ör. LinkedIn) pasif tutulur."))
        self.table = make_table(HEADERS, stretch_col=1)
        self.root.addWidget(self.table, 1)

    def refresh(self) -> None:
        rows = self.data.sources()
        tz = self.data.timezone()
        fill_table(
            self.table,
            [[s.name, s.purpose, s.access_method, s.trust_level, "Aktif" if s.is_active else "Pasif",
              "Doğrulandı" if s.integration_verified else "Bekliyor", f"{s.scan_interval_hours} saat",
              L.fmt_datetime(s.last_success_at, tz) if s.last_success_at else "—",
              s.last_error or "—"] for s in rows],
            colors=lambda r, c: (
                (t.GREEN if rows[r].is_active else t.GRAY) if c == 4 else
                (t.GREEN if rows[r].integration_verified else t.AMBER) if c == 5 else
                (t.RED if rows[r].last_error else None) if c == 8 else None),
            tooltips=lambda r, c: rows[r].url if c == 0 else (rows[r].terms_note if c == 4 else None),
        )
