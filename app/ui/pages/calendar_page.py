"""Takvim: son başvuru, başlangıç ve etkinlik tarihleri ile hazırlık görevleri."""

from __future__ import annotations

from datetime import date, timedelta

from PySide6.QtCore import QDate, QLocale, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QTextCharFormat
from PySide6.QtWidgets import (
    QCalendarWidget, QCheckBox, QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
    QVBoxLayout, QWidget,
)

import config
from app.notifications.calendar_export import build_calendar
from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import Card, page_header
from app.ui.data import CalendarEvent, UIData, calendar_events

COLORS = {"deadline": t.RED, "deadline_unverified": t.AMBER, "task": t.PURPLE, "start": t.GREEN, "event": t.BLUE}
LEGEND = [("deadline", "Son başvuru (resmî)"), ("deadline_unverified", "Son başvuru (doğrulanmadı)"),
          ("task", "Görev"), ("start", "Başvuru başlangıcı"), ("event", "Etkinlik")]


class CalendarPage(QWidget):
    open_opportunity = Signal(int)

    def __init__(self, data: UIData) -> None:
        super().__init__()
        self.setObjectName("Page")
        self.data = data
        self.events: list[CalendarEvent] = []
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 22)
        root.setSpacing(10)
        root.addWidget(page_header("Takvim", "Son başvuru tarihleri, etkinlikler ve hazırlık görevlerin. "
                                             "Yalnızca kaynaktan alınmış tarihler gösterilir; tahminler burada yer almaz."))
        bar = QHBoxLayout()
        self.tracked_only = QCheckBox("Yalnızca takip ettiklerim")
        self.tracked_only.toggled.connect(lambda _: self.refresh())
        bar.addWidget(self.tracked_only)
        for key, label in LEGEND:
            dot = QLabel(f"<span style='color:{COLORS[key]}'>●</span> {label}")
            dot.setObjectName("Muted")
            bar.addWidget(dot)
        bar.addStretch(1)
        export = QPushButton("Takvimi dışa aktar (.ics)")
        export.clicked.connect(self._export)
        bar.addWidget(export)
        root.addLayout(bar)

        body = QHBoxLayout()
        body.setSpacing(14)
        cal_card = Card()
        self.calendar = QCalendarWidget()
        self.calendar.setGridVisible(False)
        self.calendar.setFirstDayOfWeek(Qt.DayOfWeek.Monday)
        self.calendar.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.calendar.setLocale(QLocale(QLocale.Language.Turkish, QLocale.Country.Turkey))
        self.calendar.setStyleSheet(
            f"QCalendarWidget QWidget#qt_calendar_navigationbar {{ background: {t.SURFACE}; }}"
            f"QCalendarWidget QToolButton {{ color: {t.TEXT}; background: transparent; font-weight: 600; }}"
            f"QCalendarWidget QAbstractItemView {{ background: {t.SURFACE}; selection-background-color: {t.PURPLE};"
            f" selection-color: white; outline: none; }}"
            f"QCalendarWidget QAbstractItemView:disabled {{ color: {t.GRAY}; }}")
        self.calendar.setMinimumSize(520, 380)
        self.calendar.selectionChanged.connect(self._show_day)
        self.calendar.currentPageChanged.connect(lambda *_: self.refresh())
        cal_card.body.addWidget(self.calendar)
        body.addWidget(cal_card, 3)

        side = QVBoxLayout()
        self.day_card = Card("Seçili gün")
        self.day_list = self._list()
        self.day_card.body.addWidget(self.day_list)
        self.up_card = Card("Önümüzdeki 30 gün")
        self.up_list = self._list()
        self.up_card.body.addWidget(self.up_list)
        side.addWidget(self.day_card, 1)
        side.addWidget(self.up_card, 2)
        body.addLayout(side, 2)
        root.addLayout(body, 1)

    def _list(self) -> QListWidget:
        lw = QListWidget()
        lw.setWordWrap(True)
        lw.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        lw.setStyleSheet("QListWidget { background: transparent; border: none; }"
                         "QListWidget::item { padding: 6px; border-radius: 6px; }")
        lw.itemDoubleClicked.connect(lambda it: it.data(Qt.ItemDataRole.UserRole)
                                     and self.open_opportunity.emit(it.data(Qt.ItemDataRole.UserRole)))
        return lw

    # ------------------------------------------------------------------ #
    def _range(self) -> tuple[date, date]:
        y, m = self.calendar.yearShown(), self.calendar.monthShown()
        first = date(y, m, 1)
        return first - timedelta(days=7), (first + timedelta(days=40))

    def refresh(self) -> None:
        start, end = self._range()
        today = self.data.today()
        self.events = calendar_events(self.data.db, min(start, today), max(end, today + timedelta(days=30)),
                                      self.tracked_only.isChecked())
        self.calendar.setDateTextFormat(QDate(), QTextCharFormat())  # temizle
        by_day: dict[date, list[CalendarEvent]] = {}
        for e in self.events:
            by_day.setdefault(e.day, []).append(e)
        for day, evs in by_day.items():
            fmt = QTextCharFormat()
            top = evs[0].kind  # sıralama: resmî son tarih > doğrulanmamış > görev > başlangıç > etkinlik
            c = QColor(COLORS[top])
            fmt.setForeground(QBrush(c))
            fmt.setFontWeight(700)
            bg = QColor(c)
            bg.setAlpha(45)
            fmt.setBackground(QBrush(bg))
            fmt.setToolTip("\n".join(e.title for e in evs[:8]) + (f"\n… +{len(evs) - 8}" if len(evs) > 8 else ""))
            self.calendar.setDateTextFormat(QDate(day.year, day.month, day.day), fmt)
        tfmt = self.calendar.dateTextFormat(QDate(today.year, today.month, today.day))
        tfmt.setFontUnderline(True)
        self.calendar.setDateTextFormat(QDate(today.year, today.month, today.day), tfmt)
        self._fill(self.up_list, [e for e in self.events if today <= e.day <= today + timedelta(days=30)], True)
        self._show_day()

    def _show_day(self) -> None:
        d = self.calendar.selectedDate().toPython()
        self.day_card.findChild(QLabel).setText(f"Seçili gün: {L.fmt_date(d)}")
        self._fill(self.day_list, [e for e in self.events if e.day == d], False)

    def _fill(self, lw: QListWidget, events: list[CalendarEvent], with_date: bool) -> None:
        lw.clear()
        if not events:
            it = QListWidgetItem("Bu aralıkta kayıt yok.")
            it.setForeground(QColor(t.TEXT_MUTED))
            lw.addItem(it)
            return
        for e in events[:200]:
            text = (f"{L.fmt_date(e.day)} · " if with_date else "") + e.title + ("  ★" if e.tracked else "")
            if e.detail:
                text += f"\n{e.detail}"
            it = QListWidgetItem(text)
            it.setForeground(QColor(COLORS[e.kind]))
            it.setData(Qt.ItemDataRole.UserRole, e.opportunity_id)
            it.setToolTip("Çift tıklayınca fırsat ayrıntısı açılır." + ("\n★ Takip ettiğin başvuru" if e.tracked else ""))
            lw.addItem(it)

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
