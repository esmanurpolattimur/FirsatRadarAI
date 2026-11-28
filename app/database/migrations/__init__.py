"""Şema geçişleri.

Yeni bir sürümde şema değişirse `MIGRATIONS` sözlüğüne
`{yeni_sürüm: fonksiyon}` eklenir ve connection.SCHEMA_VERSION artırılır.
Şu an yalnızca ilk sürüm (1) vardır.
"""

from __future__ import annotations

from typing import Callable

from sqlalchemy.orm import Session

MIGRATIONS: dict[int, Callable[[Session], None]] = {}


def apply_migrations(session: Session, from_version: int, to_version: int) -> None:
    for version in range(from_version + 1, to_version + 1):
        step = MIGRATIONS.get(version)
        if step is None:
            raise RuntimeError(f"Şema sürümü {version} için geçiş tanımlı değil.")
        step(session)
