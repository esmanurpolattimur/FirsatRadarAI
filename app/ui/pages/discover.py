"""Fırsat Keşfet (tasarım: firsat_radar_ui.py → discover): kategori / alan / konum filtreleri ve
fırsat satırları. Eski ayrı “Yarışmalar, Stajlar, Girişimcilik, Akademi” ekranları buradaki kategori
filtresine taşındı."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy

from app.ai.lexicon import find_concepts
from app.database.models import OpportunityCategory as C
from app.database.models import OpportunityStatus as S
from app.database.models import ParticipationMode as P
from app.processors.normalizer import normalize_text
from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import Badge, Card, EmptyState, OppRow, ScrollPage, clear_layout, page_header
from app.ui.data import OpportunityRow, UIData
from app.ui.pages.dashboard import opp_meta

CATEGORIES = [
    ("Tüm kategoriler", None),
    ("Hackathon ve yarışmalar", {C.COMPETITION, C.EVENT}),
    ("Staj ve kariyer", {C.INTERNSHIP}),
    ("Girişimcilik ve destekler", {C.ENTREPRENEURSHIP, C.RESEARCH_GRANT}),
    ("Burs", {C.SCHOLARSHIP}),
    ("Eğitim ve akademi", {C.EDUCATION, C.RESEARCH}),
]
FIELDS = [
    ("Tüm alanlar", None), ("Yapay zekâ", "ai"), ("Makine öğrenmesi", "ml"), ("Bilgisayarlı görü", "cv"),
    ("Doğal dil işleme", "nlp"), ("Büyük dil modelleri", "llm"), ("Veri bilimi", "data"),
    ("Robotik ve otonom sistemler", "robotics"), ("Savunma teknolojileri", "defense"),
    ("Sürdürülebilirlik", "sustain"), ("Akıllı şehirler", "smartcity"), ("Sağlık", "health"),
    ("Girişimcilik", "entre"), ("Siber güvenlik", "cyber"), ("Yazılım geliştirme", "software"),
    ("Web ve mobil", "web"), ("Enerji", "energy"), ("Tarım ve gıda", "agri"), ("Finans", "fintech"),
    ("Uzay ve havacılık", "space"), ("Eğitim", "education"), ("Oyun", "games"), ("Sosyal fayda", "social"),
]
# "Şehrim" seçeneği profildeki şehirle doldurulur (bkz. DiscoverPage._sync_city); şehir yoksa gizlenir.
LOCATIONS = [("Her yer", None), ("Türkiye", "tr"), ("Şehrim", "mycity"), ("Çevrim içi / uzaktan", "online"),
             ("Yurt dışı", "abroad")]
STATUSES = [("Açık ve yaklaşanlar", "active"), ("Hepsi", None), ("Kapananlar", "closed")]
SORTS = [("Uyuma göre", "score"), ("Son tarihe göre", "deadline"), ("En yeni", "new")]
PAGE_SIZE = 40


def _location(r: OpportunityRow, my_city: str = "") -> set[str]:
    text = normalize_text(f"{r.city or ''} {r.country or ''}")
    tags = set()
    if r.participation_mode == P.ONLINE:
        tags.add("online")
    if my_city and my_city in text:
        tags |= {"mycity", "tr"}
    if any(w in text for w in ("turkiye", "turkey", "istanbul", "ankara", "izmir")) or r.organization in (
            "TÜBİTAK",) or (r.organization or "").startswith("TEKNOFEST"):
        tags.add("tr")
    if text and "tr" not in tags and r.participation_mode != P.ONLINE:
        tags.add("abroad")
    return tags


class DiscoverPage(ScrollPage):
    open_opportunity = Signal(int)

    def __init__(self, data: UIData) -> None:
        super().__init__()
        self.data = data
        self.rows: list[OpportunityRow] = []
        self.limit = PAGE_SIZE
        self.body.addWidget(page_header("Fırsat Keşfet",
                                        "Yarışma, staj, girişimcilik ve destek programlarını incele."))
        bar = QHBoxLayout()
        bar.setSpacing(10)
        self.category, self.field, self.location, self.status, self.sort = (QComboBox() for _ in range(5))
        for combo, items in ((self.category, CATEGORIES), (self.field, FIELDS), (self.location, LOCATIONS),
                             (self.status, STATUSES), (self.sort, SORTS)):
            for label, value in items:
                combo.addItem(label, value)
            # Dar pencerede sayfa yatay taşmasın: kutular içeriğe göre değil, mevcut genişliğe göre küçülür.
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(6)
            combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            combo.currentIndexChanged.connect(self._apply)
            bar.addWidget(combo, 2 if combo in (self.category, self.field) else 1)
        apply = QPushButton("Filtreleri uygula")
        apply.setToolTip("Filtreler seçildiği anda uygulanır; bu düğme listeyi yeniden çizer.")
        apply.setObjectName("Primary")
        apply.clicked.connect(self._apply)
        bar.addWidget(apply)
        self.body.addLayout(bar)

        qrow = QHBoxLayout()
        self.query = QLineEdit()
        self.query.setPlaceholderText("Bu sayfada ara: başlık, kurum, tür…")
        self.query.setClearButtonEnabled(True)
        self.query.textChanged.connect(self._apply)
        qrow.addWidget(self.query, 1)
        self.count = QLabel()
        self.count.setObjectName("Muted")
        qrow.addWidget(self.count)
        self.body.addLayout(qrow)
        self.title = QLabel("Sana uygun olabilecek fırsatlar")
        self.title.setObjectName("SectionTitle")
        self.body.addWidget(self.title)
        self.list_card = Card()
        self.body.addWidget(self.list_card)
        self.body.addStretch(1)

    # --------------------------------------------------------------- dış API
    def set_query(self, text: str) -> None:
        self.query.setText(text)

    def _sync_city(self) -> str:
        """“Şehrim” seçeneğinin yazısını profildeki şehre göre günceller; normalleştirilmiş şehri döner."""
        city = ((self.data.profile() or {}).get("city") or "").strip()
        idx = self.location.findData("mycity")
        view = self.location.view()
        if idx >= 0:
            self.location.setItemText(idx, city or "Şehrim (profilde yok)")
            view.setRowHidden(idx, not city)
            if not city and self.location.currentIndex() == idx:
                self.location.setCurrentIndex(0)
        return normalize_text(city)

    def refresh(self) -> None:
        my_city = self._sync_city()
        self.rows = self.data.opportunities()
        for r in self.rows:
            r._concepts = set(find_concepts(f"{r.title} {r.subcategory or ''} {r.description or ''}"))
            r._loc = _location(r, my_city)
            r._hay = normalize_text(f"{r.title} {r.organization or ''} {r.subcategory or ''}")
        self._apply()

    # ---------------------------------------------------------------- filtre
    def filtered(self) -> list[OpportunityRow]:
        cats = self.category.currentData()
        field = self.field.currentData()
        loc = self.location.currentData()
        status = self.status.currentData()
        words = normalize_text(self.query.text()).split()
        out = []
        for r in self.rows:
            if cats and r.category not in cats:
                continue
            if field and field not in r._concepts:
                continue
            if loc and loc not in r._loc:
                continue
            closed = r.status in (S.CLOSED, S.CANCELLED)
            if status == "active" and closed or status == "closed" and not closed:
                continue
            if words and not all(w in r._hay for w in words):
                continue
            out.append(r)
        key = self.sort.currentData()
        if key == "score":
            out.sort(key=lambda r: (r.has_blockers, -(r.match_score or 0)))
        elif key == "deadline":
            out.sort(key=lambda r: (r.deadline is None, r.deadline or 0))
        else:
            out.sort(key=lambda r: r.first_seen_at, reverse=True)
        return out

    def _apply(self, *_args) -> None:
        if not hasattr(self, "list_card"):
            return
        self.limit = PAGE_SIZE if _args else self.limit
        rows = self.filtered()
        self.count.setText(f"{len(rows)} / {len(self.rows)} fırsat")
        clear_layout(self.list_card.body)
        if not rows:
            self.list_card.body.addWidget(EmptyState(
                "Bu filtrelerle fırsat yok" if self.rows else "Henüz fırsat yok",
                "Filtreleri genişletmeyi deneyin." if self.rows else
                "Ayarlar → Veri kaynakları → “Tüm kaynakları tara” ile ilanları toplayın. Gerçek veri yokken "
                "sahte ilan gösterilmez."))
            return
        today = self.data.today()
        for r in rows[: self.limit]:
            badges = [Badge(*L.STATUS[r.status])]
            if r.is_demo:
                badges.append(Badge("DEMO", t.AMBER))
            elif r.verification.value != "verified_official":
                badges.append(Badge(*L.VERIFICATION[r.verification]))
            row = OppRow(r.title, opp_meta(r, today), r.match_score, r.has_blockers, badges=badges)
            row.setToolTip(r.primary_url)
            row.clicked.connect(lambda oid=r.id: self.open_opportunity.emit(oid))
            self.list_card.body.addWidget(row)
        if len(rows) > self.limit:
            more = QPushButton(f"Daha fazla göster ({len(rows) - self.limit} fırsat daha)")
            more.clicked.connect(self._more)
            self.list_card.body.addWidget(more, alignment=Qt.AlignmentFlag.AlignHCenter)

    def _more(self) -> None:
        self.limit += PAGE_SIZE
        self._apply()
