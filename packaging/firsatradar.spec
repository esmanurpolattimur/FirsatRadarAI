# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller yapılandırması — Windows için klasör (onedir) paketi.

Kullanım (Windows, proje kökünden):
    python tools/make_icon.py
    pyinstaller --noconfirm packaging/firsatradar.spec

Çıktı: dist/FirsatRadarAI/
    FirsatRadarAI.exe      pencereli uygulama (çift tıklayınca açılır)
    FirsatRadarAI-cli.exe  konsol sürümü (scan, predict, --self-test … komutları için)
"""

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).parent  # noqa: F821 - PyInstaller tanımlar
sys.path.insert(0, str(ROOT))
import config  # noqa: E402

datas = [(str(ROOT / "assets"), "assets")]
datas += collect_data_files("tzdata")        # Windows'ta sistem saat dilimi veritabanı yok
datas += collect_data_files("certifi")       # HTTPS sertifikaları

hiddenimports = collect_submodules("app")    # fonksiyon içi (tembel) importlar dahil
hiddenimports += collect_submodules("apscheduler.triggers") + collect_submodules("apscheduler.executors")
hiddenimports += collect_submodules("tzdata")
if sys.platform == "win32":
    hiddenimports += ["winotify", "winreg"]

excludes = ["tkinter", "matplotlib", "IPython", "pytest", "_pytest", "PyInstaller", "PySide6.QtWebEngineCore",
            "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtQuick",
            "PySide6.QtQml", "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtPdf"]

a = Analysis(  # noqa: F821
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821

icon = str(ROOT / "assets" / "icons" / "app.ico")
version_file = str(ROOT / "packaging" / "version_info.txt") if sys.platform == "win32" else None

gui = EXE(  # noqa: F821
    pyz, a.scripts, [], exclude_binaries=True,
    name=config.APP_ID, icon=icon, version=version_file,
    console=False, upx=False,
)
cli = EXE(  # noqa: F821
    pyz, a.scripts, [], exclude_binaries=True,
    name=f"{config.APP_ID}-cli", icon=icon, version=version_file,
    console=True, upx=False,
)
coll = COLLECT(  # noqa: F821
    gui, cli, a.binaries, a.datas,
    name=config.APP_ID, upx=False,
)
