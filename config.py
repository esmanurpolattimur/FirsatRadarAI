"""Uygulama genelindeki sabit yollar ve varsayılanlar.

Kullanıcının değiştirebileceği ayarlar veritabanındaki `settings` tablosunda
tutulur; burada yalnızca kurulumla gelen varsayılanlar bulunur.
API anahtarları asla bu dosyaya yazılmaz, ortam değişkenlerinden okunur.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "FırsatRadar AI"
APP_ID = "FirsatRadarAI"
APP_VERSION = "1.2.0"
# Otomatik güncelleme bu GitHub deposunun sürüm sayfasını denetler.
UPDATE_REPO = "esmanurpolattimur/FirsatRadarAI"

DEFAULT_TIMEZONE = "Europe/Istanbul"


def _base_dir() -> Path:
    # PyInstaller ile paketlendiğinde kaynak klasör sys._MEIPASS olur.
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent


def _data_dir() -> Path:
    """Kullanıcı verisinin tutulacağı klasör.

    FIRSATRADAR_DATA_DIR ile değiştirilebilir. Paketlenmiş uygulamada
    Windows'ta %APPDATA%\\FirsatRadarAI kullanılır; geliştirme sırasında
    proje içindeki data/ klasörü kullanılır.
    """
    override = os.environ.get("FIRSATRADAR_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    if getattr(sys, "frozen", False):
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / APP_ID
        return Path.home() / f".{APP_ID.lower()}"
    return BASE_DIR / "data"


BASE_DIR = _base_dir()
DATA_DIR = _data_dir()
DATABASE_DIR = DATA_DIR / "database"
CACHE_DIR = DATA_DIR / "cache"
EXPORTS_DIR = DATA_DIR / "exports"
LOGS_DIR = DATA_DIR / "logs"
BACKUP_DIR = DATA_DIR / "backups"
ASSETS_DIR = BASE_DIR / "assets"

DATABASE_PATH = DATABASE_DIR / "firsatradar.db"


def database_url(path: Path | None = None) -> str:
    return f"sqlite:///{(path or DATABASE_PATH).as_posix()}"


def ensure_dirs() -> None:
    for d in (DATABASE_DIR, CACHE_DIR, EXPORTS_DIR, LOGS_DIR, BACKUP_DIR):
        d.mkdir(parents=True, exist_ok=True)
