"""Öğrenim seviyesi: akademik uygunluk herkesi lisans öğrencisi saymaz."""

from datetime import date, timedelta

import pytest
from sqlalchemy import create_engine, text

from app.ai.requirements import analyze
from app.ai.scorer import OpportunityView, ProfileView, score
from app.database.connection import SCHEMA_VERSION, Database
from app.database.models import OpportunityCategory as C
from app.database.models import OpportunityStatus as S
from app.database.models import ParticipationMode as P
from app.portfolio.profile_manager import ProfileManager
from app.portfolio.validation import ValidationError

TODAY = date(2026, 12, 5)


def _profile(level, grade=3):
    return ProfileView(department="Bilgisayar Mühendisliği", grade=grade, country="Türkiye", city="Ankara",
                       citizenship=None, scope_preference="national_first", career_goals=None, skills=[],
                       interests=[], projects=[], education_level=level)


def _opp(title, description="", category=C.SCHOLARSHIP):
    return OpportunityView(id=1, title=title, description=description, organization=None, category=category,
                           subcategory=None, status=S.OPEN, deadline=TODAY + timedelta(days=20),
                           participation=P.ONLINE, city=None, country=None, accepts_students=None,
                           requires_company=None)


def _run(level, opp, grade=3):
    return score(_profile(level, grade), opp, analyze(opp.title, opp.description), TODAY)


MASTERS = _opp("Yüksek Lisans Bursu", "Yüksek lisans öğrencilerine yönelik burs programı.")
UNDERGRAD = _opp("Lisans Öğrencileri Bursu", "Lisans öğrencilerine yönelik burs.")
HIGHSCHOOL = _opp("Lise Öğrencileri Yaz Okulu", "Lise öğrencileri için kodlama kampı.", C.EDUCATION)


@pytest.mark.parametrize("level,opp,blocked", [
    (None, MASTERS, True), ("undergrad", MASTERS, True), ("graduate", MASTERS, False), ("phd", MASTERS, False),
    ("graduate", UNDERGRAD, False), ("highschool", UNDERGRAD, True), ("highschool", HIGHSCHOOL, False),
    ("undergrad", HIGHSCHOOL, True), ("associate", UNDERGRAD, False),
])
def test_eligibility_follows_education_level(level, opp, blocked):
    assert bool(_run(level, opp).blockers) is blocked


def test_blocker_names_users_level_and_open_reason():
    r = _run("graduate", HIGHSCHOOL)
    assert any("yüksek lisans öğrencisi olarak" in b for b in r.blockers)
    r = _run("graduate", MASTERS)
    assert "Yüksek lisans öğrencilerine açık." in r.reasons
    assert r.breakdown["academic"] > _run("graduate", UNDERGRAD).breakdown["academic"]


def test_grade_rules_skipped_for_graduate_students():
    last_year = _opp("Mezuniyet Projesi Ödülü", "Son sınıf öğrencileri başvurabilir.")
    assert _run("graduate", last_year, grade=1).breakdown["academic"] > _run("undergrad", last_year,
                                                                               grade=1).breakdown["academic"]


def test_profile_saves_and_validates_level(empty_db):
    pm = ProfileManager(empty_db)
    p = pm.load().profile
    p.department, p.education_level = "Fizik", "phd"
    pm.save_profile(p)
    assert pm.load().profile.education_level == "phd"
    p.education_level = "x"
    with pytest.raises(ValidationError) as e:
        pm.save_profile(p)
    assert e.value.field == "education_level"


def test_v1_database_is_migrated(tmp_path):
    path = tmp_path / "old.db"
    Database(f"sqlite:///{path}").create_schema()
    eng = create_engine(f"sqlite:///{path}")
    with eng.begin() as c:   # sürüm 1 şemasını taklit et: sütunu kaldır, sürümü 1'e indir
        c.execute(text("ALTER TABLE users DROP COLUMN education_level"))
        c.execute(text("DELETE FROM schema_version"))
        c.execute(text("INSERT INTO schema_version (version, applied_at) VALUES (1, '2026-01-01 00:00:00')"))
        c.execute(text("INSERT INTO users (department, scope_preference, timezone, created_at, updated_at) "
                       "VALUES ('Tıp', 'national_first', 'Europe/Istanbul', '2026-01-01', '2026-01-01')"))
    eng.dispose()
    db = Database(f"sqlite:///{path}")
    db.create_schema()
    with db.session() as s:
        assert s.execute(text("SELECT max(version) FROM schema_version")).scalar() == SCHEMA_VERSION
    p = ProfileManager(db).load().profile
    assert p.department == "Tıp" and p.education_level is None


def test_profile_form_round_trips_level(empty_db):
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtWidgets")
    from app.ui.app import create_qt_app
    from app.ui.pages.portfolio import ProfileTab

    create_qt_app(["test"])
    tab = ProfileTab(ProfileManager(empty_db))
    tab.load()
    combo = tab.f["education_level"]
    assert combo.currentData() is None
    tab.f["department"].setText("Mimarlık")
    combo.setCurrentIndex(combo.findData("graduate"))
    tab.save()
    tab.load()
    assert tab.f["education_level"].currentData() == "graduate"
