"""Takvim (tasarım: firsat_radar_ui.py → calendar): ay tablosu + seçili gün ve yaklaşan tarihler.

Yalnızca kaynaktan alınmış tarihler gösterilir; tahminler burada yer almaz."""

from __future__ import annotations

from datetime import date, timedelta

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTableWidget,
    QTableWidgetItem,
)

import config
from app.notifications.calendar_export import build_calendar
from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import Card, EmptyState, OppRow, ScrollPage, clear_layout, page_header
from app.ui.data import CalendarEvent, UIData, calendar_events
from app.ui.pages.dashboard import _MONTHS, _pill

KIND = {
    "deadline": ("Son başvuru", "RED", "RED_SOFT", "⚑"),
    "deadline_unverified": ("Son başvuru (doğrulanmadı)", "AMBER", "AMBER_SOFT", "⚑"),
    "task": ("Görev", "PURPLE", "PRIMARY_SOFT", "☑"),
    "start": ("Başvuru başlangıcı", "GREEN", "GREEN_SOFT", "▶"),
    "event": ("Etkinlik", "PRIMARY_TEXT", "PRIMARY_SOFT", "✦"),
}
WEEKDAYS = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]


def color(kind: str, soft: bool = False) -> str:
    return getattr(t, KIND[kind][2 if soft else 1])


class CalendarPage(ScrollPage):
    open_opportunity = Signal(int)

    def __init__(self, data: UIData) -> None:
        super().__init__()
        self.data = data
        self.events: list[CalendarEvent] = []
        today = data.today()
        self.month = date(today.year, today.month, 1)
        self.selected = today
        self.body.addWidget(page_header("Takvim", "Başvuru tarihlerini, etkinlikleri ve görevlerini takip et. "
                                                  "Yalnızca kaynaktan alınmış tarihler gösterilir."))
        bar = QHBoxLayout()
        self.tracked_only = QCheckBox("Yalnızca takip ettiklerim")
        self.tracked_only.toggled.connect(lambda _: self.refresh())
        bar.addWidget(self.tracked_only)
        for key, (label, *_rest) in KIND.items():
            dot = QLabel(f"<span style='color:{color(key)}'>●</span> {label}")
            dot.setObjectName("Muted")
            bar.addWidget(dot)
        bar.addStretch(1)
        export = QPushButton("Takvimi dışa aktar (.ics)")
        export.clicked.connect(self._export)
        bar.addWidget(export)
        self.body.addLayout(bar)

        card = Card()
        nav = QHBoxLayout()
        prev = QPushButton("‹")
        prev.setObjectName("IconButton")
        prev.clicked.connect(lambda: self._shift(-1))
        nxt = QPushButton("›")
        nxt.setObjectName("IconButton")
        nxt.clicked.connect(lambda: self._shift(1))
        today_btn = QPushButton("Bugün")
        today_btn.clicked.connect(self._today)
        self.month_label = QLabel()
        self.month_label.setObjectName("SectionTitle")
        nav.addWidget(self.month_label)
        nav.addStretch(1)
        for w in (prev, today_btn, nxt):
            nav.addWidget(w)
        card.body.addLayout(nav)
        self.table = QTableWidget(6, 7)
        self.table.setHorizontalHeaderLabels(WEEKDAYS)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setWordWrap(True)
        self.table.setShowGrid(True)
        self.table.setMinimumHeight(380)
        self.table.cellClicked.connect(self._cell_clicked)
        card.body.addWidget(self.table)
        self.body.addWidget(card)

        self.day_card = Card("Seçili gün")
        self.body.addWidget(self.day_card)
        self.up_card = Card("Önümüzdeki 30 gün")
        self.body.addWidget(self.up_card)
        self.body.addStretch(1)
        self._cells: dict[tuple[int, int], date] = {}

    # ------------------------------------------------------------------ #
    def _shift(self, months: int) -> None:
        y, m = self.month.year, self.month.month + months
        y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
        self.month = date(y, m, 1)
        self.refresh()

    def _today(self) -> None:
        today = self.data.today()
        self.month, self.selected = date(today.year, today.month, 1), today
        self.refresh()

    def refresh(self) -> None:
        today = self.data.today()
        first_cell = self.month - timedelta(days=self.month.weekday())
        last_cell = first_cell + timedelta(days=41)
        self.events = calendar_events(self.data.db, min(first_cell, today), max(last_cell, today + timedelta(days=30)),
                                      self.tracked_only.isChecked())
        self.month_label.setText(f"{_MONTHS[self.month.month - 1]} {self.month.year}")
        by_day: dict[date, list[CalendarEvent]] = {}
        for e in self.events:
            by_day.setdefault(e.day, []).append(e)
        self._cells.clear()
        self.table.clearContents()
        for i in range(42):
            day = first_cell + timedelta(days=i)
            r, c = divmod(i, 7)
            self._cells[(r, c)] = day
            evs = by_day.get(day, [])
            text = str(day.day)
            if evs:
                text += "\n" + KIND[evs[0].kind][3] + " " + (evs[0].title.split(": ", 1)[-1][:22])
                if len(evs) > 1:
                    text += f"\n+{len(evs) - 1} daha"
            it = QTableWidgetItem(text)
            it.setTextAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            if day.month != self.month.month:
                it.setForeground(QBrush(QColor(t.TEXT_MUTED)))
            if evs:
                it.setBackground(QBrush(QColor(color(evs[0].kind, soft=True))))
                it.setToolTip("\n".join(e.title for e in evs[:10]))
            if day == today:
                f = QFont()
                f.setBold(True)
                it.setFont(f)
                it.setForeground(QBrush(QColor(t.PRIMARY_TEXT)))
            self.table.setItem(r, c, it)
            if day == self.selected:
                self.table.setCurrentCell(r, c)
        self._fill(self.up_card, [e for e in self.events if today <= e.day <= today + timedelta(days=30)], True)
        self._show_day()

    def _cell_clicked(self, r: int, c: int) -> None:
        self.selected = self._cells.get((r, c), self.selected)
        self._show_day()

    def _show_day(self) -> None:
        self.day_card.findChild(QLabel).setText(f"Seçili gün: {L.fmt_date(self.selected)}")
        self._fill(self.day_card, [e for e in self.events if e.day == self.selected], False)

    def _fill(self, card: Card, events: list[CalendarEvent], with_date: bool) -> None:
        # Başlık etiketini koru, gerisini temizle.
        while card.body.count() > 1:
            item = card.body.takeAt(1)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
            elif item.layout():
                clear_layout(item.layout())
        if not events:
            card.body.addWidget(EmptyState("Kayıt yok", "Bu tarihte takvimde bir son başvuru, görev veya etkinlik yok."))
            return
        for e in events[:40]:
            label = KIND[e.kind][0]
            title = e.title.split(": ", 1)[-1]
            meta = label + (f"  •  {e.detail}" if e.detail else "") + ("  •  ★ takipte" if e.tracked else "")
            pill = _pill(L.fmt_date(e.day) if with_date else label, color(e.kind), color(e.kind, soft=True))
            row = OppRow(title, meta, icon=KIND[e.kind][3], pill=pill)
            if e.opportunity_id:
                row.clicked.connect(lambda oid=e.opportunity_id: self.open_opportunity.emit(oid))
            card.body.addWidget(row)

    def _export(self) -> None:
        events = [e for e in self.events if e.kind in ("deadline", "deadline_unverified", "task") and e.tracked]
        if not events:
            events = [e for e in self.events if e.kind == "deadline"]
        path, _ = QFileDialog.getSaveFileName(self, "Takvimi kaydet", str(config.EXPORTS_DIR / "firsatradar.ics"),
                                              "Takvim (*.ics)")
        if not path:
            return
        ics = build_calendar([(f"{e.kind}-{e.opportunity_id}-{e.day:%Y%m%d}-{i}", e.title, e.day, e.url, e.detail)
                              for i, e in enumerate(events)])
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(ics)


