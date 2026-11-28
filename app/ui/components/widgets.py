"""Tekrar kullanılan arayüz bileşenleri."""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from app.ui import theme as t


class TextLabel(QLabel):
    """Her zaman düz metin gösteren etiket. Kaynaktan gelen başlık/açıklama/kanıt için kullanılır:
    QLabel varsayılan olarak "<" içeren metni HTML sanıp içeriği yutabilir ("Sınıf<3" → "Sınıf")."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setText(text)


def esc(value) -> str:
    """Zengin metin (RichText) içine yerleştirilen dış kaynaklı değerler için HTML kaçışı."""
    import html as _html

    return _html.escape("" if value is None else str(value), quote=False)


class Card(QFrame):
    def __init__(self, title: str | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(16, 14, 16, 14)
        self.body.setSpacing(10)
        if title:
            lbl = QLabel(title)
            lbl.setObjectName("SectionTitle")
            self.body.addWidget(lbl)


class StatCard(Card):
    def __init__(self, label: str, value: str, accent: str = t.PURPLE, hint: str | None = None) -> None:
        super().__init__()
        self.setStyleSheet(f"QFrame#Card {{ border-top: 3px solid {accent}; }}")
        self.value = QLabel(value)
        self.value.setObjectName("StatValue")
        lbl = QLabel(label)
        lbl.setObjectName("StatLabel")
        self.body.setSpacing(2)
        self.body.addWidget(self.value)
        self.body.addWidget(lbl)
        if hint:
            h = QLabel(hint)
            h.setObjectName("Muted")
            h.setWordWrap(True)
            h.setStyleSheet("font-size: 8.5pt;")
            self.body.addWidget(h)
        self.body.addStretch(1)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)


class Badge(QLabel):
    def __init__(self, text: str, color: str) -> None:
        super().__init__(text)
        self.setObjectName("Badge")
        c = QColor(color)
        self.setStyleSheet(
            f"QLabel#Badge {{ color: {color}; background: rgba({c.red()},{c.green()},{c.blue()},0.15); }}")
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)


class EmptyState(QWidget):
    def __init__(self, title: str, message: str) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 18, 8, 18)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t1 = QLabel(title)
        t1.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t1.setStyleSheet("font-weight: 600;")
        t2 = QLabel(message)
        t2.setObjectName("Muted")
        t2.setWordWrap(True)
        t2.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(t1)
        lay.addWidget(t2)


class Notice(QLabel):
    def __init__(self, text: str) -> None:
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setText(text)
        self.setObjectName("Notice")
        self.setWordWrap(True)


class LinkLabel(QLabel):
    """Tıklanınca bağlantıyı varsayılan tarayıcıda açar."""

    def __init__(self, url: str, text: str | None = None) -> None:
        import html as _html

        label = _html.escape(text or short_url(url))
        super().__init__(f'<a style="color:{t.BLUE}; text-decoration:none" href="{_html.escape(url, quote=True)}">'
                         f'{label}</a>')
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.setOpenExternalLinks(True)
        self.setToolTip(url)


def short_url(url: str, limit: int = 70) -> str:
    """Uzun adresleri arayüzde taşmayacak biçimde kısaltır (tam adres ipucunda görünür)."""
    from urllib.parse import urlsplit

    parts = urlsplit(url)
    text = parts.netloc.removeprefix("www.") + parts.path
    return text if len(text) <= limit else text[: limit - 1] + "…"


class ClickableRow(QFrame):
    clicked = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            f"ClickableRow {{ border-radius: 6px; }} ClickableRow:hover {{ background: {t.SURFACE_2}; }}")

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(e)


def page_header(title: str, subtitle: str | None = None) -> QWidget:
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 6)
    lay.setSpacing(2)
    t1 = QLabel(title)
    t1.setObjectName("PageTitle")
    lay.addWidget(t1)
    if subtitle:
        t2 = QLabel(subtitle)
        t2.setObjectName("PageSubtitle")
        t2.setWordWrap(True)
        lay.addWidget(t2)
    return w


def scroll_page(content: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setWidget(content)
    return area


def hbox(*widgets: QWidget, spacing: int = 12, stretch_last: bool = False) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setSpacing(spacing)
    for w in widgets:
        lay.addWidget(w)
    if stretch_last:
        lay.addStretch(1)
    return lay


def open_url(url: str) -> None:
    QDesktopServices.openUrl(QUrl(url))


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            w = item.widget()
            w.hide()            # silme olay döngüsüne kalır; o ana kadar ekranda kalıntı bırakmasın
            w.setParent(None)
            w.deleteLater()
        elif item.layout():
            clear_layout(item.layout())
