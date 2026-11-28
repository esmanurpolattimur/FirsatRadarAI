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


def write_arrow_icons(target_dir: Path) -> tuple[str, str]:
    """Açılır kutu ve sayı kutusu okları için küçük PNG'ler üretir (stil sayfası dosya yolu ister)."""
    target_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, pts in (("arrow_up.png", [(2, 11), (8, 5), (14, 11)]),
                      ("arrow_down.png", [(2, 5), (8, 11), (14, 5)])):
        pm = QPixmap(16, 16)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(t.TEXT_MUTED), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                      Qt.PenJoinStyle.RoundJoin))
        p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in pts]))
        p.end()
        path = target_dir / name
        pm.save(str(path))
        paths.append(path.as_posix())
    return paths[0], paths[1]
