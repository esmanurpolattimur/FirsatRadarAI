import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database.connection import Database  # noqa: E402
from app.seed.initial_data import seed_initial_data  # noqa: E402


@pytest.fixture
def db(tmp_path):
    database = Database(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    database.create_schema()
    with database.session() as s:
        seed_initial_data(s)
    yield database
    database.dispose()


@pytest.fixture
def session(db):
    with db.session() as s:
        yield s
