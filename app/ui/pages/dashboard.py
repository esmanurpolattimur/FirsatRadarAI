"""Ana Panel (pastel tasarım): sarı özet bloğu, pembe “kapanmak üzere” bloğu, küçük renkli bloklar.
Bütün sayılar gerçek veriden gelir."""

from __future__ import annotations

from datetime import timedelta

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget,
)

from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import (
    Card, EmptyState, Notice, OppRow, PastelBlock, PillRow, ScoreRing, ScrollPage, StarBadge, TextLabel,
    clear_layout, esc, page_header,
)
from app.ui.data import OpportunityRow, UIData

_MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım",
           "Aralık"]


def month_range(start, end) -> str:
    """Tahmin aralığını tasarımdaki gibi ay adlarıyla yazar: “Ocak–Şubat 2027”."""
    a, b = _MONTHS[start.month - 1], _MONTHS[end.month - 1]
    if (start.year, start.month) == (end.year, end.month):
        return f"{a} {end.year}"
    if start.year == end.year:
        return f"{a}–{b} {end.year}"
    return f"{a} {start.year} – {b} {end.year}"


def opp_meta(r: OpportunityRow, today) -> str:
    kind = r.subcategory or L.CATEGORY[r.category]
    if r.deadline:
        when = f"Son başvuru: {L.fmt_date(r.deadline)} ({L.days_left_text(r.deadline, today)})"
        if not r.deadline_official:
            when += " · doğrulanmadı"
    else:
        when = "Son başvuru doğrulanmadı"
    return "  •  ".join(x for x in (kind, r.organization, when) if x)


class DashboardPage(ScrollPage):
    open_opportunity = Signal(int)
    navigate = Signal(str)
    open_application = Signal(int)

    def __init__(self, data: UIData) -> None:
        super().__init__()
        self.data = data

    def refresh(self) -> None:
        from app.ai.prediction import PredictionEngine, list_predictions
        from app.applications.application_manager import ACTIVE, ApplicationManager

        clear_layout(self.body)
        d = self.data.dashboard()
        today = d.today
        profile = self.data.profile() or {}
        first = (profile.get("full_name") or "").split(" ")[0]
        self.body.addWidget(page_header(f"Merhaba{', ' + esc(first) if first else ''}! <i>Bugün neler var?</i>",
                                        "Profiline ve ilgi alanlarına göre yeni fırsatları senin için derledik."))

        # --- uyarılar
        if not (profile.get("department") or profile.get("skills") or profile.get("interests")
                or profile.get("projects")):
            block = PastelBlock(t.LAV, radius=24, margins=18)
            row = QHBoxLayout()
            msg = QLabel("<b>Profilin boş.</b> Fırsatları sana göre puanlayabilmem için bölümünü, becerilerini "
                         "ve ilgi alanlarını ekle.")
            msg.setTextFormat(Qt.TextFormat.RichText)
            msg.setWordWrap(True)
            row.addWidget(msg, 1)
            go = QPushButton("Profilimi oluştur →")
            go.setObjectName("Primary")
            go.clicked.connect(lambda: self.navigate.emit("profile"))
            row.addWidget(go)
            block.body.addLayout(row)
            self.body.addWidget(block)
        if d.demo_count:
            self.body.addWidget(Notice(f"Veritabanında {d.demo_count} DEMO kayıt var; bunlar gerçek ilan değildir."))
        if d.sources_verified == 0 or not d.recent:
            self.body.addWidget(Notice("Henüz ilan yok. Ayarlar → Veri kaynakları → “Tüm kaynakları tara” ile "
                                       "gerçek ilanları toplayın."))

        projects = profile.get("projects", [])
        ready = sum(1 for p in projects if p.get("description") and p.get("technologies"))
        manager = ApplicationManager(self.data.db, today=lambda: today)
        apps = manager.list(ACTIVE)
        new_week = self.data.count_new_since(today - timedelta(days=7))
        upcoming14 = sum(1 for r in d.upcoming_deadlines_all if (r.deadline - today).days <= 14)
        closing3 = sum(1 for r in d.upcoming_deadlines_all if (r.deadline - today).days <= 3)
        tasks = manager.upcoming_tasks(14)

        grid = QGridLayout()
        grid.setSpacing(16)
        grid.addWidget(self._hero(d, new_week, upcoming14, len(apps), projects, ready, closing3), 0, 0, 2, 1)
        grid.addWidget(self._closing(d, today), 0, 1)
        grid.addLayout(self._minis(d, tasks, today), 1, 1)
        grid.setColumnStretch(0, 5)
        grid.setColumnStretch(1, 6)
        self.body.addLayout(grid)

        # --- öne çıkan fırsatlar + tahminler
        bottom = QHBoxLayout()
        bottom.setSpacing(16)
        left = Card("Öne çıkan fırsatlar")
        if not d.top_matches:
            left.body.addWidget(EmptyState("Henüz öneri yok",
                                           "Kaynak taraması yapıldığında fırsatlar profiline göre puanlanır."))
        for r in d.top_matches:
            row = OppRow(r.title, opp_meta(r, today), r.match_score, r.has_blockers, icon=_cat_icon(r.category),
                         color=L.category_color(r.category))
            row.clicked.connect(lambda oid=r.id: self.open_opportunity.emit(oid))
            left.body.addWidget(row)
        more = QPushButton("Bütün kişisel eşleşmeler →")
        more.setObjectName("Link")
        more.clicked.connect(lambda: self.navigate.emit("for_you"))
        left.body.addWidget(more, alignment=Qt.AlignmentFlag.AlignLeft)
        left.body.addStretch(1)
        bottom.addWidget(left, 3)

        right = Card("Yaklaşan fırsat tahminleri")
        sub = QLabel("Geçmiş dönem verilerine dayalı tahmini açılışlar")
        sub.setObjectName("Muted")
        right.body.addWidget(sub)
        acc = PredictionEngine(self.data.db).accuracy().get("by_confidence", {})
        preds = list_predictions(self.data.db, horizon_days=240, today=today)[:4]
        if not preds:
            right.body.addWidget(EmptyState("Tahmin yok", "Hazırlık Merkezi'nde “Geçmişi güncelle” ile TÜBİTAK "
                                                          "arşivinden geçmiş dönemleri toplayın."))
        for p in preds:
            right.body.addWidget(self._prediction(p, acc))
        warn = QLabel("Tahminler resmî tarih değildir.")
        warn.setObjectName("Muted")
        right.body.addWidget(warn)
        link = QPushButton("Hazırlık Merkezi →")
        link.setObjectName("Link")
        link.clicked.connect(lambda: self.navigate.emit("preparation"))
        right.body.addWidget(link, alignment=Qt.AlignmentFlag.AlignLeft)
        right.body.addStretch(1)
        bottom.addWidget(right, 2)
        self.body.addLayout(bottom)

        # --- yapılacaklar (varsa)
        if tasks:
            card = PastelBlock(t.MINT, "Yapılacaklar (14 gün)")
            for task, app in tasks[:6]:
                late = task.due_date < today
                when = "Gecikti" if late else ("Bugün" if task.due_date == today else L.fmt_date(task.due_date))
                row = PillRow(task.title, app.opportunity_title, when, icon="✓",
                              icon_color=t.CORAL if late else None, solid=late)
                row.clicked.connect(lambda aid=app.id: self.open_application.emit(aid))
                card.body.addWidget(row)
            self.body.addWidget(card)
        self.body.addStretch(1)

    # ------------------------------------------------------------------ #
    def _hero(self, d, new_week: int, upcoming14: int, active_apps: int, projects: list, ready: int,
              closing3: int) -> QWidget:
        """Sarı ana blok: büyük başlık, hap kısayollar, sayılar; köşede yıldız çıkartma."""
        block = HeroBlock(t.BUTTER)
        when = L.fmt_date(d.today)
        if d.last_scan_at is not None:
            when += f" · son tarama {L.fmt_datetime(d.last_scan_at, self.data.timezone())}"
        eyebrow = QLabel(when.upper())
        eyebrow.setObjectName("Muted")
        eyebrow.setStyleSheet("font-size: 8.5pt; font-weight: 700; letter-spacing: 1px;")
        block.body.addWidget(eyebrow)
        big = QLabel(f"Bu hafta <i>{new_week} yeni</i><br>fırsat buldum")
        big.setTextFormat(Qt.TextFormat.RichText)
        big.setStyleSheet("font-size: 30pt; font-weight: 500;")
        block.body.addWidget(big)
        pills = QHBoxLayout()
        pills.setSpacing(8)
        for text, key, name in (("Sana özel", "for_you", None), ("Takvim", "calendar", None),
                                ("Fırsat keşfet →", "discover", "Ghost")):
            b = QPushButton(text)
            if name:
                b.setObjectName(name)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.navigate.emit(k))
            pills.addWidget(b)
        pills.addStretch(1)
        block.body.addLayout(pills)
        block.body.addSpacing(6)
        stats = QHBoxLayout()
        stats.setSpacing(26)
        for value, label in ((upcoming14, "tarih 14 gün içinde"), (active_apps, "aktif başvuru"),
                             (len(projects), "portföy projesi")):
            stats.addWidget(_stat(str(value), label))
        stats.addStretch(1)
        block.body.addLayout(stats)
        block.body.addStretch(1)
        health = QFrame()
        health.setObjectName("Inner")
        health.setStyleSheet("QFrame#Inner { background: #FFFFFF; border-radius: 22px; }")
        hl = QVBoxLayout(health)
        hl.setContentsMargins(16, 12, 16, 12)
        hl.setSpacing(4)
        top = QHBoxLayout()
        ht = QLabel("Kaynak sağlığı")
        ht.setStyleSheet("font-weight: 700;")
        top.addWidget(ht)
        top.addStretch(1)
        hs = QLabel(f"{d.sources_total} kaynak")
        hs.setObjectName("Muted")
        top.addWidget(hs)
        hl.addLayout(top)
        hrow = QHBoxLayout()
        hrow.setSpacing(24)
        for value, label in ((d.sources_active, "aktif"), (d.sources_verified, "doğrulanmış"),
                             (len(d.sources_unhealthy), "hata veren")):
            hrow.addWidget(_stat(str(value), label, size=18))
        hrow.addStretch(1)
        hl.addLayout(hrow)
        health.setCursor(Qt.CursorShape.PointingHandCursor)
        health.mouseReleaseEvent = lambda _e: self.navigate.emit("sources")
        block.body.addWidget(health)
        if projects and ready < len(projects):
            block.set_sticker(f"{len(projects) - ready} proje\nbilgisi\neksik", t.PINK)
        if closing3:
            block.set_sticker(f"{closing3} başvuru\n3 gün içinde\nkapanıyor", t.PINK)
        return block

    def _closing(self, d, today) -> QWidget:
        """Pembe blok: son başvurusu yaklaşanlar, hap satırlar halinde."""
        block = PastelBlock(t.PINK)
        head = QHBoxLayout()
        title = QLabel("Kapanmak üzere")
        title.setObjectName("SectionTitle")
        head.addWidget(title)
        head.addStretch(1)
        cal = QPushButton("Takvim")
        cal.clicked.connect(lambda: self.navigate.emit("calendar"))
        head.addWidget(cal)
        block.body.addLayout(head)
        rows = d.upcoming_deadlines[:4]
        if not rows:
            e = QLabel("Önümüzdeki günlerde kapanan başvuru yok.")
            e.setObjectName("Muted")
            block.body.addWidget(e)
        for i, r in enumerate(rows):
            n = (r.deadline - today).days
            right = "bugün" if n == 0 else f"{n} gün"
            row = PillRow(r.title, " · ".join(x for x in (r.organization, r.subcategory or L.CATEGORY[r.category]) if x),
                          right, icon="!" if n <= 1 else str(n), solid=i == 0,
                          icon_color=L.category_color(r.category))
            row.clicked.connect(lambda oid=r.id: self.open_opportunity.emit(oid))
            block.body.addWidget(row)
        block.body.addStretch(1)
        return block

    def _minis(self, d, tasks, today) -> QHBoxLayout:
        """Üç küçük blok: en iyi eşleşme (halka puan), sıradaki görev, son eklenen ilan."""
        lay = QHBoxLayout()
        lay.setSpacing(16)
        best = d.top_matches[0] if d.top_matches else None
        b1 = _mini(t.LAV, "En iyi eşleşme", best.title if best else "Henüz puanlanan fırsat yok",
                   "Aç →" if best else "Sana özel →")
        if best is not None and best.match_score is not None:
            b1.body.insertWidget(2, ScoreRing(best.match_score, size=64), alignment=Qt.AlignmentFlag.AlignRight)
        b1.go.clicked.connect(lambda: self.open_opportunity.emit(best.id) if best else self.navigate.emit("for_you"))
        lay.addWidget(b1, 1)
        if tasks:
            task, app = tasks[0]
            b2 = _mini(t.MINT, "Sıradaki görev", f"{task.title} · {app.opportunity_title}", "Başla →")
            b2.go.clicked.connect(lambda: self.open_application.emit(app.id))
        else:
            b2 = _mini(t.MINT, "Hazırlık", "Takibe aldığın fırsatların görevleri burada görünür.", "Başvurular →")
            b2.go.clicked.connect(lambda: self.navigate.emit("applications"))
        lay.addWidget(b2, 1)
        recent = d.recent[0] if d.recent else None
        b3 = _mini(t.PEACH, "Son eklenen", recent.title if recent else "Henüz ilan eklenmedi",
                   "İncele →" if recent else "Keşfet →")
        b3.go.clicked.connect(lambda: self.open_opportunity.emit(recent.id) if recent else self.navigate.emit("discover"))
        lay.addWidget(b3, 1)
        return lay

    @staticmethod
    def _prediction(p, acc: dict) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 4, 0, 4)
        lay.setSpacing(3)
        name = TextLabel(p.program_name)
        name.setWordWrap(True)
        name.setObjectName("CardTitle")
        lay.addWidget(name)
        rate = acc.get(p.confidence.value)
        line = QHBoxLayout()
        when = QLabel(f"Tahmini: {month_range(p.start, p.end)} · güven {L.CONFIDENCE[p.confidence].lower()}")
        when.setObjectName("Muted")
        line.addWidget(when, 1)
        pct = QLabel(f"%{rate[1]} ölçülen isabet" if rate else "isabet ölçülmedi")
        pct.setObjectName("Muted")
        line.addWidget(pct)
        lay.addLayout(line)
        bar = QProgressBar()
        bar.setTextVisible(False)
        bar.setValue(rate[1] if rate else 0)
        bar.setToolTip("Bu güven seviyesindeki tahminlerin geriye dönük testte gerçek açılış tarihini "
                       "tahmini aralığa düşürme oranı.")
        lay.addWidget(bar)
        return w


def _pill(text: str, fg: str, bg: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet(f"QLabel {{ color: {fg}; background: {bg}; padding: 7px 12px; border-radius: 14px;"
                      f" font-weight: 700; }}")
    return lbl


_CAT_ICONS = {"competition": "✦", "event": "✦", "internship": "◆", "entrepreneurship": "▲",
              "research_grant": "●", "scholarship": "★", "education": "■", "research": "■"}


def _cat_icon(category) -> str:
    return _CAT_ICONS.get(getattr(category, "value", category), "•")


def _stat(value: str, label: str, size: int = 24) -> QWidget:
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    v = QLabel(value)
    v.setStyleSheet(f"font-size: {size}pt; font-weight: 500;")
    n = QLabel(label)
    n.setObjectName("Muted")
    n.setStyleSheet("font-size: 9pt;")
    lay.addWidget(v)
    lay.addWidget(n)
    return w


def _mini(color: str, title: str, text: str, go: str) -> PastelBlock:
    block = PastelBlock(color, radius=24, margins=16)
    block.setMinimumHeight(170)
    h = QLabel(title)
    h.setStyleSheet("font-weight: 700; font-size: 11.5pt;")
    block.body.addWidget(h)
    body = TextLabel(text)
    body.setObjectName("Muted")
    body.setWordWrap(True)
    block.body.addWidget(body)
    block.body.addStretch(1)
    block.go = QPushButton(go)
    block.go.setObjectName("Link")
    block.go.setCursor(Qt.CursorShape.PointingHandCursor)
    block.body.addWidget(block.go, alignment=Qt.AlignmentFlag.AlignLeft)
    return block


class HeroBlock(PastelBlock):
    """Sarı ana blok; sağ üst köşesinde eğik yıldız çıkartma taşıyabilir."""

    def __init__(self, color: str) -> None:
        super().__init__(color, radius=30, margins=24)
        self.sticker: StarBadge | None = None

    def set_sticker(self, text: str, color: str) -> None:
        if self.sticker is not None:
            self.sticker.setParent(None)
            self.sticker.deleteLater()
        self.sticker = StarBadge(text, color, size=124, rotation=-14, font_pt=9.5, parent=self)
        self.sticker.setToolTip(text.replace("\n", " "))
        self._place()
        self.sticker.show()

    def _place(self) -> None:
        if self.sticker is not None:
            self.sticker.move(self.width() - self.sticker.width() - 18, 18)
            self.sticker.raise_()

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._place()
