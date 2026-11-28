"""Sana Özel (tasarım: firsat_radar_ui.py → personal): profil özeti + gerekçeli eşleşmeler (bölüm 6.3)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton, QSpinBox, QVBoxLayout,
    QWidget,
)

from app.database.models import OpportunityCategory as C
from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import (
    Badge, Card, EmptyState, LinkLabel, Notice, OppRow, ScrollPage, TextLabel, clear_layout, esc, page_header,
    score_colors,
)
from app.ui.data import OpportunityRow, UIData
from app.ui.pages.dashboard import opp_meta

CATEGORY_FILTERS = [
    ("Bütün kategoriler", None),
    ("Hackathon ve yarışmalar", [C.COMPETITION, C.EVENT]),
    ("Staj ve kariyer", [C.INTERNSHIP]),
    ("Girişimcilik ve destekler", [C.ENTREPRENEURSHIP, C.RESEARCH_GRANT]),
    ("Eğitim, burs, araştırma", [C.EDUCATION, C.SCHOLARSHIP, C.RESEARCH]),
]


def score_color(score: float, blocked: bool) -> str:
    return score_colors(score, blocked)[0]


def profile_completeness(p: dict) -> tuple[int, list[str]]:
    """Eşleştirmeyi etkileyen profil alanlarının doluluk oranı ve eksikler."""
    checks = [
        ("Ad soyad", bool(p.get("full_name"))), ("Bölüm", bool(p.get("department"))),
        ("Sınıf", bool(p.get("grade"))), ("Şehir", bool(p.get("city"))),
        ("Kariyer hedefleri", bool(p.get("career_goals"))), ("En az 5 beceri", len(p.get("skills", [])) >= 5),
        ("En az 3 ilgi alanı", len(p.get("interests", [])) >= 3),
    ]
    for pr in p.get("projects", []):
        checks.append((f"{pr['name']}: açıklama", bool(pr.get("description"))))
        checks.append((f"{pr['name']}: teknolojiler", bool(pr.get("technologies"))))
    done = sum(ok for _, ok in checks)
    return round(100 * done / len(checks)), [name for name, ok in checks if not ok]


class MatchCard(Card):
    open_detail = Signal(int)
    track = Signal(int)

    def __init__(self, r: OpportunityRow, today) -> None:
        super().__init__()
        m = r.match
        badges = [Badge(*L.STATUS[r.status]), Badge(*L.VERIFICATION[r.verification])]
        badges += [Badge(f"Proje: {name}", t.PURPLE) for name in (m.related_projects if m else [])[:3]]
        head = OppRow(r.title, opp_meta(r, today), r.match_score, r.has_blockers, badges=badges)
        head.setObjectName("Plain")
        head.setStyleSheet("QFrame#Plain { border: none; background: transparent; }")
        head.clicked.connect(lambda: self.open_detail.emit(r.id))
        self.body.addWidget(head)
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
        track = QPushButton("Takibe al")
        track.setObjectName("Primary")
        track.setToolTip("Başvuru Takibi'ne hazırlık görevleriyle ekler.")
        track.clicked.connect(lambda: self.track.emit(r.id))
        detail = QPushButton("Ayrıntılar ve puan dökümü")
        detail.clicked.connect(lambda: self.open_detail.emit(r.id))
        actions.addWidget(track)
        actions.addWidget(detail)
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


class ForYouPage(ScrollPage):
    open_opportunity = Signal(int)
    open_application = Signal(int)
    navigate = Signal(str)

    def __init__(self, data: UIData, app_manager=None) -> None:
        super().__init__()
        self.data = data
        self.app_manager = app_manager
        self.body.addWidget(page_header(
            "Sana Özel Fırsatlar",
            "Becerilerin ve proje portföyünle eşleştirilen fırsatlar. Puanlar ilan metninden çıkarılan "
            "bilgilere dayanır; başvurmadan önce şartları resmî ilandan doğrula."))
        self.profile_card = Card()
        self.body.addWidget(self.profile_card)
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
        for w in (self.category, self.min_score, self.include_inactive):
            bar.addWidget(w)
        bar.addStretch(1)
        bar.addWidget(self.count)
        self.body.addLayout(bar)
        self.category.currentIndexChanged.connect(self.refresh)
        self.min_score.valueChanged.connect(self.refresh)
        self.include_inactive.toggled.connect(self.refresh)
        self.list = QVBoxLayout()
        self.list.setSpacing(12)
        self.body.addLayout(self.list)
        self.body.addStretch(1)

    def _render_profile(self) -> None:
        clear_layout(self.profile_card.body)
        p = self.data.profile() or {}
        interests = " • ".join(p.get("interests", [])[:6]) or "İlgi alanı eklenmemiş"
        skills = ", ".join(n for n, _ in p.get("skills", [])[:10]) or "Beceri eklenmemiş"
        a = TextLabel(interests)
        a.setObjectName("CardTitle")
        a.setWordWrap(True)
        b = TextLabel(skills)
        b.setObjectName("Muted")
        b.setWordWrap(True)
        self.profile_card.body.addWidget(a)
        self.profile_card.body.addWidget(b)
        pct, missing = profile_completeness(p)
        bar = QProgressBar()
        bar.setTextVisible(False)
        bar.setValue(pct)
        pct_label = QLabel(f"Profil tamamlanma %{pct}")
        pct_label.setObjectName("Muted")
        bar.setToolTip("Eksik: " + ", ".join(missing[:12]) if missing else "Profil tam")
        row = QHBoxLayout()
        row.addWidget(pct_label)
        row.addWidget(bar, 1)
        edit = QPushButton("Profili güçlendir")
        edit.clicked.connect(lambda: self.navigate.emit("profile"))
        row.addWidget(edit)
        self.profile_card.body.addLayout(row)

    def refresh(self) -> None:
        self._render_profile()
        clear_layout(self.list)
        rows = self.data.for_you(include_inactive=self.include_inactive.isChecked(),
                                 category=self.category.currentData(), min_score=self.min_score.value(), limit=40)
        self.count.setText(f"{len(rows)} fırsat" + (" (ilk 40)" if len(rows) >= 40 else ""))
        if not rows:
            card = Card()
            card.body.addWidget(EmptyState(
                "Bu filtrelerle eşleşen fırsat yok",
                "Puan eşiğini düşürmeyi deneyin. Hiç fırsat yoksa Ayarlar → Veri kaynakları'ndan tarama yapın."))
            self.list.addWidget(card)
        today = self.data.today()
        for r in rows:
            card = MatchCard(r, today)
            card.open_detail.connect(self.open_opportunity.emit)
            card.track.connect(self._track)
            self.list.addWidget(card)

    def _track(self, opportunity_id: int) -> None:
        if self.app_manager is None:
            return
        app_id = self.app_manager.find_for_opportunity(opportunity_id) or self.app_manager.track(opportunity_id)
        self.open_application.emit(app_id)
