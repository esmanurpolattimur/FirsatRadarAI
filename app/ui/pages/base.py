from __future__ import annotations

from PySide6.QtWidgets import QVBoxLayout, QWidget

from app.ui.components.widgets import page_header
from app.ui.data import UIData


class Page(QWidget):
    """Bütün ekranların tabanı. `refresh()` görünür olunca çağrılır."""

    title = ""
    subtitle: str | None = None

    def __init__(self, data: UIData) -> None:
        super().__init__()
        self.setObjectName("Page")
        self.data = data
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(28, 22, 28, 22)
        self.root.setSpacing(14)
        self.root.addWidget(page_header(self.title, self.subtitle))

    def refresh(self) -> None:  # pragma: no cover - alt sınıflar uygular
        pass


class PlaceholderPage(Page):
    """Henüz geliştirilmemiş modül. Tamamlanmış gibi gösterilmez."""

    def __init__(self, data: UIData, title: str, subtitle: str, phase: str, details: str) -> None:
        self.title, self.subtitle = title, subtitle
        super().__init__(data)
        from app.ui.components.widgets import Card, EmptyState

        card = Card()
        card.body.addWidget(EmptyState(f"Bu modül {phase} kapsamında geliştirilecek", details))
        self.root.addWidget(card)
        self.root.addStretch(1)
