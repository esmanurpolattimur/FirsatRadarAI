"""Hazırlık merkezi: geçmiş dönemlere dayalı tahminler (bölüm 7). Resmî duyurulardan
ayrı ve her zaman "TAHMİN" etiketiyle gösterilir."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)
from app.ai.prediction import PredictionEngine, PredictionView, list_predictions, start_preparation
from app.database.models import Confidence, Task
from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import TextLabel, Badge, Card, EmptyState, LinkLabel, Notice, clear_layout, page_header, scroll_page
from app.ui.data import UIData
from app.ui.workers import TaskThread

CONF_COLORS = {Confidence.HIGH: t.GREEN, Confidence.MEDIUM: t.BLUE, Confidence.LOW: t.GRAY}
HORIZONS = [("Önümüzdeki 3 ay", 92), ("Önümüzdeki 6 ay", 183), ("Önümüzdeki 12 ay", 400)]


class PredictionCard(Card):
    def __init__(self, v: PredictionView, accuracy: dict, page: "PreparationPage") -> None:
        super().__init__()
        self.setStyleSheet(f"QFrame#Card {{ border-left: 3px solid {t.PURPLE}; }}")
        head = QHBoxLayout()
        head.addWidget(Badge("TAHMİN", t.PURPLE))
        head.addWidget(Badge(f"Güven: {L.CONFIDENCE[v.confidence]}", CONF_COLORS[v.confidence]))
        head.addWidget(Badge(f"Uygunluk {v.relevance:.0f}", t.BLUE))
        head.addStretch(1)
        self.body.addLayout(head)
        title = TextLabel(v.program_name)
        title.setWordWrap(True)
        title.setStyleSheet("font-size: 11pt; font-weight: 600;")
        self.body.addWidget(title)
        today = page.data.today()
        when = (f"Yeni dönem için tahmini açılış: <b>{L.fmt_date(v.start)} – {L.fmt_date(v.end)}</b>"
                + (" (şu an tahmini aralıkta)" if v.start <= today <= v.end else
                   f" ({(v.start - today).days} gün sonra başlıyor)"))
        w = QLabel(when)
        w.setTextFormat(Qt.TextFormat.RichText)
        self.body.addWidget(w)
        conf_acc = accuracy.get("by_confidence", {}).get(v.confidence.value)
        meta = QLabel(f"{v.history_count} geçmiş döneme dayanıyor."
                      + (f" Bu güven seviyesindeki tahminler geriye dönük testte %{conf_acc[1]} oranında "
                         f"tahmini aralığa düştü ({conf_acc[0]} örnek)." if conf_acc else ""))
        meta.setObjectName("Muted")
        meta.setWordWrap(True)
        self.body.addWidget(meta)
        for r in v.reasons[:2]:
            lbl = TextLabel("• " + r)
            lbl.setWordWrap(True)
            self.body.addWidget(lbl)

        src_row = QHBoxLayout()
        src_row.addWidget(QLabel("Geçmiş duyurular:"))
        for i, url in enumerate(v.sources[-5:]):
            src_row.addWidget(LinkLabel(url, f"[{i + 1}]"))
        src_row.addStretch(1)
        self.body.addLayout(src_row)

        tasks_title = QLabel("Hazırlık görevleri")
        tasks_title.setStyleSheet("font-weight: 600; margin-top: 4px;")
        self.body.addWidget(tasks_title)
        if v.started_tasks:
            for tid, title_, done in v.started_tasks:
                cb = QCheckBox(title_)
                cb.setChecked(done)
                cb.toggled.connect(lambda val, task_id=tid: page.toggle_task(task_id, val))
                self.body.addWidget(cb)
        else:
            for i, task in enumerate(v.tasks, 1):
                self.body.addWidget(TextLabel(f"{i}. {task}"))
            start = QPushButton("Hazırlığa başla (görevleri takip et)")
            start.setObjectName("Primary")
            start.clicked.connect(lambda: page.start(v.id))
            self.body.addWidget(start, alignment=Qt.AlignmentFlag.AlignLeft)
        disc = TextLabel(v.disclaimer)
        disc.setStyleSheet(f"color: {t.AMBER};")
        disc.setWordWrap(True)
        self.body.addWidget(disc)


class PreparationPage(QWidget):
    def __init__(self, data: UIData, source_manager=None) -> None:
        super().__init__()
        self.setObjectName("Page")
        self.data = data
        self.sm = source_manager
        self.engine = PredictionEngine(data.db)
        self._thread = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 8)
        outer.setSpacing(10)
        outer.addWidget(page_header(
            "Hazırlık merkezi",
            "Geçmiş yıllardaki resmî çağrı duyurularından hareketle yaklaşan dönemlerin tahmini. "
            "Tahminler resmî başvuru tarihi değildir ve takvimde gösterilmez."))
        self.summary = Notice("")
        outer.addWidget(self.summary)
        bar = QHBoxLayout()
        self.horizon = QComboBox()
        for label, days in HORIZONS:
            self.horizon.addItem(label, days)
        self.horizon.setCurrentIndex(2)
        self.conf = QComboBox()
        self.conf.addItem("Bütün güven seviyeleri", None)
        self.conf.addItem("Orta ve yüksek güven", {Confidence.MEDIUM, Confidence.HIGH})
        self.conf.addItem("Yalnızca yüksek güven", {Confidence.HIGH})
        self.relevant = QCheckBox("Yalnızca bana uygun olanlar")
        self.relevant.setChecked(True)
        self.refresh_btn = QPushButton("Geçmişi güncelle (TÜBİTAK arşivi)")
        self.refresh_btn.clicked.connect(self._refresh_history)
        self.refresh_btn.setEnabled(source_manager is not None)
        self.status = QLabel()
        self.status.setObjectName("Muted")
        for w in (self.horizon, self.conf, self.relevant):
            bar.addWidget(w)
        bar.addStretch(1)
        bar.addWidget(self.status)
        bar.addWidget(self.refresh_btn)
        outer.addLayout(bar)
        for sig in (self.horizon.currentIndexChanged, self.conf.currentIndexChanged):
            sig.connect(lambda *_: self.refresh())
        self.relevant.toggled.connect(lambda *_: self.refresh())
        self.content = QWidget()
        self.content.setObjectName("Page")
        self.list = QVBoxLayout(self.content)
        self.list.setContentsMargins(0, 4, 8, 14)
        self.list.setSpacing(12)
        outer.addWidget(scroll_page(self.content), 1)

    def refresh(self) -> None:
        acc = self.engine.accuracy()
        if acc["backtest_count"]:
            parts = ", ".join(f"{L.CONFIDENCE[Confidence(c)].lower()} güvende %{pct} ({n})"
                              for c, (n, pct) in acc["by_confidence"].items())
            self.summary.setText(
                f"Yöntemin geriye dönük testi: {acc['backtest_count']} program için son dönem, önceki dönemlerden "
                f"tahmin edildi. Gerçek açılış tarihi tahmini aralığa %{acc['backtest_within']} oranında düştü "
                f"({parts}); ortanca dışı büyük sapmalar program takviminin değiştiği yıllardan geliyor."
                + (f" Gerçekleşen tahminlerde ortalama hata: {acc['live_mae']} gün." if acc["live_count"] else ""))
        else:
            self.summary.setText("Henüz geçmiş dönem verisi yok. “Geçmişi güncelle” ile TÜBİTAK duyuru arşivini "
                                 "taratın (ilk seferde birkaç dakika sürer).")
        clear_layout(self.list)
        views = list_predictions(self.data.db, horizon_days=self.horizon.currentData(),
                                 relevant_only=self.relevant.isChecked(), confidences=self.conf.currentData(),
                                 today=self.data.today())
        self.status.setText(f"{len(views)} tahmin")
        if not views:
            card = Card()
            card.body.addWidget(EmptyState("Bu filtrelerle tahmin yok",
                                           "Süreyi uzatmayı veya “Yalnızca bana uygun olanlar”ı kapatmayı deneyin."))
            self.list.addWidget(card)
        for v in views[:60]:
            self.list.addWidget(PredictionCard(v, acc, self))
        self.list.addStretch(1)

    def start(self, prediction_id: int) -> None:
        start_preparation(self.data.db, prediction_id)
        self.refresh()

    def toggle_task(self, task_id: int, done: bool) -> None:
        from app.database.models import utcnow

        with self.data.db.session() as s:
            task = s.get(Task, task_id)
            task.is_done, task.done_at = done, (utcnow() if done else None)

    def _refresh_history(self) -> None:
        if self._thread is not None and self._thread.isRunning():
            return
        self.refresh_btn.setEnabled(False)
        self.status.setText("TÜBİTAK arşivi taranıyor…")

        def work():
            r = self.engine.refresh_history(self.sm.client)
            self.engine.predict_all()
            return r

        self._thread = TaskThread(work, self)
        self._thread.succeeded.connect(self._done)
        self._thread.failed.connect(lambda msg: (self.status.setText(f"Başarısız: {msg}"),
                                                 self.refresh_btn.setEnabled(True)))
        self._thread.start()

    def _done(self, r: dict) -> None:
        self.refresh_btn.setEnabled(True)
        self.refresh()
        self.status.setText(f"{r['added']} yeni geçmiş kaydı eklendi.")

