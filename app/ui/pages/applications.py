from __future__ import annotations

from app.ui import labels as L
from app.ui.components.widgets import Card, EmptyState
from app.ui.data import UIData
from app.ui.pages.base import Page
from app.ui.pages.tables import fill_table, make_table

HEADERS = ["Fırsat", "Durum", "Son başvuru", "Görevler", "Son güncelleme"]


class ApplicationsPage(Page):
    title = "Başvurularım"
    subtitle = ("Takip ettiğin başvurular ve hazırlık görevleri. “Başvuru yapıldı” durumu yalnızca "
                "senin onayınla işaretlenir.")

    def __init__(self, data: UIData) -> None:
        super().__init__(data)
        self.table = make_table(HEADERS)
        self.root.addWidget(self.table, 1)
        self.empty = Card()
        self.empty.body.addWidget(EmptyState(
            "Henüz takip edilen başvuru yok",
            "Fırsat detayından başvuru takibi başlatma ve görev ekleme Aşama 7'de eklenecek."))
        self.root.addWidget(self.empty)
        self.root.addStretch(0)

    def refresh(self) -> None:
        rows = self.data.applications()
        tz = self.data.timezone()
        fill_table(self.table, [[a.opportunity_title, L.APPLICATION[a.status], L.fmt_date(a.deadline),
                                 f"{a.tasks_done}/{a.tasks_total}", L.fmt_datetime(a.updated_at, tz)] for a in rows])
        self.table.setVisible(bool(rows))
        self.empty.setVisible(not rows)
