from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import (
    Card, LinkLabel, Notice, PastelBlock, ScoreBars, StarBadge, TextLabel, esc, scroll_page, short_url,
)
from app.ui.data import OpportunityRow


class OpportunityDetailDialog(QDialog):
    def __init__(self, row: OpportunityRow, tz: str, parent: QWidget | None = None, app_manager=None,
                 on_open_application=None) -> None:
        super().__init__(parent)
        self.row, self.app_manager, self.on_open_application = row, app_manager, on_open_application
        self.setWindowTitle(row.title)
        self.resize(820, 720)
        outer = QVBoxLayout(self)
        content = QWidget()
        content.setObjectName("Page")
        lay = QVBoxLayout(content)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        lay.addWidget(self._header(row))
        if row.is_demo:
            lay.addWidget(Notice("Bu bir DEMO kayıttır; gerçek bir ilan değildir."))

        info = Card("Bilgiler")
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        form.setHorizontalSpacing(18)
        loc = ", ".join(x for x in (row.city, row.country) if x) or "Bilinmiyor"
        for label, value in (("Kurum", row.organization or "Bilinmiyor"), ("Tür", row.subcategory or "—"),
                             ("Konum", loc), ("Katılım", row.participation or "Bilinmiyor"),
                             ("Destek", row.support or "Bilinmiyor"), ("Ödül / destek detayı", row.reward or "—"),
                             ("İlk görülme", L.fmt_datetime(row.first_seen_at, tz)),
                             ("Son kontrol", L.fmt_datetime(row.last_checked_at, tz))):
            v = TextLabel(value)
            v.setWordWrap(True)
            k = QLabel(label)
            k.setObjectName("Muted")
            form.addRow(k, v)
        info.body.addLayout(form)
        lay.addWidget(info)

        if row.description:
            desc = Card("Açıklama")
            d = TextLabel(row.description)
            d.setWordWrap(True)
            d.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            desc.body.addWidget(d)
            lay.addWidget(desc)

        dates = Card("Tarihler ve kanıtları")
        current = [x for x in row.dates if not x.superseded]
        if not current:
            dates.body.addWidget(QLabel("Kaynakta tarih bulunamadı. Tarih bilinmiyor olarak işaretlendi."))
        for x in current:
            line = QLabel(f"<b>{L.DATE_TYPE[x.date_type]}:</b> {L.fmt_date(x.value)} &nbsp;·&nbsp; "
                          f"{'Resmî kaynaktan' if x.is_official else '<span style=\"color:%s\">Resmî olarak doğrulanmadı</span>' % t.AMBER}"
                          f" &nbsp;·&nbsp; Güven: {x.confidence}")
            line.setTextFormat(Qt.TextFormat.RichText)
            line.setWordWrap(True)
            dates.body.addWidget(line)
            if x.evidence:
                ev = TextLabel(f"“{x.evidence}”")
                ev.setObjectName("Muted")
                ev.setWordWrap(True)
                dates.body.addWidget(ev)
        old = [x for x in row.dates if x.superseded]
        if old:
            h = QLabel("Değişiklik geçmişi")
            h.setStyleSheet("font-weight: 600; margin-top: 6px;")
            dates.body.addWidget(h)
            for x in old:
                o = QLabel(f"{L.DATE_TYPE[x.date_type]}: {L.fmt_date(x.value)} (eski değer)")
                o.setObjectName("Muted")
                dates.body.addWidget(o)
        lay.addWidget(dates)

        links = Card("Bağlantılar")
        if row.application_url:
            links.body.addWidget(LinkLabel(row.application_url, "Başvuru sayfası ↗"))
        if row.official_url:
            links.body.addWidget(LinkLabel(row.official_url, "Resmî ilan ↗"))
        for url, official in row.source_urls:
            links.body.addWidget(LinkLabel(url, f"{'Resmî kaynak' if official else 'Kaynak'}: {short_url(url)} ↗"))
        lay.addWidget(links)

        lay.insertWidget(1 + (1 if row.is_demo else 0), self._match_card(row))
        lay.addStretch(1)

        outer.addWidget(scroll_page(content), 1)
        actions = QHBoxLayout()
        if app_manager is not None:
            existing = app_manager.find_for_opportunity(row.id)
            self.track_btn = QPushButton("Başvuruya git" if existing else "Takibe al (görevlerle)")
            self.track_btn.setObjectName("Primary")
            self.track_btn.clicked.connect(self._track)
            actions.addWidget(self.track_btn)
        deadline = next((d for d in row.dates if d.date_type.value == "application_deadline" and not d.superseded), None)
        if deadline is not None:
            cal = QPushButton("Takvime ekle (.ics)")
            cal.setToolTip("Son başvuru tarihini takvim uygulamana ekler (1 gün önce hatırlatmalı).")
            cal.clicked.connect(lambda: self._calendar(deadline.value))
            actions.addWidget(cal)
        self.action_msg = QLabel()
        self.action_msg.setObjectName("Muted")
        actions.addWidget(self.action_msg, 1)
        outer.addLayout(actions)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText("Kapat")
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)


    @staticmethod
    def _header(row: OpportunityRow) -> QWidget:
        """Pembe başlık bloğu: etiketler, büyük başlık, son tarih ve kalan gün çıkartmaları."""
        from datetime import date

        block = PastelBlock(t.PINK, radius=28, margins=24)
        tags = QHBoxLayout()
        tags.setSpacing(6)
        for text in (L.CATEGORY[row.category], L.STATUS[row.status][0], L.VERIFICATION[row.verification][0]):
            tg = TextLabel(text)
            tg.setStyleSheet(f"QLabel {{ background: rgba(255,255,255,180); color: {t.ON_PASTEL};"
                             f" border-radius: 10px; padding: 4px 11px; font-size: 8.5pt; font-weight: 700; }}")
            tags.addWidget(tg)
        tags.addStretch(1)
        block.body.addLayout(tags)
        title = TextLabel(row.title)
        title.setWordWrap(True)
        title.setStyleSheet("font-size: 24pt; font-weight: 500;")
        block.body.addWidget(title)
        if row.organization:
            org = TextLabel(row.organization)
            org.setObjectName("Muted")
            block.body.addWidget(org)
        facts = QHBoxLayout()
        facts.setSpacing(28)
        if row.deadline:
            n = (row.deadline - date.today()).days
            facts.addLayout(_fact(StarBadge(str(row.deadline.day), "#EC6FB4", 48, text_color="#FFFFFF"),
                                  "Son başvuru", L.fmt_date(row.deadline)
                                  + ("" if row.deadline_official else " · doğrulanmadı")))
            left = "Süresi doldu" if n < 0 else ("Son gün bugün" if n == 0 else f"{n} gün kaldı")
            facts.addLayout(_fact(StarBadge("!" if n <= 1 else str(n), t.BUTTER, 48), "Kalan süre", left))
        else:
            facts.addLayout(_fact(StarBadge("?", t.BUTTER, 48), "Son başvuru", "Tarih bilinmiyor"))
        if row.match_score is not None:
            facts.addLayout(_fact(StarBadge(f"{row.match_score:.0f}", "#FFFFFF", 48), "Uyum puanı", "100 üzerinden"))
        facts.addStretch(1)
        block.body.addLayout(facts)
        return block

    @staticmethod
    def _match_card(row: OpportunityRow) -> QWidget:
        from app.ai.scorer import CRITERIA_LABELS, DEFAULT_WEIGHTS

        m = row.match
        card = PastelBlock(t.LAV, radius=28, margins=22)
        head = QHBoxLayout()
        ttl = QLabel("Puan dökümü")
        ttl.setObjectName("SectionTitle")
        head.addWidget(ttl)
        head.addStretch(1)
        card.body.addLayout(head)
        if m is None:
            card.body.addWidget(QLabel("Bu fırsat henüz puanlanmadı."))
            return card
        total = QLabel(f"Toplam {m.score:.0f} / 100")
        total.setStyleSheet("font-weight: 700;")
        head.addWidget(total)
        for b in m.blockers:
            card.body.addWidget(Notice("Engel: " + b))
        items = [(CRITERIA_LABELS.get(k, k).split(" ")[0], float(v), float(DEFAULT_WEIGHTS.get(k, 0)))
                 for k, v in m.breakdown.items()]
        bars = ScoreBars(items)
        bars.setToolTip("\n".join(f"{CRITERIA_LABELS.get(k, k)}: {v:g} / {DEFAULT_WEIGHTS.get(k, 0)}"
                                  for k, v in m.breakdown.items()))
        card.body.addWidget(bars)
        for title, items_, strong in (("Neden uygun?", m.reasons, True), ("Eksikler", m.gaps, False)):
            if items_:
                h = QLabel(title)
                h.setStyleSheet("font-weight: 700; margin-top: 4px;")
                card.body.addWidget(h)
                for it in items_:
                    lbl = TextLabel(("✓  " if strong else "") + it)
                    lbl.setWordWrap(True)
                    lbl.setStyleSheet(f"QLabel {{ background: rgba(255,255,255,{170 if strong else 90});"
                                      f" border-radius: 14px; padding: 6px 12px; color: {t.ON_PASTEL}; }}")
                    card.body.addWidget(lbl)
        if m.related_projects:
            card.body.addWidget(QLabel("<b>İlgili projeler:</b> " + esc(", ".join(m.related_projects))))
        if m.recommendation:
            rec = QLabel(f"<b>Öneri:</b> {esc(m.recommendation)}")
            rec.setWordWrap(True)
            card.body.addWidget(rec)
        if m.requirements:
            h = QLabel("İlan metninden çıkarılan şartlar")
            h.setStyleSheet("font-weight:700; margin-top:6px;")
            card.body.addWidget(h)
            for _type, value, evidence in m.requirements:
                lbl = QLabel(f"• {esc(value)}" + (f" — <span style='color:rgba(21,21,21,160)'>“{esc(evidence)}”</span>"
                                            if evidence else ""))
                lbl.setTextFormat(Qt.TextFormat.RichText)
                lbl.setWordWrap(True)
                card.body.addWidget(lbl)
        note = QLabel("Puan, ilan metninden otomatik çıkarılan bilgilere dayanır; kesin uygunluk için resmî "
                      "ilandaki şartları kontrol et.")
        note.setObjectName("Muted")
        note.setWordWrap(True)
        card.body.addWidget(note)
        return card

    def _track(self) -> None:
        app_id = self.app_manager.find_for_opportunity(self.row.id) or self.app_manager.track(self.row.id)
        if self.on_open_application is not None:
            self.accept()
            self.on_open_application(app_id)

    def _calendar(self, deadline) -> None:
        from app.notifications.calendar_export import write_ics
        from app.ui.components.widgets import open_url

        path = write_ics(self.row.id, self.row.title, deadline, self.row.official_url or self.row.primary_url)
        open_url(path.resolve().as_uri())
        self.action_msg.setText(f"Takvim dosyası açıldı: {path.name}")


def _fact(sticker: QWidget, title: str, value: str) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setSpacing(10)
    lay.addWidget(sticker)
    box = QVBoxLayout()
    box.setSpacing(0)
    a = QLabel(title)
    a.setStyleSheet("font-weight: 700; font-size: 11pt;")
    b = TextLabel(value)
    b.setStyleSheet("font-size: 9.5pt;")
    box.addWidget(a)
    box.addWidget(b)
    lay.addLayout(box)
    return lay
