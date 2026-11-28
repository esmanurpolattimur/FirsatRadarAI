"""Başvurularım: durum takibi, görev listesi, notlar ve durum geçmişi (bölüm 10)."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDateEdit, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QPlainTextEdit, QPushButton, QSplitter, QToolButton, QVBoxLayout, QWidget,
)

from app.applications.application_manager import ACTIVE, FINISHED, WAITING, ApplicationManager, ApplicationView
from app.database.models import ApplicationStatus as A
from app.database.repository import SubmissionNotConfirmedError
from app.portfolio.validation import ValidationError
from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import TextLabel, Badge, Card, EmptyState, LinkLabel, Notice, clear_layout, page_header, scroll_page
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


class ApplicationsPage(QWidget):
    open_opportunity = Signal(int)

    def __init__(self, data: UIData, manager: ApplicationManager | None = None) -> None:
        super().__init__()
        self.setObjectName("Page")
        self.data = data
        self.am = manager or ApplicationManager(data.db)
        self.views: list[ApplicationView] = []
        self.current: ApplicationView | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 22)
        root.setSpacing(10)
        root.addWidget(page_header(
            "Başvurularım",
            "Takibe aldığın fırsatlar, hazırlık görevleri ve başvuru durumları. “Başvuru yapıldı” durumu yalnızca "
            "senin onayınla işaretlenir; uygulama hiçbir yere başvuru göndermez."))

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        left = Card()
        self.filter = QComboBox()
        for label, sts in FILTERS:
            self.filter.addItem(label, sts)
        self.filter.currentIndexChanged.connect(lambda _: self.refresh())
        left.body.addWidget(self.filter)
        self.list = QListWidget()
        self.list.setStyleSheet(
            "QListWidget { background: transparent; border: none; }"
            "QListWidget::item { padding: 8px; border-radius: 6px; }"
            f"QListWidget::item:selected {{ background: {t.SURFACE_2}; border-left: 3px solid {t.PURPLE}; }}")
        self.list.setWordWrap(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.currentRowChanged.connect(self._select)
        left.body.addWidget(self.list, 1)
        hint = QLabel("Fırsat detayından veya “Sana özel” ekranından “Takibe al” ile ekleyebilirsin.")
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        left.body.addWidget(hint)
        left.setMinimumWidth(280)
        left.setMaximumWidth(440)
        splitter.addWidget(left)

        self.detail_content = QWidget()
        self.detail_content.setObjectName("Page")
        self.detail = QVBoxLayout(self.detail_content)
        self.detail.setContentsMargins(0, 0, 8, 0)
        self.detail.setSpacing(12)
        splitter.addWidget(scroll_page(self.detail_content))
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([360, 800])
        root.addWidget(splitter, 1)

    # ------------------------------------------------------------------ #
    def has_unsaved_input(self) -> bool:
        """Not veya yeni görev alanında kaydedilmemiş yazı var mı (arka plan yenilemesi silmesin)."""
        if self.current is None:
            return False
        try:
            notes_dirty = self.notes.toPlainText().strip() != (self.current.notes or "").strip()
            return notes_dirty or bool(self.new_task.text().strip())
        except RuntimeError:  # bileşen silinmiş
            return False

    def refresh(self, select_id: int | None = None) -> None:
        keep = select_id or (self.current.id if self.current else None)
        self.views = self.am.list(self.filter.currentData())
        self.list.blockSignals(True)
        self.list.clear()
        target = 0
        for i, v in enumerate(self.views):
            done, total = v.progress
            when = L.days_left_text(v.deadline, self.am.today()) if v.deadline else "Tarih doğrulanmadı"
            item = QListWidgetItem(f"{v.opportunity_title}\n{L.APPLICATION[v.status]} · {done}/{total} görev · {when}")
            item.setData(Qt.ItemDataRole.UserRole, v.id)
            self.list.addItem(item)
            if v.id == keep:
                target = i
        self.list.blockSignals(False)
        if self.views:
            self.list.setCurrentRow(target)
            self._select(target)
        else:
            self.current = None
            clear_layout(self.detail)
            card = Card()
            card.body.addWidget(EmptyState("Bu listede başvuru yok",
                                           "Bir fırsatı takibe aldığında hazırlık görevleriyle birlikte burada görünür."))
            self.detail.addWidget(card)
            self.detail.addStretch(1)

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
