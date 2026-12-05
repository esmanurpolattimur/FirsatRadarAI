"""Şema geçişleri.

Yeni bir sürümde şema değişirse `MIGRATIONS` sözlüğüne
`{yeni_sürüm: fonksiyon}` eklenir ve connection.SCHEMA_VERSION artırılır.
2: kullanıcıya öğrenim seviyesi (users.education_level) eklendi.
"""

from __future__ import annotations

from typing import Callable

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session


def _v2_education_level(session: Session) -> None:
    cols = {c["name"] for c in inspect(session.connection()).get_columns("users")}
    if "education_level" not in cols:
        session.execute(text("ALTER TABLE users ADD COLUMN education_level VARCHAR(30)"))


MIGRATIONS: dict[int, Callable[[Session], None]] = {2: _v2_education_level}


def apply_migrations(session: Session, from_version: int, to_version: int) -> None:
    for version in range(from_version + 1, to_version + 1):
        step = MIGRATIONS.get(version)
        if step is None:
            raise RuntimeError(f"Şema sürümü {version} için geçiş tanımlı değil.")
        step(session)
