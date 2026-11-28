"""Basit salt okunur tablo yardımcısı."""

from __future__ import annotations

from typing import Callable, Sequence

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QHeaderView, QTableWidget, QTableWidgetItem


def make_table(headers: Sequence[str], stretch_col: int = 0) -> QTableWidget:
    tbl = QTableWidget(0, len(headers))
    tbl.setHorizontalHeaderLabels(list(headers))
    tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    tbl.setAlternatingRowColors(True)
    tbl.setShowGrid(False)
    tbl.verticalHeader().hide()
    tbl.verticalHeader().setDefaultSectionSize(34)
    hh = tbl.horizontalHeader()
    hh.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    for c in range(len(headers)):
        hh.setSectionResizeMode(c, QHeaderView.ResizeMode.Stretch if c == stretch_col
                                else QHeaderView.ResizeMode.ResizeToContents)
    return tbl


def fill_table(tbl: QTableWidget, rows: Sequence[Sequence[object]],
               colors: Callable[[int, int], str | None] | None = None,
               tooltips: Callable[[int, int], str | None] | None = None) -> None:
    tbl.setRowCount(len(rows))
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            item = QTableWidgetItem("" if value is None else str(value))
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            if colors and (col := colors(r, c)):
                item.setForeground(QColor(col))
            if tooltips and (tip := tooltips(r, c)):
                item.setToolTip(tip)
            tbl.setItem(r, c, item)
