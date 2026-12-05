from datetime import date, timedelta

import pytest

from app.ai.lexicon import find_concepts
from app.ai.matcher import MatchingEngine, MatchingService
from app.ai.requirements import analyze
from app.ai.scorer import (
    ABROAD_ONSITE_CAP, BLOCKER_CAP, DEFAULT_WEIGHTS, OpportunityView, ProfileView, ProjectView, score,
)
from app.database.dto import DateEvidence, OpportunityData
from app.database.models import (
    DateType, Opportunity, OpportunityCategory as C, OpportunityMatch, OpportunityRequirement,
    OpportunityStatus as S, ParticipationMode as P, SkillLevel,
)
from app.database.repository import OpportunityRepository, SettingsRepository
from app.portfolio.project_manager import ProjectData, ProjectManager

TODAY = date(2026, 11, 28)


# --------------------------------------------------------------------------- #
# Kavramlar ve şartlar
# --------------------------------------------------------------------------- #

def test_concepts_bridge_languages():
    assert {"cv", "ai"} <= set(find_concepts("Yapay zekâ ile bilgisayarlı görü"))
    assert "cv" in find_concepts("Computer Vision challenge with OpenCV")
    assert "llm" in find_concepts("Build agents with LangChain")
    assert find_concepts("Seed funding for startups").keys() >= {"entre"}
    assert "agri" not in find_concepts("Seed funding for startups")  # gürültülü kalıp kaldırıldı
    assert "ai" not in find_concepts("Taşımacılık ve aidat")  # kelime sınırı


@pytest.mark.parametrize("title,expected", [
    ("2210-Yurt İçi Yüksek Lisans Burs Programları", {"graduate"}),
    ("2205-Lisans Burs Programı", {"undergrad"}),
    ("2244–Sanayi Doktora Programı", {"phd"}),
    ("EMBO Doktora Sonrası Araştırma Bursları", {"postdoc"}),
    ("1507-KOBİ Ar-Ge Başlangıç Destek Programı", {"company"}),
    ("2247-C STAR Lisans ve STAR Öğretmen Çağrıları", {"undergrad", "teacher"}),
    ("Açık kaynak lisanslı yazılım yarışması", set()),
])
def test_audience_detection(title, expected):
    assert analyze(title, "").title_audiences == expected


def test_requirement_extraction_with_evidence():
    a = analyze("X Hackathon", "Teams of 2-4 people. Open to legal residents of the United States. "
                               "Son sınıf öğrencileri katılabilir. Sunumlar İngilizce yapılacaktır.")
    types = {r.requirement_type for r in a.requirements}
    assert {"team", "citizenship", "grade", "english"} <= types
    assert a.team_required and a.citizenship_other and a.last_year_only
    assert all(r.evidence for r in a.requirements)


# --------------------------------------------------------------------------- #
# Puanlama
# --------------------------------------------------------------------------- #

def _profile(**kw):
    base = dict(department="Yapay Zekâ Mühendisliği", grade=3, country="Türkiye", city="Eskişehir",
                citizenship=None, scope_preference="national_first", career_goals="Yapay zekâ Ar-Ge",
                skills=[("Python", SkillLevel.ADVANCED), ("Makine öğrenmesi", SkillLevel.INTERMEDIATE),
                        ("Bilgisayarlı görü", SkillLevel.INTERMEDIATE), ("Büyük dil modelleri", SkillLevel.BEGINNER)],
                interests=[("Hackathon ve ideathon", 1.0), ("Sürdürülebilirlik", 1.0), ("TÜBİTAK projeleri", 1.0)],
                projects=[ProjectView(1, "GüvenLLM", "LLM güvenliği", find_concepts("LLM güvenliği yapay zeka")),
                          ProjectView(2, "Akıllı Kampüs", "Sürdürülebilir lojistik akıllı şehir",
                                      find_concepts("Sürdürülebilir lojistik akıllı şehir")),
                          ProjectView(3, "Arşiv", "Araştırma", find_concepts("Araştırma"))])
    base.update(kw)
    return ProfileView(**base)


def _opp(**kw):
    base = dict(id=1, title="Global AI Hackathon", description="Build LLM agents with Python. Online.",
                organization="Devpost", category=C.COMPETITION, subcategory="Hackathon", status=S.OPEN,
                deadline=TODAY + timedelta(days=20), participation=P.ONLINE, city=None, country=None,
                accepts_students=None, requires_company=None)
    base.update(kw)
    return OpportunityView(**base)


def _score(opp, profile=None):
    return score(profile or _profile(), opp, analyze(opp.title, opp.description), TODAY)


def test_weights_sum_to_100():
    assert sum(DEFAULT_WEIGHTS.values()) == 100


def test_relevant_online_ai_hackathon_scores_high_with_reasons():
    r = _score(_opp())
    assert r.total >= 75 and not r.blockers
    assert any("Bölümünle" in x for x in r.reasons)
    assert any("GüvenLLM" in x for x in r.reasons)
    assert r.related_projects[0][1] == "GüvenLLM"
    assert set(r.breakdown) == set(DEFAULT_WEIGHTS)
    assert all(0 <= r.breakdown[k] <= DEFAULT_WEIGHTS[k] for k in r.breakdown)


def test_implied_ai_skill_not_reported_missing():
    r = _score(_opp(title="AI Challenge", description="Artificial intelligence projects."))
    assert not any("Yapay zekâ" in g and "Profilinde" in g for g in r.gaps)


def test_ineligible_audience_is_blocker_and_caps_score():
    r = _score(_opp(title="2244–Sanayi Doktora Programı 2026 Yılı Çağrısı Açıldı", category=C.RESEARCH_GRANT,
                    subcategory=None, description="Yapay zeka ve makine öğrenmesi alanında doktora."))
    assert r.blockers and r.total <= BLOCKER_CAP
    assert "Şartlar uygun görünmüyor" in r.recommendation


def test_foreign_residency_is_blocker():
    r = _score(_opp(description="AI hackathon. Open to legal residents of the United States only."))
    assert r.blockers and r.total <= BLOCKER_CAP


def test_abroad_onsite_capped_with_explanation():
    r = _score(_opp(participation=P.ONSITE, city="Toronto, Canada"))
    assert r.total <= ABROAD_ONSITE_CAP
    assert any("yurt dışında" in g.lower() for g in r.gaps)


def test_closed_gets_zero_timing_and_next_period_advice():
    r = _score(_opp(status=S.CLOSED, deadline=TODAY - timedelta(days=3)))
    assert r.breakdown["timing"] == 0
    assert "sonraki dönem" in r.recommendation


def test_generic_concept_alone_does_not_relate_project():
    r = _score(_opp(title="Bilimsel araştırma destek çağrısı", description="Araştırma projeleri desteklenir.",
                    category=C.RESEARCH_GRANT, subcategory=None, participation=P.UNKNOWN))
    assert not any(name == "Arşiv" for _, name, *_ in r.related_projects)


def test_field_agnostic_undergrad_program_gets_department_credit():
    r = _score(_opp(title="2209-A Üniversite Öğrencileri Araştırma Projeleri Destekleme Programı",
                    description="Bütün alanlardaki lisans öğrencileri başvurabilir.", category=C.RESEARCH_GRANT,
                    subcategory=None, participation=P.UNKNOWN, organization="TÜBİTAK", deadline=None,
                    status=S.ANNOUNCED))
    assert r.breakdown["department"] >= 0.7 * DEFAULT_WEIGHTS["department"]
    assert r.breakdown["academic"] == DEFAULT_WEIGHTS["academic"]
    assert any("doğrula" in g for g in r.gaps)  # tarih bilinmiyor


def test_mixed_audience_needs_verification():
    r = _score(_opp(title="Bilim okulları destek programı", description="Öğretmenler ve lisans öğrencileri için.",
                    category=C.RESEARCH_GRANT, subcategory=None))
    assert r.breakdown["academic"] < DEFAULT_WEIGHTS["academic"]
    assert any("başvuru sahibinin" in g for g in r.gaps)


# --------------------------------------------------------------------------- #
# Motor ve veritabanı
# --------------------------------------------------------------------------- #

def _add(session, title, desc, **kw):
    data = dict(title=title, description=desc, source_url=f"https://devpost.com/{abs(hash(title))}",
                organization="Devpost", category=C.COMPETITION, subcategory="Hackathon", period="2026",
                is_official_source=True, status=S.OPEN, participation_mode=P.ONLINE,
                dates=[DateEvidence(DateType.APPLICATION_DEADLINE, TODAY + timedelta(days=30), True)])
    data.update(kw)
    return OpportunityRepository(session).upsert(OpportunityData(**data)).opportunity.id


def test_engine_stores_general_and_project_matches(db):
    ProjectManager(db).save(ProjectData(id=None, name="GörüNet X", description="Bilgisayarlı görü ve VLM",
                                        technologies=["PyTorch", "YOLO"]))
    with db.session() as s:
        a = _add(s, "Computer Vision Hackathon", "Object detection with YOLO and PyTorch. Teams of 2-4.")
        b = _add(s, "Doktora Sonrası Burs", "Postdoctoral fellowship", category=C.SCHOLARSHIP, subcategory=None)
    engine = MatchingEngine(db, today=TODAY)
    assert engine.match() == 2
    assert engine.match() == 2  # tekrar çalıştırma çoğaltmaz
    with db.session() as s:
        general = s.query(OpportunityMatch).filter_by(opportunity_id=a, project_id=None).one()
        assert general.score > 60 and general.method.startswith("rule")
        project_rows = s.query(OpportunityMatch).filter(OpportunityMatch.opportunity_id == a,
                                                        OpportunityMatch.project_id.isnot(None)).all()
        assert project_rows and len(project_rows) == len(general.related_project_ids)
        blocked = s.query(OpportunityMatch).filter_by(opportunity_id=b, project_id=None).one()
        assert blocked.hard_blockers and blocked.score <= BLOCKER_CAP
        reqs = s.query(OpportunityRequirement).filter_by(opportunity_id=a).all()
        assert any(r.requirement_type == "team" for r in reqs)


def test_engine_preserves_manual_requirements(db):
    with db.session() as s:
        oid = _add(s, "AI Hackathon", "Teams of 3.")
        o = s.get(Opportunity, oid)
        o.requirements.append(OpportunityRequirement(requirement_type="other", value="Elle eklendi",
                                                     extracted_by="manual"))
    MatchingEngine(db, today=TODAY).match([oid])
    MatchingEngine(db, today=TODAY).match([oid])
    with db.session() as s:
        reqs = s.query(OpportunityRequirement).filter_by(opportunity_id=oid).all()
        assert sum(r.extracted_by == "manual" for r in reqs) == 1
        assert sum(r.requirement_type == "team" for r in reqs) == 1


def test_custom_weights_from_settings(db):
    with db.session() as s:
        oid = _add(s, "AI Hackathon", "Machine learning")
        SettingsRepository(s).set("matching.weights", {**DEFAULT_WEIGHTS, "timing": 0, "skills": 30})
    MatchingEngine(db, today=TODAY).match([oid])
    with db.session() as s:
        m = s.query(OpportunityMatch).filter_by(opportunity_id=oid, project_id=None).one()
        assert m.score_breakdown["timing"] == 0 and m.score_breakdown["skills"] <= 30


def test_service_rematches_on_events(db):
    service = MatchingService(MatchingEngine(db, today=TODAY))
    with db.session() as s:
        oid = _add(s, "AI Hackathon", "Machine learning")
    service._on_opportunity(opportunity_id=oid)
    service.flush_now()
    with db.session() as s:
        first = s.query(OpportunityMatch).filter_by(opportunity_id=oid, project_id=None).one().score
    # Profil değişince bütün fırsatlar yeniden puanlanır.
    ProjectManager(db).save(ProjectData(id=None, name="ML Platform", description="Machine learning platformu",
                                        technologies=["scikit-learn"]))
    service._on_profile()
    service.flush_now()
    with db.session() as s:
        m = s.query(OpportunityMatch).filter_by(opportunity_id=oid, project_id=None).one()
        assert m.score >= first


# --------------------------------------------------------------------------- #
# Duyuru eki farklı başlıkların birleştirilmesi
# --------------------------------------------------------------------------- #

def test_announcement_variants_merge_and_keep_deadline_history(session):
    repo = OpportunityRepository(session)
    base = dict(organization="TÜBİTAK", period="2026", is_official_source=True)
    first = repo.upsert(OpportunityData(
        title="4006-TÜBİTAK Bilim Fuarları Destekleme Programı 13. Dönem Çağrıları Açıldı",
        source_url="https://tubitak.gov.tr/a", dates=[DateEvidence(DateType.APPLICATION_DEADLINE, date(2026, 11, 20), True)],
        **base)).opportunity
    ext = repo.upsert(OpportunityData(
        title="4006-TÜBİTAK Bilim Fuarları Destekleme Programı 13. Dönem Çağrılarının Başvuru Süresi Uzatıldı",
        source_url="https://tubitak.gov.tr/b", dates=[DateEvidence(DateType.APPLICATION_DEADLINE, date(2026, 11, 30), True)],
        **base))
    assert ext.opportunity.id == first.id and not ext.created
    assert first.deadline == date(2026, 11, 30)
    assert len(repo.date_history(first, DateType.APPLICATION_DEADLINE)) == 2
    assert {s.url for s in first.sources} == {"https://tubitak.gov.tr/a", "https://tubitak.gov.tr/b"}
    other = repo.upsert(OpportunityData(
        title="4006-TÜBİTAK Bilim Fuarları Destekleme Programı 14. Dönem Çağrıları Açıldı",
        source_url="https://tubitak.gov.tr/c", **base))
    assert other.created
