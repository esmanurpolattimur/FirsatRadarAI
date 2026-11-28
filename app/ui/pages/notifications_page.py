"""Bildirim Merkezi (tasarım: firsat_radar_ui.py → notifications; bölüm 8.3).

Her bildirim bir kart: başlık, ayrıntı, göreli zaman, öncelik ve teslim durumu (gönderildi, sessiz saat
nedeniyle bekliyor, bastırıldı, gösterilemedi)."""

from __future__ import annotations

from datetime import datetime, timezone

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout
from sqlalchemy import select

from app.database.models import Notification, NotificationPriority, NotificationType
from app.notifications.notification_rules import GROUPED_MARKER
from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import Card, EmptyState, Notice, ScrollPage, TextLabel, clear_layout, page_header

PRIORITY = {NotificationPriority.CRITICAL: ("Kritik", "RED"), NotificationPriority.HIGH: ("Yüksek", "AMBER"),
            NotificationPriority.MEDIUM: ("Orta", "BLUE"), NotificationPriority.LOW: ("Düşük", "GRAY")}
ICONS = {
    NotificationType.NEW_OPPORTUNITY: "✦", NotificationType.HIGH_MATCH: "✦",
    NotificationType.APPLICATION_OPENED: "▶", NotificationType.PREPARATION: "◔",
    NotificationType.DEADLINE_7D: "⚑", NotificationType.DEADLINE_3D: "⚑", NotificationType.DEADLINE_1D: "⚑",
    NotificationType.DEADLINE_TODAY: "⚑", NotificationType.APPLICATION_FOLLOWUP: "☑",
    NotificationType.SOURCE_ERROR: "⚠", NotificationType.WEEKLY_REPORT: "▦",
}


def relative_time(when: datetime, now: datetime, tz: str) -> str:
    """“12 dakika önce”, “1 saat önce”, “Dün”, “3 gün önce”; bir haftadan eskiyse tarih."""
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    secs = (now - when).total_seconds()
    if secs < 60:
        return "Az önce"
    if secs < 3600:
        return f"{int(secs // 60)} dakika önce"
    if secs < 86400:
        return f"{int(secs // 3600)} saat önce"
    days = int(secs // 86400)
    if days == 1:
        return "Dün"
    if days < 7:
        return f"{days} gün önce"
    return L.fmt_datetime(when, tz)


def priority_color(p: NotificationPriority) -> str:
    return getattr(t, PRIORITY[p][1])


class NotificationsPage(ScrollPage):
    open_opportunity = Signal(int)
    navigate = Signal(str)

    def __init__(self, data, manager=None) -> None:
        super().__init__()
        self.data = data
        self.manager = manager
        self.rows: list[dict] = []
        self.body.addWidget(page_header(
            "Bildirim Merkezi",
            "Önemli fırsatları ve yaklaşan son tarihleri kaçırma. Sessiz saatlerde oluşan bildirimler sessiz saat "
            "bitince gönderilir; günlük sınır aşılırsa kritik olmayanlar burada bekler."))
        if manager is None:
            self.body.addWidget(Notice("Bildirim servisi bu oturumda çalışmıyor."))
        bar = QHBoxLayout()
        self.only_unread = QCheckBox("Yalnızca okunmamışlar")
        self.only_unread.toggled.connect(self.refresh)
        self.show_suppressed = QCheckBox("Bastırılanları da göster")
        self.show_suppressed.setChecked(True)
        self.show_suppressed.toggled.connect(self.refresh)
        self.status = QLabel()
        self.status.setObjectName("Muted")
        self.read_btn = QPushButton("Tümünü okundu işaretle")
        self.read_btn.clicked.connect(self._mark_all)
        self.test_btn = QPushButton("Deneme bildirimi gönder")
        self.test_btn.clicked.connect(self._test)
        for w in (self.only_unread, self.show_suppressed):
            bar.addWidget(w)
        bar.addStretch(1)
        bar.addWidget(self.status)
        bar.addWidget(self.read_btn)
        bar.addWidget(self.test_btn)
        self.read_btn.setEnabled(manager is not None)
        self.test_btn.setEnabled(manager is not None)
        self.body.addLayout(bar)
        self.list = QVBoxLayout()
        self.list.setSpacing(10)
        self.body.addLayout(self.list)
        self.body.addStretch(1)

    # ------------------------------------------------------------------ #
    def refresh(self) -> None:
        with self.data.db.session() as s:
            q = (select(Notification).where((Notification.suppressed_reason.is_(None))
                                            | (Notification.suppressed_reason != GROUPED_MARKER))
                 .order_by(Notification.created_at.desc()).limit(300))
            if self.only_unread.isChecked():
                q = q.where(Notification.read_at.is_(None))
            if not self.show_suppressed.isChecked():
                q = q.where(Notification.suppressed_reason.is_(None))
            self.rows = [dict(id=n.id, created=n.created_at, priority=n.priority, title=n.title,
                              ntype=n.notification_type, body=n.body, opp=n.opportunity_id,
                              read=n.read_at is not None, state=self._state(n)) for n in s.scalars(q)]
        clear_layout(self.list)
        if not self.rows:
            card = Card()
            card.body.addWidget(EmptyState("Henüz bildirim yok",
                                           "Çok uygun yeni fırsatlar, son tarih hatırlatmaları ve kaynak hataları "
                                           "burada listelenir."))
            self.list.addWidget(card)
        now = self.manager.now() if self.manager is not None else datetime.now(timezone.utc)
        tz = self.data.timezone()
        for r in self.rows:
            self.list.addWidget(self._card(r, now, tz))
        if self.manager is not None:
            n = self.manager.unread_count()
            self.status.setText(f"{n} okunmamış" if n else "")

    def _card(self, r: dict, now: datetime, tz: str) -> Card:
        card = Card()
        card.setProperty("unread", not r["read"])
        h = QHBoxLayout()
        h.setSpacing(14)
        color = priority_color(r["priority"])
        icon = QLabel(ICONS.get(r["ntype"], "♧"))
        icon.setFixedSize(40, 40)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setStyleSheet(f"background: {t.soft(color, 0.14)}; color: {color}; border-radius: 10px;"
                           f" font-size: 14pt;")
        h.addWidget(icon, alignment=Qt.AlignmentFlag.AlignTop)
        z = QVBoxLayout()
        z.setSpacing(3)
        title = TextLabel(r["title"])
        title.setObjectName("CardTitle")
        title.setWordWrap(True)
        if r["read"]:
            title.setStyleSheet(f"color: {t.TEXT_MUTED};")
        z.addWidget(title)
        body = TextLabel(r["body"])
        body.setObjectName("Muted")
        body.setWordWrap(True)
        z.addWidget(body)
        state, state_color = r["state"]
        meta = QLabel(f"{relative_time(r['created'], now, tz)}  •  <span style='color:{color}'>"
                      f"{PRIORITY[r['priority']][0]}</span>  •  <span style='color:{state_color}'>"
                      f"{state}</span>")
        meta.setObjectName("Muted")
        meta.setTextFormat(Qt.TextFormat.RichText)
        meta.setToolTip(L.fmt_datetime(r["created"], tz))
        z.addWidget(meta)
        h.addLayout(z, 1)
        actions = QVBoxLayout()
        actions.setSpacing(6)
        if r["opp"] or r["ntype"] in (NotificationType.HIGH_MATCH, NotificationType.SOURCE_ERROR):
            b = QPushButton("Aç")
            b.setObjectName("Primary")
            b.clicked.connect(lambda _=False, row=r: self._open(row))
            actions.addWidget(b)
        if r["opp"] and self.manager is not None:
            b = QPushButton("Yarın hatırlat")
            b.clicked.connect(lambda _=False, row=r: self._snooze(row))
            actions.addWidget(b)
        if not r["read"] and self.manager is not None:
            b = QPushButton("Okundu")
            b.clicked.connect(lambda _=False, row=r: self._read(row))
            actions.addWidget(b)
        actions.addStretch(1)
        h.addLayout(actions)
        card.body.addLayout(h)
        return card

    @staticmethod
    def _state(n: Notification) -> tuple[str, str]:
        if n.delivered_at:
            return ("Okundu" if n.read_at else "Gönderildi", t.GREEN)
        if n.suppressed_reason:
            return (f"Bastırıldı: {n.suppressed_reason}", t.GRAY)
        if n.delivery_error:
            return (f"Gösterilemedi: {n.delivery_error[:60]}", t.RED)
        return ("Bekliyor (sessiz saat)", t.AMBER)

    # ------------------------------------------------------------------ #
    def _read(self, r: dict) -> None:
        if self.manager is not None:
            self.manager.mark_read([r["id"]])
        self.refresh()

    def _open(self, r: dict) -> None:
        self._read(r)
        if r["opp"]:
            self.open_opportunity.emit(r["opp"])
        elif r["ntype"] == NotificationType.HIGH_MATCH:
            self.navigate.emit("for_you")  # toplu bildirim → kişisel eşleşmeler
        elif r["ntype"] == NotificationType.SOURCE_ERROR:
            self.navigate.emit("sources")

    def _snooze(self, r: dict) -> None:
        self.manager.snooze(r["id"], hours=24)
        self.refresh()
        self.status.setText("Yarın tekrar hatırlatılacak.")

    def _mark_all(self) -> None:
        self.manager.mark_read()
        self.refresh()

    def _test(self) -> None:
        ok = self.manager.send_test()
        self.refresh()
        self.status.setText("Deneme bildirimi gönderildi." if ok else "Deneme bildirimi gösterilemedi.")
