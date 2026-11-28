from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget,
)

from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import Badge, Card, LinkLabel, Notice, scroll_page, short_url
from app.ui.data import OpportunityRow


class OpportunityDetailDialog(QDialog):
    def __init__(self, row: OpportunityRow, tz: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(row.title)
        self.resize(760, 640)
        outer = QVBoxLayout(self)
        content = QWidget()
        content.setObjectName("Page")
        lay = QVBoxLayout(content)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        title = QLabel(row.title)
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
            v = QLabel(value)
            v.setWordWrap(True)
            k = QLabel(label)
            k.setObjectName("Muted")
            form.addRow(k, v)
        info.body.addLayout(form)
        lay.addWidget(info)

        if row.description:
            desc = Card("Açıklama")
            d = QLabel(row.description)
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
                ev = QLabel(f"“{x.evidence}”")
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

        match = Card("Uygunluk")
        match.body.addWidget(QLabel("Kişisel uygunluk puanı ve gerekçesi Aşama 5'te hesaplanacak."))
        lay.addWidget(match)
        lay.addStretch(1)

        outer.addWidget(scroll_page(content), 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText("Kapat")
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
