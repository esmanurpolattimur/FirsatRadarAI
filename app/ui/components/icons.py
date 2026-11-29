"""Uygulama simgesi kodla çizilir (harici dosya gerektirmez)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QConicalGradient, QIcon, QPainter, QPen, QPixmap, QPolygonF

from app.ui import theme as t


def radar_pixmap(size: int = 64) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r = QRectF(2, 2, size - 4, size - 4)
    p.setBrush(QBrush(QColor(t.SIDEBAR)))
    p.setPen(QPen(QColor(t.PURPLE), max(2, size // 20)))
    p.drawEllipse(r)
    c = r.center()
    grad = QConicalGradient(c, 90)
    grad.setColorAt(0.0, QColor(139, 92, 246, 220))
    grad.setColorAt(0.25, QColor(59, 130, 246, 0))
    grad.setColorAt(1.0, QColor(59, 130, 246, 0))
    p.setBrush(QBrush(grad))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(r.adjusted(size * 0.08, size * 0.08, -size * 0.08, -size * 0.08))
    p.setPen(QPen(QColor(t.BLUE), max(1, size // 32)))
    p.setBrush(Qt.BrushStyle.NoBrush)
    for k in (0.33, 0.62):
        rr = (size - 4) * k / 2
        p.drawEllipse(c, rr, rr)
    p.setBrush(QBrush(QColor(t.GREEN)))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(QPointF(c.x() + size * 0.17, c.y() - size * 0.14), size * 0.06, size * 0.06)
    p.end()
    return pm


def app_icon() -> QIcon:
    icon = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(radar_pixmap(s))
    return icon


def write_ui_icons(target_dir: Path) -> dict[str, str]:
    """Stil sayfasının dosya yolu istediği küçük simgeler (oklar, tik) — geçerli temanın renginde."""
    target_dir.mkdir(parents=True, exist_ok=True)
    specs = {
        "up": (t.TEXT_MUTED, [(2, 11), (8, 5), (14, 11)]),
        "down": (t.TEXT_MUTED, [(2, 5), (8, 11), (14, 5)]),
        "check": (t.ON_PRIMARY, [(3, 8), (7, 12), (13, 4)]),
    }
    paths = {}
    for name, (color, pts) in specs.items():
        pm = QPixmap(16, 16)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(color), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in pts]))
        p.end()
        path = target_dir / f"{name}_{t.CURRENT}.png"
        pm.save(str(path))
        paths[name] = path.as_posix()
    return paths


def _nav_glyph(p: QPainter, key: str) -> None:
    """20×20 koordinatta ince çizgili menü simgeleri."""
    from PySide6.QtGui import QPainterPath

    if key == "dashboard":      # ev
        p.drawPolyline(QPolygonF([QPointF(3, 9.5), QPointF(10, 3.5), QPointF(17, 9.5)]))
        p.drawRoundedRect(QRectF(5, 8.5, 10, 8.5), 2, 2)
    elif key == "discover":     # büyüteç
        p.drawEllipse(QPointF(9, 9), 5.5, 5.5)
        p.drawLine(QPointF(13.2, 13.2), QPointF(17, 17))
    elif key == "for_you":      # yıldız
        pts = []
        for i in range(10):
            import math
            r = 7.5 if i % 2 == 0 else 3.4
            a = -math.pi / 2 + i * math.pi / 5
            pts.append(QPointF(10 + r * math.cos(a), 10.5 + r * math.sin(a)))
        p.drawPolygon(QPolygonF(pts))
    elif key == "preparation":  # saat
        p.drawEllipse(QPointF(10, 10), 7, 7)
        p.drawPolyline(QPolygonF([QPointF(10, 6), QPointF(10, 10), QPointF(13, 12)]))
    elif key == "calendar":
        p.drawRoundedRect(QRectF(3, 4.5, 14, 12.5), 3, 3)
        p.drawLine(QPointF(3, 8.5), QPointF(17, 8.5))
        p.drawLine(QPointF(7, 2.5), QPointF(7, 6))
        p.drawLine(QPointF(13, 2.5), QPointF(13, 6))
    elif key == "applications":  # onay kutusu
        p.drawRoundedRect(QRectF(3, 3, 14, 14), 4, 4)
        p.drawPolyline(QPolygonF([QPointF(6.5, 10), QPointF(9, 12.5), QPointF(13.5, 7.5)]))
    elif key == "portfolio":    # klasör
        path = QPainterPath()
        path.moveTo(3, 15.5)
        path.lineTo(3, 5)
        path.lineTo(8, 5)
        path.lineTo(9.5, 7)
        path.lineTo(17, 7)
        path.lineTo(17, 15.5)
        path.closeSubpath()
        p.drawPath(path)
    elif key == "notifications":  # zil
        path = QPainterPath()
        path.moveTo(4.5, 14)
        path.lineTo(5.5, 12.5)
        path.lineTo(5.5, 9)
        path.cubicTo(5.5, 3.5, 14.5, 3.5, 14.5, 9)
        path.lineTo(14.5, 12.5)
        path.lineTo(15.5, 14)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(8.5, 16.5), QPointF(11.5, 16.5))
    elif key == "settings":     # dişli: halka + dört kol
        p.drawEllipse(QPointF(10, 10), 2.6, 2.6)
        p.drawEllipse(QPointF(10, 10), 6, 6)
        for a, b in (((10, 1.8), (10, 4)), ((10, 16), (10, 18.2)), ((1.8, 10), (4, 10)), ((16, 10), (18.2, 10))):
            p.drawLine(QPointF(*a), QPointF(*b))
    else:
        p.drawEllipse(QPointF(10, 10), 6, 6)


def nav_icon(key: str, color_off: str, color_on: str) -> QIcon:
    """Menü düğmesi simgesi: seçili değilken `color_off`, seçiliyken `color_on` renginde."""
    icon = QIcon()
    for color, state in ((color_off, QIcon.State.Off), (color_on, QIcon.State.On)):
        pm = QPixmap(40, 40)
        pm.setDevicePixelRatio(2.0)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(color), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        _nav_glyph(p, key)
        p.end()
        icon.addPixmap(pm, QIcon.Mode.Normal, state)
        icon.addPixmap(pm, QIcon.Mode.Active, state)
    return icon
