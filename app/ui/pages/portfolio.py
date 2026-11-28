from __future__ import annotations

from PySide6.QtWidgets import QGridLayout, QLabel, QVBoxLayout, QWidget

from app.ui import theme as t
from app.ui.components.widgets import Badge, Card, EmptyState, LinkLabel, clear_layout, page_header, scroll_page
from app.ui.data import UIData


class _Flow(QWidget):
    """Rozetleri satırlara saran basit yerleşim."""

    def __init__(self, items: list[QWidget], per_row: int = 4) -> None:
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(6)
        for i, w in enumerate(items):
            grid.addWidget(w, i // per_row, i % per_row)
        grid.setColumnStretch(per_row, 1)


class PortfolioPage(QWidget):
    """Profil ve proje portföyü (salt okunur; düzenleme Aşama 3)."""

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
        self.lay.setSpacing(14)
        outer.addWidget(scroll_page(self.content))

    def refresh(self) -> None:
        clear_layout(self.lay)
        self.lay.addWidget(page_header("Profil ve projelerim",
                                       "Eşleştirmede kullanılan bilgiler. Düzenleme ekranı Aşama 3'te eklenecek."))
        p = self.data.profile()
        if p is None:
            card = Card()
            card.body.addWidget(EmptyState("Profil yok", "Başlangıç verisi yüklenmemiş."))
            self.lay.addWidget(card)
            return

        prof = Card("Akademik profil")
        for text in (f"{p['university']} · {p['faculty']}", f"{p['department']} · {p['grade']}. sınıf",
                     f"{p['city']}, {p['country']}"):
            prof.body.addWidget(QLabel(text))
        if p["career_goals"]:
            g = QLabel(p["career_goals"])
            g.setObjectName("Muted")
            g.setWordWrap(True)
            prof.body.addWidget(g)
        skills = Card(f"Teknik yetkinlikler ({len(p['skills'])})")
        skills.body.addWidget(_Flow([Badge(f"{n} · {lvl}", t.BLUE) for n, lvl in p["skills"]], per_row=3))
        interests = Card(f"İlgi alanları ({len(p['interests'])})")
        interests.body.addWidget(_Flow([Badge(n, t.PURPLE) for n in p["interests"]], per_row=3))

        top = QGridLayout()
        top.setSpacing(14)
        top.addWidget(prof, 0, 0)
        top.addWidget(skills, 0, 1)
        top.addWidget(interests, 1, 0, 1, 2)
        top.setColumnStretch(0, 1)
        top.setColumnStretch(1, 1)
        self.lay.addLayout(top)

        title = QLabel(f"Projeler ({len(p['projects'])})")
        title.setObjectName("SectionTitle")
        self.lay.addWidget(title)
        grid = QGridLayout()
        grid.setSpacing(14)
        for i, pr in enumerate(p["projects"]):
            card = Card(pr["name"])
            if pr["description"]:
                d = QLabel(pr["description"])
                d.setWordWrap(True)
                card.body.addWidget(d)
            card.body.addWidget(_Flow([Badge(x, t.PURPLE) for x in pr["domains"]], per_row=3))
            if pr["github_url"]:
                card.body.addWidget(LinkLabel(pr["github_url"], "GitHub ↗"))
            missing = [lbl for key, lbl in (("description", "açıklama"), ("stage", "aşama"),
                                            ("technologies", "teknolojiler")) if not pr[key]]
            if missing:
                m = QLabel("Eksik: " + ", ".join(missing))
                m.setObjectName("Muted")
                card.body.addWidget(m)
            card.body.addStretch(1)
            grid.addWidget(card, i // 2, i % 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.lay.addLayout(grid)
        self.lay.addStretch(1)
