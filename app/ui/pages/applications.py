"""Başvurularım: durum takibi, görev listesi, notlar ve durum geçmişi (bölüm 10)."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDateEdit, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMessageBox, QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget,
)

from app.applications.application_manager import ACTIVE, FINISHED, WAITING, ApplicationManager, ApplicationView
from app.database.models import ApplicationStatus as A
from app.database.repository import SubmissionNotConfirmedError
from app.portfolio.validation import ValidationError
from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import (
    Badge, Card, EmptyState, LinkLabel, MetricCard, Notice, ScrollPage, TextLabel, clear_layout, page_header,
)
from app.ui.data import UIData

STATUS_COLORS = {A.DISCOVERED: t.GRAY, A.REVIEWING: t.BLUE, A.ELIGIBLE: t.BLUE, A.PREPARING: t.PURPLE,
                 A.SUBMITTED: t.AMBER, A.ACCEPTED: t.GREEN, A.REJECTED: t.RED, A.COMPLETED: t.GREEN,
                 A.WITHDRAWN: t.GRAY}
FILTERS = [("Aktif başvurular", ACTIVE), ("Sonuç bekleyenler", WAITING), ("Sonuçlananlar", FINISHED),
           ("Hepsi", None)]


class TaskRow(QWidget):
    def __init__(self, task, today, on_toggle, on_delete, on_move, on_date) -> None:
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        self.check = QCheckBox(task.title)
        self.check.setChecked(task.is_done)
        if task.is_done:
            self.check.setStyleSheet(f"color: {t.TEXT_MUTED}; text-decoration: line-through;")
        self.check.toggled.connect(lambda v: on_toggle(task.id, v))
        lay.addWidget(self.check, 1)
        due = QDateEdit()
        due.setCalendarPopup(True)
        due.setDisplayFormat("dd.MM.yyyy")
        due.setSpecialValueText("Tarih yok")
        due.setMinimumDate(QDate(2000, 1, 1))
        due.setDate(QDate(task.due_date.year, task.due_date.month, task.due_date.day) if task.due_date
                    else due.minimumDate())
        due.setFixedWidth(130)
        due.dateChanged.connect(lambda d: on_date(task.id, None if d == due.minimumDate() else d.toPython()))
        if task.due_date and not task.is_done and task.due_date < today:
            due.setStyleSheet(f"color: {t.RED};")
            due.setToolTip("Gecikti")
        lay.addWidget(due)
        for text, delta, tip in (("↑", -1, "Yukarı taşı"), ("↓", 1, "Aşağı taşı")):
            b = QToolButton()
            b.setText(text)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, d=delta: on_move(task.id, d))
            lay.addWidget(b)
        rm = QToolButton()
        rm.setText("✕")
        rm.setToolTip("Görevi sil")
        rm.clicked.connect(lambda: on_delete(task.id))
        lay.addWidget(rm)


class ApplicationsPage(ScrollPage):
    open_opportunity = Signal(int)

    COLUMNS = ["Fırsat", "Son başvuru", "Durum", "Sonraki adım", "Başvuru tarihi"]

    def __init__(self, data: UIData, manager: ApplicationManager | None = None) -> None:
        super().__init__()
        self.data = data
        self.am = manager or ApplicationManager(data.db)
        self.views: list[ApplicationView] = []
        self.current: ApplicationView | None = None
        self.body.addWidget(page_header(
            "Başvuru Takibi",
            "Başvurularının durumunu ve sıradaki adımlarını yönet. “Başvuru yapıldı” durumu yalnızca senin "
            "onayınla işaretlenir; uygulama hiçbir yere başvuru göndermez."))
        self.metrics = QGridLayout()
        self.metrics.setSpacing(14)
        self.m_total = MetricCard("Toplam", "0", "Tüm başvurular")
        self.m_active = MetricCard("Devam ediyor", "0", "Aktif süreçler")
        self.m_done = MetricCard("Tamamlandı", "0", "Sonuçlanan süreçler")
        for i, m in enumerate((self.m_total, self.m_active, self.m_done)):
            self.metrics.addWidget(m, 0, i)
        self.body.addLayout(self.metrics)

        bar = QHBoxLayout()
        self.filter = QComboBox()
        for label, sts in FILTERS:
            self.filter.addItem(label, sts)
        self.filter.currentIndexChanged.connect(lambda _: self.refresh())
        bar.addWidget(self.filter)
        hint = QLabel("Fırsat ayrıntısından veya “Sana Özel” ekranından “Takibe al” ile ekleyebilirsin.")
        hint.setObjectName("Muted")
        bar.addWidget(hint, 1)
        self.body.addLayout(bar)

        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for c in range(1, len(self.COLUMNS)):
            hh.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setDefaultSectionSize(38)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        hh.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.table.currentCellChanged.connect(lambda r, *_: self._select(r))
        self.body.addWidget(self.table)

        self.detail = QVBoxLayout()
        self.detail.setSpacing(12)
        self.body.addLayout(self.detail)
        self.body.addStretch(1)

    # ------------------------------------------------------------------ #
    def has_unsaved_input(self) -> bool:
        """Not veya yeni görev alanında kaydedilmemiş yazı var mı (arka plan yenilemesi silmesin)."""
        if self.current is None:
            return False
        try:
            notes_dirty = self.notes.toPlainText().strip() != (self.current.notes or "").strip()
            return notes_dirty or bool(self.new_task.text().strip())
        except (RuntimeError, AttributeError):  # bileşen silinmiş / henüz yok
            return False

    @staticmethod
    def next_step(v: ApplicationView) -> str:
        todo = next((t_.title for t_ in v.tasks if not t_.is_done), None)
        if v.status in (A.ACCEPTED, A.REJECTED, A.COMPLETED, A.WITHDRAWN):
            return "—"
        if v.status == A.SUBMITTED:
            return "Sonucu takip et"
        return todo or "Durumu güncelle"

    def refresh(self, select_id: int | None = None) -> None:
        keep = select_id or (self.current.id if self.current else None)
        all_views = self.am.list()
        self.m_total.value.setText(str(len(all_views)))
        self.m_active.value.setText(str(sum(v.status in ACTIVE + WAITING for v in all_views)))
        self.m_done.value.setText(str(sum(v.status in FINISHED for v in all_views)))
        self.views = self.am.list(self.filter.currentData())
        today = self.am.today()
        tz = self.data.timezone()
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.views))
        target = 0
        for i, v in enumerate(self.views):
            done, total = v.progress
            dl = (L.fmt_date(v.deadline) + f" ({L.days_left_text(v.deadline, today)})") if v.deadline \
                else "Doğrulanmadı"
            cells = [v.opportunity_title, dl, f"{L.APPLICATION[v.status]} · {done}/{total} görev",
                     self.next_step(v), L.fmt_datetime(v.submitted_at, tz) if v.submitted_at else "—"]
            for c, text in enumerate(cells):
                it = QTableWidgetItem(text)
                if c == 2:
                    it.setForeground(QBrush(QColor(STATUS_COLORS[v.status])))
                if c == 1 and v.deadline and v.deadline < today and v.status in ACTIVE:
                    it.setForeground(QBrush(QColor(t.RED)))
                self.table.setItem(i, c, it)
            if v.id == keep:
                target = i
        self.table.blockSignals(False)
        # Tablo sayfayla birlikte kayar: yüksekliği satır sayısına göre (iç kaydırma çubuğu yok).
        self.table.setFixedHeight(self.table.horizontalHeader().sizeHint().height() + 4
                                  + 38 * max(1, len(self.views)))
        if self.views:
            self.table.selectRow(target)
            self._select(target)
        else:
            self.current = None
            clear_layout(self.detail)
            card = Card()
            card.body.addWidget(EmptyState("Bu listede başvuru yok",
                                           "Bir fırsatı takibe aldığında hazırlık görevleriyle birlikte burada görünür."))
            self.detail.addWidget(card)

    def _select(self, row: int) -> None:
        if row < 0 or row >= len(self.views):
            return
        self.current = self.am.get(self.views[row].id)
        self._render()

    def _render(self) -> None:
        v = self.current
        clear_layout(self.detail)
        today = self.am.today()

        head = Card()
        title = TextLabel(v.opportunity_title)
        title.setObjectName("PageTitle")
        title.setStyleSheet("font-size: 14pt;")
        title.setWordWrap(True)
        head.body.addWidget(title)
        meta = QHBoxLayout()
        meta.addWidget(Badge(L.APPLICATION[v.status], STATUS_COLORS[v.status]))
        meta.addWidget(Badge(L.CATEGORY[v.category], t.PURPLE))
        if v.match_score is not None:
            meta.addWidget(Badge(f"Uygunluk {v.match_score:.0f}", t.BLUE))
        meta.addStretch(1)
        head.body.addLayout(meta)
        dl = (f"Son başvuru: {L.fmt_date(v.deadline)} ({L.days_left_text(v.deadline, today)})"
              + ("" if v.deadline_official else " — resmî olarak doğrulanmadı")) if v.deadline \
            else "Son başvuru tarihi doğrulanmadı; resmî ilandan kontrol et."
        dll = QLabel(dl)
        dll.setStyleSheet(f"color: {t.TEXT if v.deadline_official else t.AMBER};")
        head.body.addWidget(dll)
        links = QHBoxLayout()
        open_btn = QPushButton("Fırsat ayrıntıları")
        open_btn.clicked.connect(lambda: self.open_opportunity.emit(v.opportunity_id))
        links.addWidget(open_btn)
        if v.official_url:
            links.addWidget(LinkLabel(v.official_url, "Resmî ilan ↗"))
        links.addStretch(1)
        head.body.addLayout(links)
        if v.submitted_at:
            head.body.addWidget(QLabel(f"Başvuru gönderildi (senin onayınla): "
                                       f"{L.fmt_datetime(v.submitted_at, self.data.timezone())}"))
        self.detail.addWidget(head)

        # Durum
        st = Card("Durum")
        row = QHBoxLayout()
        self.status_combo = QComboBox()
        for s_ in A:
            self.status_combo.addItem(L.APPLICATION[s_], s_)
        self.status_combo.setCurrentIndex(self.status_combo.findData(v.status))
        apply = QPushButton("Durumu güncelle")
        apply.setObjectName("Primary")
        apply.clicked.connect(self._apply_status)
        row.addWidget(self.status_combo, 1)
        row.addWidget(apply)
        st.body.addLayout(row)
        self.status_msg = QLabel()
        self.status_msg.setWordWrap(True)
        self.status_msg.hide()
        st.body.addWidget(self.status_msg)
        if v.history:
            tz = self.data.timezone()
            h = QLabel("Geçmiş: " + " → ".join(
                f"{L.APPLICATION[A(e['to'])]} ({L.fmt_datetime(datetime.fromisoformat(e['at']), tz)})"
                for e in v.history))
            h.setObjectName("Muted")
            h.setWordWrap(True)
            st.body.addWidget(h)
        self.detail.addWidget(st)

        # Görevler
        tasks = Card("Hazırlık görevleri")
        done, total = v.progress
        tasks.body.addWidget(QLabel(f"{done} / {total} tamamlandı"))
        if v.deadline is None and total:
            tasks.body.addWidget(Notice("Son tarih bilinmediği için görevlere otomatik tarih verilmedi."))
        for task in v.tasks:
            tasks.body.addWidget(TaskRow(task, today, self._toggle, self._delete_task, self._move, self._date))
        add = QHBoxLayout()
        self.new_task = QLineEdit()
        self.new_task.setPlaceholderText("Yeni görev")
        self.new_task.returnPressed.connect(self._add_task)
        add_btn = QPushButton("Ekle")
        add_btn.clicked.connect(self._add_task)
        add.addWidget(self.new_task, 1)
        add.addWidget(add_btn)
        tasks.body.addLayout(add)
        self.detail.addWidget(tasks)

        # Notlar
        notes = Card("Notlar")
        self.notes = QPlainTextEdit(v.notes or "")
        self.notes.setFixedHeight(90)
        self.notes.setPlaceholderText("Başvuru notları, iletişim kişileri, şifre OLMAYAN bilgiler…")
        save = QPushButton("Notu kaydet")
        save.clicked.connect(lambda: (self.am.set_notes(v.id, self.notes.toPlainText()), self._reload()))
        remove = QPushButton("Takipten çıkar")
        remove.setStyleSheet(f"QPushButton {{ color: {t.RED}; }}")
        remove.clicked.connect(self._remove)
        notes.body.addWidget(self.notes)
        nrow = QHBoxLayout()
        nrow.addWidget(save)
        nrow.addStretch(1)
        nrow.addWidget(remove)
        notes.body.addLayout(nrow)
        self.detail.addWidget(notes)
        self.detail.addStretch(1)

    # ------------------------------------------------------------------ #
    def _reload(self) -> None:
        self.refresh(self.current.id if self.current else None)

    def _apply_status(self) -> None:
        new = A(self.status_combo.currentData())
        v = self.current
        confirmed = False
        if new == A.SUBMITTED:
            confirmed = QMessageBox.question(
                self, "Başvuru gönderildi mi?",
                f"“{v.opportunity_title}” için başvurunu resmî sistem üzerinden GÖNDERDİĞİNİ onaylıyor musun?\n\n"
                "FırsatRadar AI başvuru göndermez; bu yalnızca senin kaydın içindir.") == QMessageBox.StandardButton.Yes
            if not confirmed:
                return
        try:
            self.am.set_status(v.id, new, user_confirmed=confirmed)
        except (SubmissionNotConfirmedError, ValidationError) as e:
            self.status_msg.setText(str(e))
            self.status_msg.setStyleSheet(f"color: {t.RED};")
            self.status_msg.show()
            return
        self._reload()

    def _toggle(self, task_id: int, done: bool) -> None:
        self.am.update_task(task_id, done=done)
        self._reload()

    def _date(self, task_id: int, due) -> None:
        self.am.update_task(task_id, due_date=due)

    def _move(self, task_id: int, delta: int) -> None:
        self.am.move_task(task_id, delta)
        self._reload()

    def _delete_task(self, task_id: int) -> None:
        self.am.delete_task(task_id)
        self._reload()

    def _add_task(self) -> None:
        try:
            self.am.add_task(self.current.id, self.new_task.text())
        except ValidationError:
            return
        self._reload()

    def _remove(self) -> None:
        v = self.current
        if QMessageBox.question(self, "Takipten çıkar",
                                f"“{v.opportunity_title}” takipten çıkarılsın mı? Görevler ve notlar silinir. "
                                "(Sonuçlanmış başvuruları silmek yerine “Vazgeçildi/Tamamlandı” durumunu kullanabilirsin.)"
                                ) == QMessageBox.StandardButton.Yes:
            self.am.delete(v.id)
            self.current = None
            self.refresh()
