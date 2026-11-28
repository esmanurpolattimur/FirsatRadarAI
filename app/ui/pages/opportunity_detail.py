from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import TextLabel, esc, Badge, Card, LinkLabel, Notice, scroll_page, short_url
from app.ui.data import OpportunityRow


class OpportunityDetailDialog(QDialog):
    def __init__(self, row: OpportunityRow, tz: str, parent: QWidget | None = None, app_manager=None,
                 on_open_application=None) -> None:
        super().__init__(parent)
        self.row, self.app_manager, self.on_open_application = row, app_manager, on_open_application
        self.setWindowTitle(row.title)
        self.resize(760, 640)
        outer = QVBoxLayout(self)
        content = QWidget()
        content.setObjectName("Page")
        lay = QVBoxLayout(content)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        title = TextLabel(row.title)
        title.setObjectName("PageTitle")
        title.setWordWrap(True)
        lay.addWidget(title)
        badges = QHBoxLayout()
        st, sc = L.STATUS[row.status]
        vt, vc = L.VERIFICATION[row.verification]
        badges.addWidget(Badge(L.CATEGORY[row.category], t.PURPLE))
        badges.addWidget(Badge(st, sc))
        badges.addWidget(Badge(vt, vc))
        badges.addStretch(1)
        lay.addLayout(badges)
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

        lay.insertWidget(2, self._match_card(row))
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
    def _match_card(row: OpportunityRow) -> Card:
        from app.ai.scorer import CRITERIA_LABELS, DEFAULT_WEIGHTS

        m = row.match
        card = Card("Uygunluk")
        if m is None:
            card.body.addWidget(QLabel("Bu fırsat henüz puanlanmadı."))
            return card
        head = QLabel(f"<span style='font-size:20pt; font-weight:700'>{m.score:.0f}</span>"
                      f"<span style='color:{t.TEXT_MUTED}'> / 100</span>")
        head.setTextFormat(Qt.TextFormat.RichText)
        card.body.addWidget(head)
        for b in m.blockers:
            card.body.addWidget(Notice("Engel: " + b))
        grid = QFormLayout()
        grid.setHorizontalSpacing(18)
        for key, value in m.breakdown.items():
            k = QLabel(CRITERIA_LABELS.get(key, key))
            k.setObjectName("Muted")
            grid.addRow(k, QLabel(f"{value:g} / {DEFAULT_WEIGHTS.get(key, 0)}"))
        card.body.addLayout(grid)
        for title, items, color in (("Neden uygun?", m.reasons, t.GREEN), ("Eksikler", m.gaps, t.AMBER)):
            if items:
                h = QLabel(title)
                h.setStyleSheet(f"color:{color}; font-weight:600; margin-top:6px;")
                card.body.addWidget(h)
                for it in items:
                    lbl = TextLabel("• " + it)
                    lbl.setWordWrap(True)
                    card.body.addWidget(lbl)
        if m.related_projects:
            card.body.addWidget(QLabel("<b>İlgili projeler:</b> " + esc(", ".join(m.related_projects))))
        if m.recommendation:
            rec = QLabel(f"<b>Öneri:</b> {esc(m.recommendation)}")
            rec.setWordWrap(True)
            card.body.addWidget(rec)
        if m.requirements:
            h = QLabel("İlan metninden çıkarılan şartlar")
            h.setStyleSheet("font-weight:600; margin-top:6px;")
            card.body.addWidget(h)
            for _type, value, evidence in m.requirements:
                lbl = QLabel(f"• {esc(value)}" + (f" — <span style='color:{t.TEXT_MUTED}'>“{esc(evidence)}”</span>"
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
