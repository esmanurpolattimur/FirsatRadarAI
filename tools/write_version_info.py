"""packaging/version_info.txt dosyasını config.APP_VERSION'dan üretir (Windows dosya özellikleri)."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):  # Windows konsolu (cp1252) Türkçe karakterleri yazamaz
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(ROOT))
import config  # noqa: E402

parts = [int(p) for p in (config.APP_VERSION.split(".") + ["0", "0", "0"])[:4]]
v = ", ".join(str(p) for p in parts)
s = ".".join(str(p) for p in parts)
text = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({v}), prodvers=({v}), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1,
                    subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('041F04B0', [
      StringStruct('CompanyName', 'FırsatRadar AI'),
      StringStruct('FileDescription', 'FırsatRadar AI — kişisel fırsat asistanı'),
      StringStruct('FileVersion', '{s}'),
      StringStruct('InternalName', '{config.APP_ID}'),
      StringStruct('OriginalFilename', '{config.APP_ID}.exe'),
      StringStruct('ProductName', '{config.APP_NAME}'),
      StringStruct('ProductVersion', '{s}')])]),
    VarFileInfo([VarStruct('Translation', [0x041F, 1200])])
  ]
)
"""
(ROOT / "packaging" / "version_info.txt").write_text(text, encoding="utf-8")
print("packaging/version_info.txt yazıldı:", s)
