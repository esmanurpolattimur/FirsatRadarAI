"""Sana özel: gerekçeli uygunluk puanına göre sıralı fırsatlar (bölüm 6.3)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from app.database.models import OpportunityCategory as C
from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import (
    TextLabel, esc,
    Badge, Card, EmptyState, LinkLabel, Notice, clear_layout, page_header, scroll_page,
)
from app.ui.data import OpportunityRow, UIData

CATEGORY_FILTERS = [
    ("Bütün kategoriler", None),
    ("Yarışma / Hackathon", [C.COMPETITION, C.EVENT]),
    ("Staj / Kariyer", [C.INTERNSHIP]),
    ("Girişimcilik ve destekler", [C.ENTREPRENEURSHIP, C.RESEARCH_GRANT]),
    ("Eğitim, burs, araştırma", [C.EDUCATION, C.SCHOLARSHIP, C.RESEARCH]),
]


def score_color(score: float, blocked: bool) -> str:
    if blocked:
        return t.RED
    if score >= 75:
        return t.GREEN
    if score >= 55:
        return t.BLUE
    return t.GRAY


class ScoreBadge(QLabel):
    def __init__(self, score: float, blocked: bool) -> None:
        super().__init__(f"{score:.0f}")
        color = score_color(score, blocked)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedSize(54, 54)
        self.setToolTip("Uygunluk puanı (0–100)" + (" — zorunlu şart engeli var" if blocked else ""))
        self.setStyleSheet(f"QLabel {{ border: 3px solid {color}; border-radius: 27px; color: {color};"
                           f" font-size: 15pt; font-weight: 700; }}")


class MatchCard(Card):
    open_detail = Signal(int)
    track = Signal(int)

    def __init__(self, r: OpportunityRow, today) -> None:
        super().__init__()
        m = r.match
        top = QHBoxLayout()
        top.setSpacing(14)
        top.addWidget(ScoreBadge(r.match_score or 0, r.has_blockers), alignment=Qt.AlignmentFlag.AlignTop)
        head = QVBoxLayout()
        head.setSpacing(3)
        title = TextLabel(r.title)
        title.setWordWrap(True)
        title.setStyleSheet("font-size: 11pt; font-weight: 600;")
        head.addWidget(title)
        meta = TextLabel(f"{r.organization or 'Kurum bilinmiyor'} · {L.CATEGORY[r.category]} · "
                      + (f"Son başvuru {L.fmt_date(r.deadline)} ({L.days_left_text(r.deadline, today)})"
                         if r.deadline else "Son başvuru tarihi doğrulanmadı"))
        meta.setObjectName("Muted")
        meta.setWordWrap(True)
        head.addWidget(meta)
        badges = QHBoxLayout()
        badges.setSpacing(6)
        st, sc = L.STATUS[r.status]
        vt, vc = L.VERIFICATION[r.verification]
        badges.addWidget(Badge(st, sc))
        badges.addWidget(Badge(vt, vc))
        for name in (m.related_projects if m else [])[:3]:
            badges.addWidget(Badge(f"Proje: {name}", t.PURPLE))
        badges.addStretch(1)
        head.addLayout(badges)
        top.addLayout(head, 1)
        self.body.addLayout(top)

        if m and m.blockers:
            for b in m.blockers:
                self.body.addWidget(Notice("Engel: " + b))
        if m:
            cols = QGridLayout()
            cols.setHorizontalSpacing(18)
            cols.addWidget(self._list("Neden uygun?", m.reasons[:4], t.GREEN), 0, 0)
            cols.addWidget(self._list("Eksikler", m.gaps[:4], t.AMBER), 0, 1)
            cols.setColumnStretch(0, 1)
            cols.setColumnStretch(1, 1)
            self.body.addLayout(cols)
            if m.recommendation:
                rec = QLabel(f"<b>Öneri:</b> {esc(m.recommendation)}")
                rec.setWordWrap(True)
                rec.setTextFormat(Qt.TextFormat.RichText)
                self.body.addWidget(rec)

        actions = QHBoxLayout()
        detail = QPushButton("Ayrıntılar ve puan dökümü")
        detail.clicked.connect(lambda: self.open_detail.emit(r.id))
        actions.addWidget(detail)
        track = QPushButton("Takibe al")
        track.setToolTip("Başvurularım'a hazırlık görevleriyle ekler.")
        track.clicked.connect(lambda: self.track.emit(r.id))
        actions.addWidget(track)
        actions.addWidget(LinkLabel(r.primary_url, "İlanı aç ↗"))
        actions.addStretch(1)
        self.body.addLayout(actions)

    @staticmethod
    def _list(title: str, items: list[str], color: str) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(3)
        h = QLabel(title)
        h.setStyleSheet(f"color: {color}; font-weight: 600;")
        lay.addWidget(h)
        if not items:
            e = QLabel("—")
            e.setObjectName("Muted")
            lay.addWidget(e)
        for it in items:
            lbl = TextLabel("• " + it)
            lbl.setWordWrap(True)
            lay.addWidget(lbl)
        lay.addStretch(1)
        return w


class ForYouPage(QWidget):
    open_opportunity = Signal(int)
    open_application = Signal(int)

    def __init__(self, data: UIData, app_manager=None) -> None:
        super().__init__()
        self.setObjectName("Page")
        self.data = data
        self.app_manager = app_manager
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 8)
        outer.setSpacing(10)
        outer.addWidget(page_header(
            "Sana özel",
            "Profiline, becerilerine ve projelerine göre puanlanmış fırsatlar. Puanlar ilan metninden "
            "çıkarılan bilgilere dayanır; başvurmadan önce şartları resmî ilandan doğrula."))
        bar = QHBoxLayout()
        self.category = QComboBox()
        for label, cats in CATEGORY_FILTERS:
            self.category.addItem(label, cats)
        self.min_score = QSpinBox()
        self.min_score.setRange(0, 100)
        self.min_score.setSingleStep(5)
        self.min_score.setValue(50)
        self.min_score.setPrefix("En az ")
        self.min_score.setSuffix(" puan")
        self.include_inactive = QCheckBox("Kapanan ve şartları uymayanları da göster")
        self.count = QLabel()
        self.count.setObjectName("Muted")
        for w in (self.category, self.min_score):
            bar.addWidget(w)
        bar.addWidget(self.include_inactive)
        bar.addStretch(1)
        bar.addWidget(self.count)
        outer.addLayout(bar)
        self.category.currentIndexChanged.connect(self.refresh)
        self.min_score.valueChanged.connect(self.refresh)
        self.include_inactive.toggled.connect(self.refresh)

        self.content = QWidget()
        self.content.setObjectName("Page")
        self.list = QVBoxLayout(self.content)
        self.list.setContentsMargins(0, 4, 8, 14)
        self.list.setSpacing(12)
        outer.addWidget(scroll_page(self.content), 1)

    def refresh(self) -> None:
        clear_layout(self.list)
        rows = self.data.for_you(include_inactive=self.include_inactive.isChecked(),
                                 category=self.category.currentData(), min_score=self.min_score.value(), limit=40)
        self.count.setText(f"{len(rows)} fırsat" + (" (ilk 40)" if len(rows) >= 40 else ""))
        if not rows:
            card = Card()
            card.body.addWidget(EmptyState(
                "Bu filtrelerle eşleşen fırsat yok",
                "Puan eşiğini düşürmeyi deneyin. Hiç fırsat yoksa önce Kaynak yönetimi ekranından tarama yapın."))
            self.list.addWidget(card)
        today = self.data.today()
        for r in rows:
            card = MatchCard(r, today)
            card.open_detail.connect(self.open_opportunity.emit)
            card.track.connect(self._track)
            self.list.addWidget(card)
        self.list.addStretch(1)

    def _track(self, opportunity_id: int) -> None:
        if self.app_manager is None:
            return
        app_id = self.app_manager.find_for_opportunity(opportunity_id) or self.app_manager.track(opportunity_id)
        self.open_application.emit(app_id)
