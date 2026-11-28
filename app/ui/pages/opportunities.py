from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QTableView

from app.database.models import OpportunityCategory, OpportunityStatus
from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import Card, EmptyState
from app.ui.data import OpportunityRow, UIData
from app.ui.pages.base import Page

COLUMNS = ["Başlık", "Kurum", "Kategori", "Son başvuru", "Durum", "Uygunluk", "Doğrulama", "Kaynak"]


class OpportunityTableModel(QAbstractTableModel):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[OpportunityRow] = []
        self.today = None

    def set_rows(self, rows: list[OpportunityRow], today) -> None:
        self.beginResetModel()
        self.rows, self.today = rows, today
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()) -> int:  # noqa: N802
        return len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):  # noqa: N802
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return COLUMNS[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        r = self.rows[index.row()]
        col = index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            if col == 0:
                return r.title
            if col == 1:
                return r.organization or "—"
            if col == 2:
                return L.CATEGORY[r.category]
            if col == 3:
                if r.deadline is None:
                    return "Bilinmiyor"
                return L.fmt_date(r.deadline) + ("" if r.deadline_official else " ?")
            if col == 4:
                return L.STATUS[r.status][0]
            if col == 5:
                if r.match_score is None:
                    return "—"
                return f"{r.match_score:.0f}" + (" ⚠" if r.has_blockers else "")
            if col == 6:
                return L.VERIFICATION[r.verification][0]
            if col == 7:
                return str(r.source_count)
        if role == Qt.ItemDataRole.ForegroundRole:
            if col == 4:
                return QColor(L.STATUS[r.status][1])
            if col == 6:
                return QColor(L.VERIFICATION[r.verification][1])
            if col == 3 and r.deadline and not r.deadline_official:
                return QColor(t.AMBER)
            if col == 5 and r.match_score is not None:
                from app.ui.pages.for_you import score_color

                return QColor(score_color(r.match_score, r.has_blockers))
        if role == Qt.ItemDataRole.ToolTipRole:
            if col == 0:
                return f"{r.title}\n{r.primary_url}"
            if col == 7:
                return f"{r.source_count} kaynak bağlantısı"
            if col == 5 and r.has_blockers:
                return "Zorunlu bir şart karşılanmıyor olabilir; ayrıntılara bakın."
            if col == 3 and r.deadline and not r.deadline_official:
                return "Bu tarih resmî kaynaktan doğrulanmadı."
        if role == Qt.ItemDataRole.UserRole:  # sıralama anahtarı
            if col == 3:
                return r.deadline.toordinal() if r.deadline else 10**9
            if col == 5:
                return r.match_score if r.match_score is not None else -1
            return self.data(index, Qt.ItemDataRole.DisplayRole)
        return None


class _Proxy(QSortFilterProxyModel):
    def __init__(self) -> None:
        super().__init__()
        self.text = ""
        self.status: OpportunityStatus | None = None
        self.hide_closed = True
        self.setSortRole(Qt.ItemDataRole.UserRole)

    def filterAcceptsRow(self, source_row, source_parent) -> bool:  # noqa: N802
        r: OpportunityRow = self.sourceModel().rows[source_row]
        if self.status is not None and r.status != self.status:
            return False
        if self.status is None and self.hide_closed and r.status in (OpportunityStatus.CLOSED, OpportunityStatus.CANCELLED):
            return False
        if self.text:
            hay = f"{r.title} {r.organization or ''} {r.subcategory or ''}".lower()
            return all(word in hay for word in self.text.lower().split())
        return True


class OpportunitiesPage(Page):
    open_opportunity = Signal(int)

    def __init__(self, data: UIData, title: str, subtitle: str,
                 categories: list[OpportunityCategory] | None = None) -> None:
        self.title, self.subtitle = title, subtitle
        super().__init__(data)
        self.categories = categories

        filters = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Başlık, kurum veya tür ara…")
        self.search.textChanged.connect(self._apply_filter)
        self.status = QComboBox()
        self.status.addItem("Açık ve yaklaşanlar", None)
        for st in OpportunityStatus:
            if st != OpportunityStatus.PREDICTED:
                self.status.addItem(L.STATUS[st][0], st)
        self.status.currentIndexChanged.connect(self._apply_filter)
        self.count = QLabel()
        self.count.setObjectName("Muted")
        filters.addWidget(self.search, 2)
        filters.addWidget(self.status, 1)
        filters.addStretch(1)
        filters.addWidget(self.count)
        self.root.addLayout(filters)

        self.model = OpportunityTableModel()
        self.proxy = _Proxy()
        self.proxy.setSourceModel(self.model)
        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(3, Qt.SortOrder.AscendingOrder)
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(34)
        hh = self.table.horizontalHeader()
        hh.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for c in range(1, len(COLUMNS)):
            hh.setSectionResizeMode(c, QHeaderView.ResizeMode.Interactive)
        for c, w in {1: 130, 2: 140, 3: 110, 4: 130, 5: 80, 6: 115, 7: 60}.items():
            self.table.setColumnWidth(c, w)
        hh.setMinimumSectionSize(60)
        self.table.doubleClicked.connect(self._open)
        self.table.activated.connect(self._open)
        self.root.addWidget(self.table, 1)

        self.empty = Card()
        self.empty.body.addWidget(EmptyState(
            "Bu bölümde henüz fırsat yok",
            "Kaynak taraması (Aşama 4) eklendiğinde fırsatlar burada listelenecek. "
            "Gerçek veri yokken sahte ilan gösterilmez."))
        self.root.addWidget(self.empty)

    def refresh(self) -> None:
        rows = self.data.opportunities(self.categories)
        self.model.set_rows(rows, self.data.today())
        self._apply_filter()

    def _apply_filter(self) -> None:
        self.proxy.text = self.search.text().strip()
        self.proxy.status = self.status.currentData()
        self.proxy.invalidate()
        total, shown = self.model.rowCount(), self.proxy.rowCount()
        self.count.setText(f"{shown} / {total} fırsat")
        self.empty.setVisible(total == 0)
        self.table.setVisible(total > 0)

    def _open(self, index) -> None:
        row = self.model.rows[self.proxy.mapToSource(index).row()]
        self.open_opportunity.emit(row.id)
