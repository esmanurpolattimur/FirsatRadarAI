"""Uygulama herkes için kişisel: ilk kurulumda kimsenin bilgisi yüklenmez, profil her kullanıcının kendisidir."""

import os
from datetime import date, timedelta

import pytest

from app.ai.lexicon import department_concepts
from app.ai.matcher import MatchingEngine
from app.ai.requirements import analyze
from app.ai.scorer import OpportunityView, ProfileView, score
from app.database.models import OpportunityCategory as C
from app.database.models import OpportunityMatch, OpportunityStatus as S, ParticipationMode as P, User
from app.database.repository import UserRepository
from app.portfolio import profile_manager as pmod
from app.portfolio.profile_manager import ProfileManager, ProfileStatus
from app.seed.demo_data import load_demo
from sqlalchemy import func, select

TODAY = date(2026, 12, 5)


def test_fresh_install_has_no_personal_data(empty_db):
    with empty_db.session() as s:
        users = s.scalars(select(User)).all()
        assert len(users) == 1
        u = users[0]
        assert not any((u.full_name, u.email, u.university, u.faculty, u.department, u.grade, u.city,
                        u.career_goals))
        assert u.skills == [] and u.interests == [] and u.projects == []
    assert ProfileManager(empty_db).status() == ProfileStatus.EMPTY


def test_empty_profile_produces_no_scores(empty_db):
    with empty_db.session() as s:
        load_demo(s, date.today())
    assert MatchingEngine(empty_db).match() == 0
    with empty_db.session() as s:
        assert s.scalar(select(func.count(OpportunityMatch.id))) == 0


def test_saving_own_profile_marks_setup_done(empty_db):
    pm = ProfileManager(empty_db)
    p = pm.load().profile
    p.department = "Hukuk"
    pm.save_profile(p)
    assert pm.status() == ProfileStatus.READY


def test_legacy_example_profile_detected_kept_or_reset(db, monkeypatch):
    with db.session() as s:
        fp = pmod.profile_fingerprint(UserRepository(s).primary())
    monkeypatch.setattr(pmod, "_LEGACY_FINGERPRINT", fp)
    pm = ProfileManager(db)
    assert pm.status() == ProfileStatus.LEGACY_EXAMPLE

    pm.mark_setup_done()                       # "Bu profil bana ait"
    assert pm.status() == ProfileStatus.READY

    with db.session() as s:
        load_demo(s, date.today())
    assert MatchingEngine(db).match() == 4
    pm.reset()                                 # "Örnek profili sil"
    assert pm.status() == ProfileStatus.EMPTY
    with db.session() as s:
        u = UserRepository(s).primary()
        assert u.university is None and u.department is None
        assert u.skills == [] and u.interests == [] and u.projects == []
        assert s.scalar(select(func.count(OpportunityMatch.id))) == 0


@pytest.mark.parametrize("department,expected", [
    ("Bilgisayar Mühendisliği", {"software", "ai"}), ("Tıp", {"health"}), ("İşletme", {"fintech"}),
    ("Elektrik-Elektronik Mühendisliği", {"iot", "chip"}), ("Tipografi", set()),
])
def test_department_fields_are_derived_from_profile(department, expected):
    assert expected <= department_concepts(department)
    if not expected:
        assert department_concepts(department) == set()


def _profile(department):
    return ProfileView(department=department, grade=3, country="Türkiye", city="Ankara", citizenship=None,
                       scope_preference="national_first", career_goals=None, skills=[], interests=[], projects=[])


def _opp(title, description):
    return OpportunityView(id=1, title=title, description=description, organization=None, category=C.COMPETITION,
                           subcategory="Datathon", status=S.OPEN, deadline=TODAY + timedelta(days=20),
                           participation=P.ONLINE, city=None, country=None, accepts_students=None,
                           requires_company=None)


def _dept_reason(department, opp):
    r = score(_profile(department), opp, analyze(opp.title, opp.description), TODAY)
    return r.breakdown["department"], " ".join(r.reasons)


def test_department_score_follows_users_own_department():
    ai = _opp("AI Hackathon", "Build machine learning models.")
    health = _opp("Sağlık Datathon'u", "Hastane verileriyle sağlık alanında çözümler geliştirin.")
    law_ai, law_reason = _dept_reason("Hukuk", ai)
    cs_ai, cs_reason = _dept_reason("Bilgisayar Mühendisliği", ai)
    med_health, med_reason = _dept_reason("Tıp", health)
    assert "Bölümünle doğrudan" in cs_reason and "Bölümünle doğrudan" not in law_reason
    assert cs_ai > law_ai
    assert "Bölümünle doğrudan" in med_reason and med_health == 20
    empty, _ = _dept_reason(None, ai)
    assert empty == 10  # bölüm yoksa nötr (yarım puan), varsayım yok


def test_welcome_dialog_choices(qapp_light, db, monkeypatch):
    from app.ui.pages.welcome import CREATE_PROFILE, KEEP, WelcomeDialog

    with db.session() as s:
        fp = pmod.profile_fingerprint(UserRepository(s).primary())
    monkeypatch.setattr(pmod, "_LEGACY_FINGERPRINT", fp)
    pm = ProfileManager(db)
    dlg = WelcomeDialog(pm, pm.status())
    dlg._keep()
    assert dlg.choice == KEEP and pm.status() == ProfileStatus.READY

    with db.session() as s:
        from app.database.repository import SettingsRepository
        SettingsRepository(s).set(pmod.SETUP_DONE_KEY, False)
    dlg = WelcomeDialog(pm, pm.status())
    dlg._wipe()
    assert dlg.choice == CREATE_PROFILE and pm.status() == ProfileStatus.EMPTY
    dlg = WelcomeDialog(pm, pm.status())       # boş profil: davet penceresi
    dlg._create()
    assert dlg.choice == CREATE_PROFILE


def test_discover_city_filter_uses_profile_city(qapp_light, empty_db):
    from app.ui.data import UIData
    from app.ui.pages.discover import DiscoverPage

    page = DiscoverPage(UIData(empty_db))
    page.refresh()
    idx = page.location.findData("mycity")
    assert page.location.view().isRowHidden(idx)          # şehir girilmemiş: seçenek gizli
    pm = ProfileManager(empty_db)
    p = pm.load().profile
    p.department, p.city = "Tıp", "İzmir"
    pm.save_profile(p)
    page.refresh()
    assert page.location.itemText(idx) == "İzmir" and not page.location.view().isRowHidden(idx)


@pytest.fixture(scope="module")
def qapp_light():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtWidgets")
    from app.ui.app import create_qt_app

    return create_qt_app(["test"])
