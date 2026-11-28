"""Veritabanı bağlantısı, şema kurulumu, yedekleme ve geri yükleme."""

from __future__ import annotations

import shutil
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine, event, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.logger import get_logger
from app.database.models import Base, SchemaVersion

log = get_logger("database")

# Şema değiştikçe artırılır; migrations/ altındaki adımlar sırayla uygulanır.
SCHEMA_VERSION = 1


def _sqlite_pragmas(dbapi_conn, _record) -> None:
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    cur.execute("PRAGMA journal_mode=WAL")  # arka plan tarayıcısı + arayüz aynı anda
    cur.execute("PRAGMA busy_timeout=5000")
    cur.close()


class Database:
    def __init__(self, url: str) -> None:
        self.url = url
        self.engine: Engine = create_engine(url, future=True)
        if url.startswith("sqlite"):
            event.listen(self.engine, "connect", _sqlite_pragmas)
        self._session_factory = sessionmaker(self.engine, expire_on_commit=False)

    @property
    def path(self) -> Path | None:
        if self.url.startswith("sqlite:///") and ":memory:" not in self.url:
            return Path(self.url.removeprefix("sqlite:///"))
        return None

    def create_schema(self) -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        Base.metadata.create_all(self.engine)
        with self.session() as s:
            current = s.scalar(select(SchemaVersion).order_by(SchemaVersion.version.desc()))
            if current is None:
                s.add(SchemaVersion(version=SCHEMA_VERSION))
                log.info("Veritabanı şeması oluşturuldu (sürüm %s).", SCHEMA_VERSION)
            elif current.version < SCHEMA_VERSION:
                from app.database.migrations import apply_migrations

                apply_migrations(s, current.version, SCHEMA_VERSION)
                s.add(SchemaVersion(version=SCHEMA_VERSION))

    @contextmanager
    def session(self) -> Iterator[Session]:
        """İşlem bazlı oturum: hata olursa geri alır, yoksa kaydeder."""
        s = self._session_factory()
        try:
            yield s
            s.commit()
        except Exception:
            s.rollback()
            raise
        finally:
            s.close()

    # ------------------------------------------------------------------ #
    # Yedekleme / geri yükleme
    # ------------------------------------------------------------------ #

    def backup(self, backup_dir: Path) -> Path:
        """SQLite çevrim içi yedekleme API'si ile tutarlı bir kopya alır."""
        if self.path is None:
            raise RuntimeError("Yalnızca dosya tabanlı SQLite veritabanı yedeklenebilir.")
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = backup_dir / f"firsatradar-{stamp}.db"
        src = sqlite3.connect(self.path)
        dst = sqlite3.connect(target)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        log.info("Veritabanı yedeklendi: %s", target)
        return target

    def restore(self, backup_file: Path, pre_restore_dir: Path | None = None) -> Path | None:
        """Yedeği geri yükler. Mevcut veritabanının önce bir yedeği alınır ve yolu döner."""
        if self.path is None:
            raise RuntimeError("Yalnızca dosya tabanlı SQLite veritabanı geri yüklenebilir.")
        backup_file = Path(backup_file)
        _check_sqlite_file(backup_file)
        safety = None
        if self.path.exists():
            safety = self.backup(pre_restore_dir or (self.path.parent / "pre_restore"))
        self.engine.dispose()
        src = sqlite3.connect(backup_file)
        dst = sqlite3.connect(self.path)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        log.info("Veritabanı geri yüklendi: %s", backup_file)
        return safety

    def dispose(self) -> None:
        self.engine.dispose()


def _check_sqlite_file(path: Path) -> None:
    if not path.is_file():
        raise FileNotFoundError(path)
    with path.open("rb") as f:
        if f.read(16) != b"SQLite format 3\x00":
            raise ValueError(f"Geçerli bir SQLite dosyası değil: {path}")
    conn = sqlite3.connect(path)
    try:
        result = conn.execute("PRAGMA integrity_check").fetchone()[0]
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        conn.close()
    if result != "ok":
        raise ValueError(f"Yedek dosyası bozuk: {result}")
    if "opportunities" not in tables:
        raise ValueError("Bu dosya bir FırsatRadar veritabanı yedeği değil.")


def copy_file(src: Path, dst: Path) -> None:
    shutil.copy2(src, dst)
