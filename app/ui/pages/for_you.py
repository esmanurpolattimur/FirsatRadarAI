"""Sana Özel (pastel tasarım): vitrin, profil özeti ve kategori renginde gerekçeli eşleşmeler (bölüm 6.3)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QLabel, QProgressBar, QPushButton, QSpinBox, QVBoxLayout,
    QWidget,
)

from app.database.models import OpportunityCategory as C
from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import (
    Card, EmptyState, LinkLabel, PastelBlock, ScoreStar, ScrollPage, TextLabel, clear_layout, esc, score_colors,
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
        ("Öğrenim seviyesi", bool(p.get("education_level"))), ("Şehir", bool(p.get("city"))),
        ("Kariyer hedefleri", bool(p.get("career_goals"))), ("En az 5 beceri", len(p.get("skills", [])) >= 5),
        ("En az 3 ilgi alanı", len(p.get("interests", [])) >= 3),
    ]
    for pr in p.get("projects", []):
        checks.append((f"{pr['name']}: açıklama", bool(pr.get("description"))))
        checks.append((f"{pr['name']}: teknolojiler", bool(pr.get("technologies"))))
    done = sum(ok for _, ok in checks)
    return round(100 * done / len(checks)), [name for name, ok in checks if not ok]


class MatchCard(PastelBlock):
    """Kategori renginde fırsat kartı: beyaz yıldız içinde puan, gerekçeler hap etiketlerde."""

    open_detail = Signal(int)
    track = Signal(int)

    def __init__(self, r: OpportunityRow, today) -> None:
        super().__init__(L.category_color(r.category), radius=28, margins=20)
        m = r.match
        head = QHBoxLayout()
        head.setSpacing(16)
        star = ScoreStar(r.match_score, r.has_blockers, size=78, color=t.CORAL if r.has_blockers else "#FFFFFF")
        head.addWidget(star, alignment=Qt.AlignmentFlag.AlignTop)
        info = QVBoxLayout()
        info.setSpacing(3)
        title = TextLabel(r.title)
        title.setWordWrap(True)
        title.setStyleSheet("font-size: 15pt; font-weight: 600;")
        title.setCursor(Qt.CursorShape.PointingHandCursor)
        title.mouseReleaseEvent = lambda _e: self.open_detail.emit(r.id)
        info.addWidget(title)
        meta = TextLabel(opp_meta(r, today))
        meta.setObjectName("Muted")
        meta.setWordWrap(True)
        info.addWidget(meta)
        tags = QHBoxLayout()
        tags.setSpacing(6)
        names = [L.STATUS[r.status][0], L.VERIFICATION[r.verification][0]]
        names += [f"Proje: {n}" for n in (m.related_projects if m else [])[:3]]
        for n in names:
            tags.addWidget(_tag(n))
        tags.addStretch(1)
        info.addLayout(tags)
        head.addLayout(info, 1)
        self.body.addLayout(head)
        if m and m.blockers:
            for b in m.blockers:
                self.body.addWidget(_chip("Engel: " + b, strong=True))
        if m:
            cols = QHBoxLayout()
            cols.setSpacing(14)
            cols.addLayout(self._list("Neden uygun?", ["✓  " + x for x in m.reasons[:3]], strong=True), 1)
            cols.addLayout(self._list("Eksikler", m.gaps[:3], strong=False), 1)
            self.body.addLayout(cols)
            if m.recommendation:
                rec = QLabel(f"<b>Öneri:</b> {esc(m.recommendation)}")
                rec.setWordWrap(True)
                rec.setTextFormat(Qt.TextFormat.RichText)
                self.body.addWidget(rec)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        track = QPushButton("Takibe al")
        track.setObjectName("Primary")
        track.setToolTip("Başvuru Takibi'ne hazırlık görevleriyle ekler.")
        track.clicked.connect(lambda: self.track.emit(r.id))
        detail = QPushButton("Ayrıntılar ve puan dökümü")
        detail.clicked.connect(lambda: self.open_detail.emit(r.id))
        actions.addWidget(track)
        actions.addWidget(detail)
        actions.addSpacing(6)
        actions.addWidget(LinkLabel(r.primary_url, "İlanı aç ↗", color=t.ON_PASTEL))
        actions.addStretch(1)
        self.body.addLayout(actions)

    @staticmethod
    def _list(title: str, items: list[str], strong: bool) -> QVBoxLayout:
        lay = QVBoxLayout()
        lay.setSpacing(5)
        h = QLabel(title)
        h.setStyleSheet("font-weight: 700;")
        lay.addWidget(h)
        if not items:
            e = QLabel("—")
            e.setObjectName("Muted")
            lay.addWidget(e)
        for it in items:
            lay.addWidget(_chip(it, strong))
        lay.addStretch(1)
        return lay


def _tag(text: str) -> QLabel:
    lbl = TextLabel(text)
    lbl.setStyleSheet(f"QLabel {{ background: rgba(255,255,255,170); color: {t.ON_PASTEL}; border-radius: 10px;"
                      f" padding: 4px 11px; font-size: 8.5pt; font-weight: 700; }}")
    return lbl


def _chip(text: str, strong: bool) -> QLabel:
    lbl = TextLabel(text)
    lbl.setWordWrap(True)
    alpha = 165 if strong else 85
    lbl.setStyleSheet(f"QLabel {{ background: rgba(255,255,255,{alpha}); color: {t.ON_PASTEL}; border-radius: 14px;"
                      f" padding: 6px 12px; }}")
    return lbl


class Showcase(QWidget):
    """Sayfa başındaki vitrin: solda büyük başlık, sağda en iyi eşleşmeler eğik pastel kartlar halinde
    (tasarımdaki “Activities just for your taste” ekranı). Kartlara tıklanınca fırsat açılır."""

    open_opportunity = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumHeight(250)
        self.items: list[tuple[int, str, str, str]] = []   # (id, başlık, tarih yazısı, renk)
        self._hit: list[tuple[object, int]] = []
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_items(self, items: list[tuple[int, str, str, str]]) -> None:
        self.items = items[:3]
        self.update()

    def paintEvent(self, _e) -> None:  # noqa: N802
        from PySide6.QtCore import QPointF, QRectF
        from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QTransform

        from app.ui.components.widgets import scallop_path

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        bg = QPainterPath()
        bg.addRoundedRect(QRectF(0, 0, w, h), 28, 28)
        p.fillPath(bg, QColor(t.SURFACE))
        p.setClipPath(bg)
        # dekor: lila daire, pembe yıldız
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(t.LAV))
        p.drawEllipse(QPointF(w * 0.56, h + 30), 120, 120)
        p.setBrush(QColor(t.PINK))
        p.drawPath(scallop_path(QPointF(w - 70, 54), 46))
        ink = QColor(t.ON_PASTEL)
        f = QFont(t.FONT_NAME)
        f.setPointSizeF(9)
        f.setWeight(QFont.Weight.Bold)
        p.setFont(f)
        p.setPen(ink)
        p.drawText(QRectF(w - 116, 8, 92, 92), int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
                   f"{len(self.items)} öneri\nhazır" if self.items else "Öneri\nyok")
        # başlık
        p.setPen(QColor(t.TITLE))
        f = QFont(t.FONT_NAME)
        f.setPointSizeF(30)
        f.setWeight(QFont.Weight.Medium)
        p.setFont(f)
        p.drawText(QPointF(28, 66), "Fırsatlar")
        fi = QFont(f)
        fi.setItalic(True)
        fi.setWeight(QFont.Weight.Normal)
        p.setFont(fi)
        p.drawText(QPointF(28, 112), "tam sana")
        p.setFont(f)
        p.drawText(QPointF(28, 158), "göre")
        # eğik kartlar
        self._hit = []
        cw, ch = 210.0, 150.0
        spots = [(w * 0.40, 40, -9), (w * 0.40 + 190, 70, 7), (w * 0.40 + 380, 36, -4)]
        tf = QFont(t.FONT_NAME)
        tf.setPointSizeF(13)
        tf.setWeight(QFont.Weight.DemiBold)
        sf = QFont(t.FONT_NAME)
        sf.setPointSizeF(9.5)
        for (oid, title, when, color), (x, y, rot) in zip(self.items, spots):
            if x + cw * 0.6 > w - 120:
                break
            tr = QTransform()
            tr.translate(x + cw / 2, y + ch / 2)
            tr.rotate(rot)
            tr.translate(-cw / 2, -ch / 2)
            p.save()
            p.setTransform(tr)
            card = QPainterPath()
            card.addRoundedRect(QRectF(0, 0, cw, ch), 24, 24)
            p.fillPath(card, QColor(color))
            p.setPen(ink)
            p.setFont(tf)
            p.drawText(QRectF(16, 14, cw - 32, ch - 50), int(Qt.TextFlag.TextWordWrap), title)
            p.setFont(sf)
            p.drawText(QRectF(16, ch - 34, cw - 32, 22), int(Qt.AlignmentFlag.AlignLeft), when)
            p.restore()
            self._hit.append((tr.map(card), oid))
        p.end()

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        from PySide6.QtCore import QPointF

        pos = QPointF(e.position())
        for path, oid in reversed(self._hit):
            if path.contains(pos):
                self.open_opportunity.emit(oid)
                return


class ForYouPage(ScrollPage):
    open_opportunity = Signal(int)
    open_application = Signal(int)
    navigate = Signal(str)

    def __init__(self, data: UIData, app_manager=None) -> None:
        super().__init__()
        self.data = data
        self.app_manager = app_manager
        self.showcase = Showcase()
        self.showcase.open_opportunity.connect(self.open_opportunity.emit)
        self.body.addWidget(self.showcase)
        hint = QLabel("Becerilerin ve proje portföyünle eşleştirilen fırsatlar. Puanlar ilan metninden çıkarılan "
                      "bilgilere dayanır; başvurmadan önce şartları resmî ilandan doğrula.")
        hint.setObjectName("PageSubtitle")
        hint.setWordWrap(True)
        self.body.addWidget(hint)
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
        p = self.data.profile() or {}
        if not rows and not (p.get("department") or p.get("skills") or p.get("interests") or p.get("projects")):
            card = PastelBlock(t.LAV, radius=24, margins=20)
            card.body.addWidget(EmptyState(
                "Önce profilini oluştur",
                "Uygunluk puanları senin bölümüne, becerilerine, ilgi alanlarına ve projelerine göre hesaplanır."))
            go = QPushButton("Profilimi oluştur →")
            go.setObjectName("Primary")
            go.clicked.connect(lambda: self.navigate.emit("profile"))
            card.body.addWidget(go, alignment=Qt.AlignmentFlag.AlignCenter)
            self.list.addWidget(card)
        elif not rows:
            card = Card()
            card.body.addWidget(EmptyState(
                "Bu filtrelerle eşleşen fırsat yok",
                "Puan eşiğini düşürmeyi deneyin. Hiç fırsat yoksa Ayarlar → Veri kaynakları'ndan tarama yapın."))
            self.list.addWidget(card)
        today = self.data.today()
        self.showcase.set_items([(r.id, r.title, L.fmt_date(r.deadline) if r.deadline else "Tarih bilinmiyor",
                                  L.category_color(r.category)) for r in rows[:3]])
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
