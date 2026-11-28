"""Bildirim geçmişi (bölüm 8.3): teslim durumu, bastırma nedeni, ertele, okundu."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton
from sqlalchemy import select

from app.database.models import Notification, NotificationPriority, NotificationType
from app.notifications.notification_rules import GROUPED_MARKER
from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import Card, EmptyState, Notice
from app.ui.data import UIData
from app.ui.pages.base import Page
from app.ui.pages.tables import fill_table, make_table

HEADERS = ["Zaman", "Öncelik", "Başlık", "Ayrıntı", "Durum"]
PRIORITY = {NotificationPriority.CRITICAL: ("Kritik", t.RED), NotificationPriority.HIGH: ("Yüksek", t.AMBER),
            NotificationPriority.MEDIUM: ("Orta", t.BLUE), NotificationPriority.LOW: ("Düşük", t.GRAY)}


class NotificationsPage(Page):
    title = "Bildirimler"
    subtitle = ("Gönderilen, bekleyen ve bastırılan bütün bildirimler. Sessiz saatlerde oluşan bildirimler "
                "sessiz saat bitince gönderilir; günlük sınır aşılırsa kritik olmayanlar burada kalır.")
    open_opportunity = Signal(int)
    navigate = Signal(str)

    def __init__(self, data: UIData, manager=None) -> None:
        super().__init__(data)
        self.manager = manager
        self.rows: list[dict] = []
        if manager is None:
            self.root.addWidget(Notice("Bildirim servisi bu oturumda çalışmıyor."))
        bar = QHBoxLayout()
        self.only_unread = QCheckBox("Yalnızca okunmamışlar")
        self.only_unread.toggled.connect(self.refresh)
        self.show_suppressed = QCheckBox("Bastırılanları da göster")
        self.show_suppressed.setChecked(True)
        self.show_suppressed.toggled.connect(self.refresh)
        self.open_btn = QPushButton("Fırsatı aç")
        self.open_btn.clicked.connect(self._open)
        self.snooze_btn = QPushButton("Daha sonra hatırlat (1 gün)")
        self.snooze_btn.clicked.connect(self._snooze)
        self.read_btn = QPushButton("Tümünü okundu işaretle")
        self.read_btn.clicked.connect(self._mark_all)
        self.test_btn = QPushButton("Deneme bildirimi gönder")
        self.test_btn.clicked.connect(self._test)
        self.status = QLabel()
        self.status.setObjectName("Muted")
        for w in (self.only_unread, self.show_suppressed):
            bar.addWidget(w)
        bar.addStretch(1)
        bar.addWidget(self.status)
        self.root.addLayout(bar)
        actions = QHBoxLayout()
        for w in (self.open_btn, self.snooze_btn, self.read_btn):
            actions.addWidget(w)
            w.setEnabled(manager is not None or w is self.open_btn)
        actions.addStretch(1)
        actions.addWidget(self.test_btn)
        self.test_btn.setEnabled(manager is not None)
        self.root.addLayout(actions)
        self.table = make_table(HEADERS, stretch_col=3)
        self.table.doubleClicked.connect(lambda _: self._open())
        self.root.addWidget(self.table, 1)
        self.empty = Card()
        self.empty.body.addWidget(EmptyState("Henüz bildirim yok",
                                             "Çok uygun yeni fırsatlar, son tarih hatırlatmaları ve kaynak "
                                             "hataları burada listelenir."))
        self.root.addWidget(self.empty)

    def refresh(self) -> None:
        tz = self.data.timezone()
        with self.data.db.session() as s:
            q = (select(Notification).where((Notification.suppressed_reason.is_(None))
                                            | (Notification.suppressed_reason != GROUPED_MARKER))
                 .order_by(Notification.created_at.desc()).limit(300))
            if self.only_unread.isChecked():
                q = q.where(Notification.read_at.is_(None))
            if not self.show_suppressed.isChecked():
                q = q.where(Notification.suppressed_reason.is_(None))
            self.rows = [dict(id=n.id, created=n.created_at, priority=n.priority, title=n.title, ntype=n.notification_type,
                              body=n.body.replace("\n", " · "), opp=n.opportunity_id, read=n.read_at is not None,
                              state=self._state(n)) for n in s.scalars(q)]
        rows = self.rows
        fill_table(self.table,
                   [[L.fmt_datetime(r["created"], tz), PRIORITY[r["priority"]][0], r["title"], r["body"],
                     r["state"][0]] for r in rows],
                   colors=lambda i, c: PRIORITY[rows[i]["priority"]][1] if c == 1 else (
                       rows[i]["state"][1] if c == 4 else (t.TEXT_MUTED if rows[i]["read"] and c in (2, 3) else None)),
                   tooltips=lambda i, c: rows[i]["body"] if c == 3 else None)
        self.table.setVisible(bool(rows))
        self.empty.setVisible(not rows)
        if self.manager is not None:
            n = self.manager.unread_count()
            self.status.setText(f"{n} okunmamış" if n else "")

    @staticmethod
    def _state(n: Notification) -> tuple[str, str]:
        if n.delivered_at:
            return ("Okundu" if n.read_at else "Gönderildi", t.GREEN)
        if n.suppressed_reason:
            return (f"Bastırıldı: {n.suppressed_reason}", t.GRAY)
        if n.delivery_error:
            return (f"Gösterilemedi: {n.delivery_error[:60]}", t.RED)
        return ("Bekliyor (sessiz saat)", t.AMBER)

    def _selected(self) -> dict | None:
        sel = self.table.selectionModel().selectedRows()
        return self.rows[sel[0].row()] if sel else None

    def _open(self) -> None:
        r = self._selected()
        if r is None:
            return
        if self.manager is not None:
            self.manager.mark_read([r["id"]])
        self.refresh()
        if r["opp"]:
            self.open_opportunity.emit(r["opp"])
        elif r["ntype"] == NotificationType.HIGH_MATCH:
            self.navigate.emit("for_you")  # toplu bildirim → kişisel eşleşmeler
        elif r["ntype"] == NotificationType.SOURCE_ERROR:
            self.navigate.emit("sources")

    def _snooze(self) -> None:
        r = self._selected()
        if r is None or not r["opp"]:
            self.status.setText("Ertelemek için bir fırsat bildirimi seçin.")
            return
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
