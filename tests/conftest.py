import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database.connection import Database  # noqa: E402
from app.seed.initial_data import seed_initial_data  # noqa: E402
from tests.sample_profile import load_sample_profile  # noqa: E402


def _make_db(tmp_path, with_profile: bool) -> Database:
    database = Database(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    database.create_schema()
    with database.session() as s:
        seed_initial_data(s)
        if with_profile:
            load_sample_profile(s)
    return database


@pytest.fixture
def db(tmp_path):
    """Kurgusal örnek profil yüklenmiş veritabanı (eşleştirme testleri için)."""
    database = _make_db(tmp_path, with_profile=True)
    yield database
    database.dispose()


@pytest.fixture
def empty_db(tmp_path):
    """Yeni bir kullanıcının ilk açılıştaki veritabanı: boş profil, yalnızca kaynaklar."""
    database = _make_db(tmp_path, with_profile=False)
    yield database
    database.dispose()


@pytest.fixture
def session(db):
    with db.session() as s:
        yield s
