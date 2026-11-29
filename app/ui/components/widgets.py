"""Tekrar kullanılan arayüz bileşenleri."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QBrush, QColor, QDesktopServices, QFont, QPainter, QPainterPath, QPen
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
        return t.BLUE, t.PRIMARY_SOFT
    return t.TEXT_MUTED, t.SURFACE_2


def score_fill(score: float | None, blocked: bool = False) -> str:
    """Puan çıkartmasının pastel dolgusu: yüksek nane, orta lila, düşük taş; engel varsa mercan."""
    if blocked:
        return t.CORAL
    if score is None:
        return t.STONE
    if score >= 75:
        return t.MINT
    if score >= 55:
        return t.LAV
    return t.STONE


# ---------------------------------------------------------------------- #
# Kodla çizilen pastel bileşenler
# ---------------------------------------------------------------------- #
def scallop_path(center: QPointF, radius: float, bumps: int = 12, depth: float = 0.12) -> QPainterPath:
    """Kenarı dalgalı “çıkartma” yıldızı (kurabiye kalıbı biçimi)."""
    path = QPainterPath()
    steps = bumps * 12
    for i in range(steps + 1):
        a = 2 * math.pi * i / steps
        r = radius * (1 - depth / 2 + depth / 2 * math.cos(bumps * a))
        pt = QPointF(center.x() + r * math.cos(a), center.y() + r * math.sin(a))
        path.moveTo(pt) if i == 0 else path.lineTo(pt)
    path.closeSubpath()
    return path


class StarBadge(QWidget):
    """Dalgalı kenarlı yıldız çıkartma; içinde kısa bir yazı (puan, “3 gün” …). İsteğe bağlı eğik durur."""

    def __init__(self, text: str, color: str | None = None, size: int = 54, rotation: float = 0.0,
                 font_pt: float | None = None, text_color: str | None = None, bold: bool = True,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text, self._color, self._rotation = text, color or t.BUTTER, rotation
        self._text_color = text_color or t.ON_PASTEL
        self._font_pt = font_pt or max(8.0, size / 4.6)
        self._bold = bold
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def text(self) -> str:
        return self._text

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        p.translate(w / 2, w / 2)
        p.rotate(self._rotation)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self._color))
        p.drawPath(scallop_path(QPointF(0, 0), w / 2 - 1))
        f = QFont(t.FONT_NAME)
        f.setPointSizeF(self._font_pt)
        f.setWeight(QFont.Weight.Bold if self._bold else QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(QColor(self._text_color))
        box = QRectF(-w / 2 + w * 0.14, -w / 2 + w * 0.14, w * 0.72, w * 0.72)
        p.drawText(box, int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), self._text)
        p.end()


class ScoreStar(StarBadge):
    """Uyum puanı çıkartması (eski “%93 uyum” etiketinin yerini alır)."""

    def __init__(self, score: float | None, blocked: bool = False, size: int = 54, color: str | None = None) -> None:
        super().__init__("—" if score is None else f"{score:.0f}", color or score_fill(score, blocked), size)
        tip = "Uyum puanı" if score is None else f"Uyum puanı: {score:.0f} / 100"
        if blocked:
            tip += "\nZorunlu bir başvuru şartı karşılanmıyor olabilir; ayrıntılara bakın."
        self.setToolTip(tip)


class ScorePill(ScoreStar):
    """Geriye dönük uyumluluk: eski adlandırma, artık yıldız çıkartma çizer."""

    def __init__(self, score: float | None, blocked: bool = False, suffix: str = "uyum") -> None:
        super().__init__(score, blocked)


class ScoreRing(QWidget):
    """Halka biçiminde ilerleme göstergesi; ortada değer."""

    def __init__(self, value: float, size: int = 76, color: str | None = None, track: str = "rgba(255,255,255,150)",
                 text: str | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._value = max(0.0, min(100.0, value))
        self._color = color or t.INK
        self._track = track
        self._text = text if text is not None else f"{value:.0f}"
        self.setFixedSize(size, size)

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        pen_w = max(5.0, w / 10)
        r = QRectF(pen_w / 2 + 1, pen_w / 2 + 1, w - pen_w - 2, w - pen_w - 2)
        track = QColor(255, 255, 255, 150) if self._track.startswith("rgba") else QColor(self._track)
        p.setPen(QPen(track, pen_w))
        p.drawEllipse(r)
        p.setPen(QPen(QColor(self._color), pen_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(r, 90 * 16, int(-self._value / 100 * 360 * 16))
        f = QFont(t.FONT_NAME)
        f.setPointSizeF(w / 5.2)
        f.setWeight(QFont.Weight.Bold)
        p.setFont(f)
        p.setPen(QColor(t.ON_PASTEL))
        p.drawText(QRectF(0, 0, w, w), int(Qt.AlignmentFlag.AlignCenter), self._text)
        p.end()


class ScoreBars(QWidget):
    """Puan dökümü çubuk grafiği: her ölçüt bir çubuk; en güçlü ölçüt taralı ve çerçeveli çizilir.
    Çubuk yüksekliği ölçütün kendi en yüksek puanına oranıdır."""

    def __init__(self, items: list[tuple[str, float, float]], height: int = 190, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.items = items
        self.setMinimumHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(360, self.minimumHeight())

    def paintEvent(self, _e) -> None:  # noqa: N802
        if not self.items:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        ink = QColor(t.ON_PASTEL)
        f = QFont(t.FONT_NAME)
        f.setPointSizeF(8.5)
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        label_h, value_h = 34, 20
        top, base = value_h, self.height() - label_h
        n = len(self.items)
        gap = 10
        bw = (self.width() - gap * (n - 1)) / n
        ratios = [(v / mx if mx else 0.0) for _, v, mx in self.items]
        best = max(range(n), key=lambda i: ratios[i])
        for i, ((label, value, mx), ratio) in enumerate(zip(self.items, ratios)):
            x = i * (bw + gap)
            h = max(6.0, (base - top) * ratio)
            rect = QRectF(x, base - h, bw, h)
            path = QPainterPath()
            rad = min(14.0, bw / 2)
            path.addRoundedRect(QRectF(rect.x(), rect.y(), rect.width(), rect.height() + rad), rad, rad)
            p.save()
            p.setClipRect(QRectF(x - 2, top - 2, bw + 4, base - top + 2))
            if i == best:
                p.setPen(QPen(ink, 2))
                p.setBrush(QBrush(ink, Qt.BrushStyle.BDiagPattern))
            else:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, 185))
            p.drawPath(path)
            p.restore()
            p.setPen(ink)
            p.drawText(QRectF(x, base - h - value_h, bw, value_h), int(Qt.AlignmentFlag.AlignCenter),
                       f"{value:g}/{mx:g}")
            p.drawText(QRectF(x - 4, base + 4, bw + 8, label_h - 4),
                       int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap), label)
        p.setPen(QPen(QColor(21, 21, 21, 70), 1.5))
        p.drawLine(QPointF(0, base), QPointF(self.width(), base))
        p.end()


class PastelBlock(QFrame):
    """Pastel renk bloğu: büyük yuvarlak köşe, üzerindeki yazılar mürekkep rengi."""

    def __init__(self, color: str, title: str | None = None, radius: int = 28, margins: int = 20,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Block")
        ink = t.ON_PASTEL
        self.setStyleSheet(
            f"QFrame#Block {{ background: {color}; border-radius: {radius}px; }}"
            f"QFrame#Block QLabel {{ color: {ink}; background: transparent; }}"
            f"QFrame#Block QLabel#Muted, QFrame#Block QLabel#PageSubtitle {{ color: rgba(21,21,21,170); }}"
            f"QFrame#Block QCheckBox {{ color: {ink}; background: transparent; }}"
            f"QFrame#Block QPushButton {{ background: rgba(255,255,255,190); color: {ink}; border: 0;"
            f" border-radius: 17px; padding: 8px 18px; min-height: 20px; font-weight: 700; }}"
            f"QFrame#Block QPushButton:hover {{ background: #FFFFFF; }}"
            f"QFrame#Block QPushButton#Primary {{ background: {t.INK}; color: #FFFFFF; }}"
            f"QFrame#Block QPushButton#Primary:hover {{ background: #3A3A3D; }}"
            f"QFrame#Block QPushButton#Ghost {{ background: transparent; border: 1.5px solid {ink}; }}"
            f"QFrame#Block QPushButton#Link {{ background: transparent; color: {ink}; padding: 4px 0; }}"
            f"QFrame#Block QLabel#Badge {{ background: rgba(255,255,255,170); color: {ink}; }}"
        )
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(margins, margins - 2, margins, margins - 2)
        self.body.setSpacing(10)
        if title:
            head = QLabel(title)
            head.setObjectName("SectionTitle")
            head.setStyleSheet(f"color: {ink};")
            self.body.addWidget(head)


class PillRow(QFrame):
    """Pastel blok içindeki hap satır: yuvarlak simge, başlık + gri bilgi, sağda kısa durum ve ›."""

    clicked = Signal()

    def __init__(self, title: str, meta: str = "", right: str = "", icon: str = "•", solid: bool = False,
                 icon_color: str | None = None) -> None:
        super().__init__()
        self.setObjectName("PillRow")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        bg = "#FFFFFF" if solid else "rgba(255,255,255,140)"
        self.setStyleSheet(f"QFrame#PillRow {{ background: {bg}; border-radius: 22px; }}"
                           f"QFrame#PillRow:hover {{ background: #FFFFFF; }}"
                           f"QFrame#PillRow QLabel {{ background: transparent; color: {t.ON_PASTEL}; }}")
        h = QHBoxLayout(self)
        h.setContentsMargins(8, 7, 14, 7)
        h.setSpacing(10)
        ic = QLabel(icon)
        ic.setFixedSize(32, 32)
        ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ic.setStyleSheet(f"QLabel {{ background: {icon_color or 'rgba(255,255,255,220)'}; border-radius: 16px;"
                         f" font-weight: 800; font-size: 9pt; color: {t.ON_PASTEL}; }}")
        h.addWidget(ic)
        txt = QVBoxLayout()
        txt.setSpacing(0)
        a = TextLabel(title)
        a.setStyleSheet("font-weight: 700;")
        a.setWordWrap(True)
        txt.addWidget(a)
        if meta:
            b = TextLabel(meta)
            b.setStyleSheet("color: rgba(21,21,21,160); font-size: 9pt;")
            b.setWordWrap(True)
            txt.addWidget(b)
        h.addLayout(txt, 1)
        if right:
            r = TextLabel(right)
            r.setStyleSheet("font-weight: 700; font-size: 9.5pt;")
            h.addWidget(r)
        chev = QLabel("›")
        chev.setStyleSheet("font-size: 16pt; font-weight: 600;")
        h.addWidget(chev)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(e)


class OppRow(QFrame):
    """Tasarımdaki fırsat satırı: ✦ simge kutusu, başlık, gri bilgi satırı, uyum etiketi."""

    clicked = Signal()

    def __init__(self, title: str, meta: str, score: float | None = None, blocked: bool = False,
                 icon: str = "✦", badges: list[QWidget] | None = None, extra: QWidget | None = None,
                 pill: QWidget | None = None, color: str | None = None) -> None:
        super().__init__()
        self.setObjectName("Row")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        h = QHBoxLayout(self)
        h.setContentsMargins(12, 10, 12, 10)
        h.setSpacing(12)
        ic = QLabel(icon)
        ic.setFixedSize(40, 40)
        ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ic.setStyleSheet(f"QLabel {{ color: {t.ON_PASTEL}; font-size: 13pt; background: {color or t.LAV};"
                         f" border-radius: 20px; }}")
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
        h.addWidget(pill if pill is not None else ScoreStar(score, blocked), alignment=Qt.AlignmentFlag.AlignVCenter)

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

    def __init__(self, url: str, text: str | None = None, color: str | None = None) -> None:
        import html as _html

        label = _html.escape(text or short_url(url))
        super().__init__(f'<a style="color:{color or t.PRIMARY_TEXT}; text-decoration:none; font-weight:700" '
                         f'href="{_html.escape(url, quote=True)}">{label}</a>')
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
            f"ClickableRow {{ border-radius: 14px; }} ClickableRow:hover {{ background: {t.SURFACE_2}; }}")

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
    t1 = QLabel(title)  # başlıkta <i>…</i> ile italik vurgu kullanılabilir (tasarımdaki gibi)
    t1.setObjectName("PageTitle")
    t1.setWordWrap(True)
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
