"""Uygulama simgesini (assets/icons/app.ico, app.png) koddaki radar çiziminden üretir.

Windows simgesi birden çok boyut içermelidir (görev çubuğu 16–32, masaüstü 48, Gezgin 256).
ICO dosyası PNG gömülü girdilerle elle oluşturulur (Pillow gerekmez).
    python tools/make_icon.py
"""

from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):  # Windows konsolu (cp1252) Türkçe karakterleri yazamaz
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QBuffer, QIODevice  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def png_bytes(pixmap) -> bytes:
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap.save(buf, "PNG")
    return bytes(buf.data())


def build_ico(images: list[tuple[int, bytes]]) -> bytes:
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries, data = b"", b""
    for size, png in images:
        dim = 0 if size >= 256 else size  # 0 = 256 piksel
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset + len(data))
        data += png
    return header + entries + data


def main() -> None:
    QApplication.instance() or QApplication([])
    from app.ui.components.icons import radar_pixmap

    out = ROOT / "assets" / "icons"
    out.mkdir(parents=True, exist_ok=True)
    (out / "app.ico").write_bytes(build_ico([(s, png_bytes(radar_pixmap(s))) for s in SIZES]))
    radar_pixmap(256).save(str(out / "app.png"))
    print(f"Simge yazıldı: {out / 'app.ico'} ({len(SIZES)} boyut)")


if __name__ == "__main__":
    main()
