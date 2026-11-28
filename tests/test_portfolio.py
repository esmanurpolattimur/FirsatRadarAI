import pytest

from app.core.event_bus import bus
from app.database.models import SkillLevel
from app.portfolio.profile_manager import ProfileData, ProfileManager, SkillData
from app.portfolio.project_manager import ProjectData, ProjectManager
from app.portfolio.validation import ValidationError, clean_list, clean_url


def test_clean_helpers():
    assert clean_list(" Python, pytorch ,python,\nOpenCV,, ") == ["Python", "pytorch", "OpenCV"]
    assert clean_url("github.com/a/b", "f") == "https://github.com/a/b"
    assert clean_url("  ", "f") is None
    with pytest.raises(ValidationError):
        clean_url("ftp://x.com", "f")
    with pytest.raises(ValidationError):
        clean_url("not a url", "f")


def test_profile_load_and_save(db):
    pm = ProfileManager(db)
    full = pm.load()
    assert full.profile.university == "Konya Teknik Üniversitesi"
    assert len(full.skills) == 17 and len(full.interests) == 16
    p = full.profile
    p.grade = 4
    p.english_level = "B2"
    p.city = "  Ankara  "
    pm.save_profile(p)
    again = pm.load().profile
    assert again.grade == 4 and again.english_level == "B2" and again.city == "Ankara"


@pytest.mark.parametrize("field,value", [("grade", 12), ("email", "abc"), ("department", "  "),
                                         ("scope_preference", "x")])
def test_profile_validation(db, field, value):
    pm = ProfileManager(db)
    p = pm.load().profile
    setattr(p, field, value)
    with pytest.raises(ValidationError) as e:
        pm.save_profile(p)
    assert e.value.field == field


def test_skill_crud_and_duplicates(db):
    pm = ProfileManager(db)
    sid = pm.save_skill(SkillData(None, "Docker", SkillLevel.BEGINNER, "github.com/x/docker-demo"))
    s = next(x for x in pm.load().skills if x.id == sid)
    assert s.evidence_url == "https://github.com/x/docker-demo" and s.updated_at is not None
    with pytest.raises(ValidationError):
        pm.save_skill(SkillData(None, "python"))  # büyük/küçük harf duyarsız tekrar
    pm.save_skill(SkillData(sid, "Docker", SkillLevel.ADVANCED))
    assert next(x for x in pm.load().skills if x.id == sid).level == SkillLevel.ADVANCED
    pm.delete_skill(sid)
    assert all(x.id != sid for x in pm.load().skills)


def test_interests(db):
    pm = ProfileManager(db)
    iid = pm.add_interest("Uzay teknolojileri", 2.0)
    with pytest.raises(ValidationError):
        pm.add_interest("uzay TEKNOLOJİLERİ".lower())
    with pytest.raises(ValidationError):
        pm.add_interest("X", weight=5)
    pm.delete_interest(iid)
    assert all(i.id != iid for i in pm.load().interests)


def test_project_crud(db):
    pm = ProjectManager(db)
    assert len(pm.list()) == 7
    pid = pm.save(ProjectData(name="FırsatRadar AI", description="Fırsat asistanı",
                              technologies="Python, PySide6, SQLite", domains=["Yapay zekâ", "Kariyer"],
                              team_members="Ayşe\nMehmet", github_url="github.com/esmanurpolattimur/FirsatRadarAI",
                              stage="MVP"))
    p = pm.get(pid)
    assert p.technologies == ["Python", "PySide6", "SQLite"]
    assert p.team_members == ["Ayşe", "Mehmet"]
    assert p.github_url.startswith("https://")
    assert "problem" in p.missing_fields() and "açıklama" not in p.missing_fields()

    p.problem = "Fırsatlar dağınık."
    pm.save(p)
    assert pm.get(pid).problem == "Fırsatlar dağınık."

    with pytest.raises(ValidationError) as e:
        pm.save(ProjectData(name="veriqen"))
    assert e.value.field == "name"
    with pytest.raises(ValidationError):
        pm.save(ProjectData(name=""))
    # Kendi adıyla yeniden kaydetmek tekrar sayılmaz.
    pm.save(pm.get(pid))

    pm.delete(pid)
    assert pm.get(pid) is None and len(pm.list()) == 7


def test_events_published(db):
    seen = []
    handler = lambda **kw: seen.append(kw)  # noqa: E731
    bus.subscribe("portfolio.changed", handler)
    try:
        ProjectManager(db).save(ProjectData(name="Yeni"))
    finally:
        bus.unsubscribe("portfolio.changed", handler)
    assert len(seen) == 1 and seen[0]["project_id"]


def test_turkish_duplicate_detection():
    from app.portfolio.validation import same_name
    assert same_name("İLGİ ALANI", "ilgi alanı")
    assert same_name("Görüntü İşleme", "goruntu isleme")
    assert clean_list("Bilgisayarlı görü, BİLGİSAYARLI GÖRÜ") == ["Bilgisayarlı görü"]
