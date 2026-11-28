"""Tekrar kullanılan arayüz bileşenleri."""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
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


class MetricCard(Card):
    """Tasarımdaki metrik kartı: gri başlık, büyük değer, gri not."""

    def __init__(self, title: str, value: str, note: str = "") -> None:
        super().__init__()
        self.body.setSpacing(2)
        self.title = QLabel(title)
        self.title.setObjectName("Muted")
        self.value = QLabel(value)
        self.value.setObjectName("Metric")
        self.note = QLabel(note)
        self.note.setObjectName("Muted")
        self.note.setWordWrap(True)
        for w in (self.title, self.value, self.note):
            self.body.addWidget(w)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)


def score_colors(score: float | None, blocked: bool = False) -> tuple[str, str]:
    """Uyum etiketinin (yazı, arka plan) renkleri."""
    if blocked:
        return t.RED, t.RED_SOFT
    if score is None:
        return t.TEXT_MUTED, t.SURFACE_2
    if score >= 75:
        return t.GREEN, t.GREEN_SOFT
    if score >= 55:
        return t.PRIMARY_TEXT, t.PRIMARY_SOFT
    return t.TEXT_MUTED, t.SURFACE_2


class ScorePill(QLabel):
    """Tasarımdaki “%93 uyum” etiketi. Zorunlu şart engeli varsa kırmızı ve ⚠ ile gösterilir."""

    def __init__(self, score: float | None, blocked: bool = False, suffix: str = "uyum") -> None:
        text = "—" if score is None else f"%{score:.0f} {suffix}"
        super().__init__(("⚠ " if blocked else "") + text)
        fg, bg = score_colors(score, blocked)
        self.setStyleSheet(f"QLabel {{ color: {fg}; background: {bg}; padding: 7px 10px; border-radius: 8px;"
                           f" font-weight: 700; }}")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        if blocked:
            self.setToolTip("Zorunlu bir başvuru şartı karşılanmıyor olabilir; ayrıntılara bakın.")


class OppRow(QFrame):
    """Tasarımdaki fırsat satırı: ✦ simge kutusu, başlık, gri bilgi satırı, uyum etiketi."""

    clicked = Signal()

    def __init__(self, title: str, meta: str, score: float | None = None, blocked: bool = False,
                 icon: str = "✦", badges: list[QWidget] | None = None, extra: QWidget | None = None,
                 pill: QWidget | None = None) -> None:
        super().__init__()
        self.setObjectName("Row")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        h = QHBoxLayout(self)
        h.setContentsMargins(12, 10, 12, 10)
        h.setSpacing(12)
        ic = QLabel(icon)
        ic.setFixedSize(38, 38)
        ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ic.setStyleSheet(f"QLabel {{ color: {t.PRIMARY}; font-size: 15pt; background: {t.ICON_BG};"
                         f" border-radius: 9px; }}")
        h.addWidget(ic, alignment=Qt.AlignmentFlag.AlignTop)
        info = QVBoxLayout()
        info.setSpacing(3)
        ttl = TextLabel(title)
        ttl.setObjectName("CardTitle")
        ttl.setWordWrap(True)
        info.addWidget(ttl)
        sub = TextLabel(meta)
        sub.setObjectName("Muted")
        sub.setWordWrap(True)
        info.addWidget(sub)
        if badges:
            row = QHBoxLayout()
            row.setSpacing(6)
            for bdg in badges:
                row.addWidget(bdg)
            row.addStretch(1)
            info.addLayout(row)
        if extra is not None:
            info.addWidget(extra)
        h.addLayout(info, 1)
        h.addWidget(pill if pill is not None else ScorePill(score, blocked), alignment=Qt.AlignmentFlag.AlignVCenter)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(e)


class Badge(QLabel):
    def __init__(self, text: str, color: str) -> None:
        super().__init__(text)
        self.setObjectName("Badge")
        self.setStyleSheet(f"QLabel#Badge {{ color: {color}; background: {t.soft(color)}; }}")
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)


class EmptyState(QWidget):
    def __init__(self, title: str, message: str) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 18, 8, 18)
        lay.setSpacing(4)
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
        super().__init__(f'<a style="color:{t.PRIMARY_TEXT}; text-decoration:none" href="{_html.escape(url, quote=True)}">'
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


class ScrollPage(QWidget):
    """Kaydırılabilir sayfa iskeleti: `self.body` dikey yerleşim, kenar boşlukları tasarıma göre."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("Page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.content = QWidget()
        self.content.setObjectName("Page")
        self.body = QVBoxLayout(self.content)
        self.body.setContentsMargins(0, 0, 6, 12)
        self.body.setSpacing(14)
        self.area = scroll_page(self.content)
        outer.addWidget(self.area)

    def scroll_to(self, widget: QWidget) -> None:
        self.area.ensureWidgetVisible(widget, 0, 0)
        bar = self.area.verticalScrollBar()
        bar.setValue(min(bar.maximum(), widget.mapTo(self.content, widget.rect().topLeft()).y()))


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
