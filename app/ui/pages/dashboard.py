"""Ana Panel (tasarım: firsat_radar_ui.py → dashboard). Bütün sayılar gerçek veriden gelir."""

from __future__ import annotations

from datetime import timedelta

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget,
)

from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import (
    Card, EmptyState, MetricCard, Notice, OppRow, ScrollPage, TextLabel, clear_layout, page_header,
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
        self.body.addWidget(page_header(f"Hoş geldin{', ' + first if first else ''} 👋",
                                        "Profiline ve ilgi alanlarına göre yeni fırsatları senin için derledik."))

        # --- afiş
        banner = QFrame()
        banner.setStyleSheet(f"QFrame {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {t.GRAD_A},"
                             f"stop:1 {t.GRAD_B}); border-radius: 15px; }} QLabel {{ background: transparent; }}")
        bh = QHBoxLayout(banner)
        bh.setContentsMargins(22, 16, 18, 16)
        tx = QVBoxLayout()
        a = QLabel("Gelecek seninle başlıyor")
        a.setStyleSheet("color: white; font-size: 14pt; font-weight: 750;")
        z = QLabel("Sana uygun fırsatları keşfet, başvurularını tek yerden yönet.")
        z.setStyleSheet("color: #E8EDFF;")
        tx.addWidget(a)
        tx.addWidget(z)
        bh.addLayout(tx, 1)
        go = QPushButton("Fırsatları keşfet →")
        go.setStyleSheet("QPushButton { background: rgba(255,255,255,0.18); color: white; }"
                         "QPushButton:hover { background: rgba(255,255,255,0.30); color: white; }")
        go.clicked.connect(lambda: self.navigate.emit("discover"))
        bh.addWidget(go)
        self.body.addWidget(banner)

        # --- uyarılar
        if d.demo_count:
            self.body.addWidget(Notice(f"Veritabanında {d.demo_count} DEMO kayıt var; bunlar gerçek ilan değildir."))
        if d.sources_verified == 0 or not d.recent:
            self.body.addWidget(Notice("Henüz ilan yok. Ayarlar → Veri kaynakları → “Tüm kaynakları tara” ile "
                                       "gerçek ilanları toplayın."))

        # --- metrikler
        projects = profile.get("projects", [])
        ready = sum(1 for p in projects if p.get("description") and p.get("technologies"))
        apps = ApplicationManager(self.data.db, today=lambda: today).list(ACTIVE)
        new_week = self.data.count_new_since(today - timedelta(days=7))
        upcoming14 = sum(1 for r in d.upcoming_deadlines_all if (r.deadline - today).days <= 14)
        grid = QGridLayout()
        grid.setSpacing(14)
        for i, card in enumerate([
            MetricCard("Yeni fırsatlar", str(new_week), "Son 7 günde"),
            MetricCard("Yaklaşan tarihler", str(upcoming14), "Önümüzdeki 14 gün"),
            MetricCard("Aktif başvurular", str(len(apps)), "Takip edilen süreç"),
            MetricCard("Portföy projeleri", str(len(projects)),
                       "Eşleştirmeye hazır" if ready == len(projects) and projects
                       else f"{len(projects) - ready} projenin bilgisi eksik"),
        ]):
            grid.addWidget(card, 0, i)
        self.body.addLayout(grid)

        # --- öne çıkan fırsatlar + tahminler
        bottom = QHBoxLayout()
        bottom.setSpacing(14)
        left = Card("Öne çıkan fırsatlar")
        if not d.top_matches:
            left.body.addWidget(EmptyState("Henüz öneri yok",
                                           "Kaynak taraması yapıldığında fırsatlar profiline göre puanlanır."))
        for r in d.top_matches:
            row = OppRow(r.title, opp_meta(r, today), r.match_score, r.has_blockers)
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
        tasks = ApplicationManager(self.data.db, today=lambda: today).upcoming_tasks(14)
        if tasks:
            card = Card("Yapılacaklar (14 gün)")
            for task, app in tasks[:6]:
                late = task.due_date < today
                when = "Gecikti" if late else ("Bugün" if task.due_date == today else L.fmt_date(task.due_date))
                row = OppRow(task.title, app.opportunity_title, icon="☑",
                             pill=_pill(when, t.RED if late else t.PRIMARY_TEXT, t.RED_SOFT if late else t.PRIMARY_SOFT))
                row.clicked.connect(lambda aid=app.id: self.open_application.emit(aid))
                card.body.addWidget(row)
            self.body.addWidget(card)
        self.body.addStretch(1)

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
    lbl.setStyleSheet(f"QLabel {{ color: {fg}; background: {bg}; padding: 7px 10px; border-radius: 8px;"
                      f" font-weight: 700; }}")
    return lbl
