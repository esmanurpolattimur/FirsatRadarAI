from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import (
    TextLabel, esc,
    Badge, Card, ClickableRow, EmptyState, Notice, StatCard, clear_layout, page_header, scroll_page,
)
from app.ui.data import DashboardData, OpportunityRow, UIData


class DashboardPage(QWidget):
    open_opportunity = Signal(int)
    navigate = Signal(str)
    open_application = Signal(int)

    def __init__(self, data: UIData) -> None:
        super().__init__()
        self.setObjectName("Page")
        self.data = data
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.content = QWidget()
        self.content.setObjectName("Page")
        self.lay = QVBoxLayout(self.content)
        self.lay.setContentsMargins(28, 22, 28, 22)
        self.lay.setSpacing(16)
        outer.addWidget(scroll_page(self.content))

    def refresh(self) -> None:
        clear_layout(self.lay)
        d = self.data.dashboard()
        self._last = d
        self.lay.addWidget(page_header("Genel bakış", f"{L.fmt_date(d.today)} · Son kaynak taraması: "
                                       f"{L.fmt_datetime(d.last_scan_at) if d.last_scan_at else 'henüz yapılmadı'}"))
        if d.demo_count:
            self.lay.addWidget(Notice(f"Veritabanında {d.demo_count} DEMO kayıt var. Bunlar gerçek ilan değildir; "
                                      "arayüzü denemek için eklenmiştir."))
        if d.sources_verified == 0:
            self.lay.addWidget(Notice("Henüz hiçbir kaynaktan gerçek veri toplanmıyor. Kaynak adaptörleri "
                                      "Aşama 4'te eklenecek."))

        stats = QGridLayout()
        stats.setSpacing(12)
        cards = [
            StatCard("Bugün bulunan yeni fırsat", str(d.new_today), t.PURPLE),
            StatCard("Açık / yaklaşan fırsat", str(d.active_opportunities), t.BLUE),
            StatCard("30 gün içinde son başvuru", str(len(d.upcoming_deadlines)), t.AMBER),
            StatCard("Devam eden başvurum", str(d.open_applications), t.GREEN,
                     f"{d.submitted_applications} gönderildi · {d.done_applications} sonuçlandı"),
        ]
        for i, c in enumerate(cards):
            stats.addWidget(c, 0, i)
        self.lay.addLayout(stats)

        grid = QGridLayout()
        grid.setSpacing(14)
        grid.addWidget(self._deadlines_card(d), 0, 0)
        grid.addWidget(self._recent_card(d), 0, 1)
        grid.addWidget(self._sources_card(d), 1, 0)
        grid.addWidget(self._coming_card(), 1, 1)
        grid.addWidget(self._tasks_card(), 2, 0, 1, 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.lay.addLayout(grid)
        self.lay.addStretch(1)

    # ------------------------------------------------------------------ #
    def _opp_row(self, r: OpportunityRow, today) -> QWidget:
        row = ClickableRow()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(8, 6, 8, 6)
        text = QVBoxLayout()
        text.setSpacing(1)
        title = TextLabel(r.title)
        title.setStyleSheet("font-weight: 600;")
        title.setWordWrap(True)
        sub = TextLabel(f"{r.organization or 'Kurum bilinmiyor'} · {L.CATEGORY[r.category]}")
        sub.setObjectName("Muted")
        text.addWidget(title)
        text.addWidget(sub)
        lay.addLayout(text, 1)
        right = QVBoxLayout()
        right.setSpacing(3)
        right.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        status_text, color = L.STATUS[r.status]
        if r.is_demo:
            right.addWidget(Badge("DEMO", t.AMBER), alignment=Qt.AlignmentFlag.AlignRight)
        right.addWidget(Badge(status_text, color), alignment=Qt.AlignmentFlag.AlignRight)
        dl = QLabel(L.days_left_text(r.deadline, today) if r.deadline else "Tarih bilinmiyor")
        dl.setObjectName("Muted")
        right.addWidget(dl, alignment=Qt.AlignmentFlag.AlignRight)
        lay.addLayout(right)
        row.clicked.connect(lambda oid=r.id: self.open_opportunity.emit(oid))
        return row

    def _deadlines_card(self, d: DashboardData) -> Card:
        card = Card("Yaklaşan son başvurular")
        if not d.upcoming_deadlines:
            card.body.addWidget(EmptyState("Yaklaşan son tarih yok",
                                           "Önümüzdeki 30 gün içinde kapanan doğrulanmış bir ilan bulunmuyor."))
        for r in d.upcoming_deadlines:
            card.body.addWidget(self._opp_row(r, d.today))
        card.body.addStretch(1)
        return card

    def _recent_card(self, d: DashboardData) -> Card:
        card = Card("Son eklenen ilanlar")
        if not d.recent:
            card.body.addWidget(EmptyState("Henüz ilan yok", "Kaynak taraması başladığında yeni ilanlar burada görünür."))
        for r in d.recent:
            card.body.addWidget(self._opp_row(r, d.today))
        card.body.addStretch(1)
        return card

    def _sources_card(self, d: DashboardData) -> Card:
        card = Card("Kaynak sağlığı")
        for label, value in (("Kayıtlı kaynak", d.sources_total), ("Aktif", d.sources_active),
                             ("Entegrasyonu doğrulanmış", d.sources_verified),
                             ("Tekrarlayan hata veren", len(d.sources_unhealthy))):
            row = QHBoxLayout()
            a = QLabel(label)
            a.setObjectName("Muted")
            b = QLabel(str(value))
            b.setStyleSheet("font-weight: 600;")
            row.addWidget(a)
            row.addStretch(1)
            row.addWidget(b)
            card.body.addLayout(row)
        for s in d.sources_unhealthy:
            card.body.addWidget(Notice(f"{s.name}: {s.consecutive_failures} başarısız tarama — {s.last_error or ''}"))
        link = ClickableRow()
        ll = QHBoxLayout(link)
        ll.setContentsMargins(8, 4, 8, 4)
        lbl = QLabel("Kaynak yönetimine git →")
        lbl.setStyleSheet(f"color: {t.BLUE};")
        ll.addWidget(lbl)
        link.clicked.connect(lambda: self.navigate.emit("sources"))
        card.body.addWidget(link)
        card.body.addStretch(1)
        return card

    def _coming_card(self) -> Card:
        d = self._last
        card = Card("Sana özel öneriler")
        if not d.top_matches:
            card.body.addWidget(EmptyState("Henüz öneri yok",
                                           "Kaynak taraması yapıldığında fırsatlar profiline göre puanlanır."))
        for r in d.top_matches:
            row = ClickableRow()
            lay = QHBoxLayout(row)
            lay.setContentsMargins(8, 6, 8, 6)
            from app.ui.pages.for_you import score_color

            sc = QLabel(f"{r.match_score:.0f}")
            sc.setFixedWidth(34)
            sc.setStyleSheet(f"color: {score_color(r.match_score or 0, r.has_blockers)}; font-size: 13pt;"
                             " font-weight: 700;")
            lay.addWidget(sc)
            text = QVBoxLayout()
            text.setSpacing(1)
            title = TextLabel(r.title)
            title.setStyleSheet("font-weight: 600;")
            title.setWordWrap(True)
            why = TextLabel((r.match.reasons[0] if r.match and r.match.reasons else L.CATEGORY[r.category]))
            why.setObjectName("Muted")
            why.setWordWrap(True)
            text.addWidget(title)
            text.addWidget(why)
            lay.addLayout(text, 1)
            row.clicked.connect(lambda oid=r.id: self.open_opportunity.emit(oid))
            card.body.addWidget(row)
        link = ClickableRow()
        ll = QHBoxLayout(link)
        ll.setContentsMargins(8, 4, 8, 4)
        lbl = QLabel("Bütün kişisel eşleşmeler →")
        lbl.setStyleSheet(f"color: {t.BLUE};")
        ll.addWidget(lbl)
        link.clicked.connect(lambda: self.navigate.emit("for_you"))
        card.body.addWidget(link)
        card.body.addStretch(1)
        return card

    def _tasks_card(self) -> Card:
        from app.applications.application_manager import ApplicationManager

        card = Card("Yapılacaklar (14 gün)")
        items = ApplicationManager(self.data.db, today=lambda: self._last.today).upcoming_tasks(14)
        if not items:
            card.body.addWidget(EmptyState("Yaklaşan görev yok",
                                           "Bir fırsatı takibe aldığında hazırlık görevleri burada listelenir."))
        today = self._last.today
        for task, app in items[:8]:
            row = ClickableRow()
            lay = QHBoxLayout(row)
            lay.setContentsMargins(8, 4, 8, 4)
            late = task.due_date < today
            when = QLabel("Gecikti" if late else ("Bugün" if task.due_date == today else L.fmt_date(task.due_date)))
            when.setFixedWidth(90)
            when.setStyleSheet(f"color: {t.RED if late else t.AMBER if task.due_date == today else t.TEXT_MUTED};"
                               " font-weight: 600;")
            text = QLabel(f"{esc(task.title)} — <span style='color:{t.TEXT_MUTED}'>{esc(app.opportunity_title)}</span>")
            text.setWordWrap(True)
            lay.addWidget(when)
            lay.addWidget(text, 1)
            row.clicked.connect(lambda aid=app.id: self.open_application.emit(aid))
            card.body.addWidget(row)
        if len(items) > 8:
            more = QLabel(f"… ve {len(items) - 8} görev daha (Başvurularım)")
            more.setObjectName("Muted")
            card.body.addWidget(more)
        card.body.addStretch(1)
        return card
