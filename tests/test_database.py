from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError

from app.database.dto import DateEvidence, OpportunityData
from app.database.models import (
    ApplicationStatus, Confidence, DateType, Notification, NotificationType, Opportunity,
    OpportunityCategory, OpportunityStatus, Source, User, VerificationStatus,
)
from app.database.repository import (
    ApplicationRepository, OpportunityRepository, SettingsRepository, SourceRepository,
    SubmissionNotConfirmedError, UserRepository,
)
from app.database.models import ScanStatus
from app.seed.initial_data import seed_initial_data

EXPECTED_TABLES = {
    "users", "skills", "interests", "projects", "opportunities", "sources", "opportunity_sources",
    "opportunity_requirements", "opportunity_matches", "historical_events", "predictions",
    "applications", "tasks", "reminders", "notifications", "settings", "scan_runs",
}


def _opp(**kw):
    base = dict(title="Yapay Zekâ Proje Yarışması", organization="TÜBİTAK", period="2026",
                source_url="https://tubitak.gov.tr/yarisma?utm_source=x",
                category=OpportunityCategory.COMPETITION, is_official_source=True,
                status=OpportunityStatus.OPEN)
    base.update(kw)
    return OpportunityData(**base)


def test_all_tables_exist(db):
    assert EXPECTED_TABLES <= set(inspect(db.engine).get_table_names())


def test_seed_profile_and_idempotent(db):
    with db.session() as s:
        user = UserRepository(s).primary()
        assert user.university == "Anadolu Örnek Üniversitesi"
        assert user.grade == 3
        assert len(user.skills) == 17
        assert len(user.interests) == 16
        assert {p.name for p in user.projects} >= {"Akıllı Kampüs", "GüvenLLM", "Risk Kalkanı"}
        assert len(SourceRepository(s).list()) == 16
        # Hiçbir kaynak entegrasyonu doğrulanmış gibi gösterilmez.
        assert not any(src.integration_verified for src in SourceRepository(s).list())
        assert seed_initial_data(s) is False
        assert len(s.scalars(select(User)).all()) == 1


def test_linkedin_not_scraped_by_default(session):
    li = SourceRepository(session).get_by_key("linkedin")
    assert li.is_active is False and "scraping" in li.terms_note


def test_upsert_dedup_same_listing(session):
    repo = OpportunityRepository(session)
    r1 = repo.upsert(_opp())
    r2 = repo.upsert(_opp(title="  yapay zeka proje YARISMASI "))
    assert r1.created and not r2.created
    assert r1.opportunity.id == r2.opportunity.id
    assert session.query(Opportunity).count() == 1


def test_same_title_different_period_not_merged(session):
    repo = OpportunityRepository(session)
    a = repo.upsert(_opp(period="2025")).opportunity
    b = repo.upsert(_opp(period="2026")).opportunity
    assert a.id != b.id


def test_same_url_new_period_creates_new_record(session):
    repo = OpportunityRepository(session)
    a = repo.upsert(_opp(period="2025")).opportunity
    b = repo.upsert(_opp(period="2026", title="Yapay Zekâ Proje Yarışması 2026")).opportunity
    assert a.id != b.id


def test_merge_keeps_all_source_links(session):
    repo = OpportunityRepository(session)
    repo.upsert(_opp())
    opp = repo.upsert(_opp(source_url="https://www.youthall.com/ilan/123", is_official_source=False)).opportunity
    urls = {s.url for s in opp.sources}
    assert urls == {"https://tubitak.gov.tr/yarisma", "https://youthall.com/ilan/123"}
    assert opp.verification == VerificationStatus.VERIFIED_OFFICIAL


def test_secondary_source_only(session):
    opp = OpportunityRepository(session).upsert(
        _opp(source_url="https://devpost.com/x", is_official_source=False)).opportunity
    assert opp.verification == VerificationStatus.SECONDARY_SOURCE


def test_unknown_values_do_not_erase_known(session):
    repo = OpportunityRepository(session)
    repo.upsert(_opp(city="Ankara"))
    opp = repo.upsert(_opp(city=None, status=OpportunityStatus.UNKNOWN)).opportunity
    assert opp.city == "Ankara"
    assert opp.status == OpportunityStatus.OPEN


def test_deadline_change_history_kept(session):
    repo = OpportunityRepository(session)
    d1 = DateEvidence(DateType.APPLICATION_DEADLINE, date(2026, 12, 15), is_official=True,
                      confidence=Confidence.HIGH, source_url="https://tubitak.gov.tr/yarisma")
    d2 = DateEvidence(DateType.APPLICATION_DEADLINE, date(2026, 12, 22), is_official=True,
                      confidence=Confidence.HIGH, source_url="https://tubitak.gov.tr/yarisma")
    repo.upsert(_opp(dates=[d1]))
    result = repo.upsert(_opp(dates=[d2]))
    opp = result.opportunity
    assert opp.deadline == date(2026, 12, 22)
    assert result.date_changes == [(DateType.APPLICATION_DEADLINE, date(2026, 12, 15), date(2026, 12, 22))]
    history = repo.date_history(opp, DateType.APPLICATION_DEADLINE)
    assert [h.value for h in history] == [date(2026, 12, 15), date(2026, 12, 22)]
    assert history[0].superseded_at is not None


def test_unofficial_source_cannot_override_official_date(session):
    repo = OpportunityRepository(session)
    repo.upsert(_opp(dates=[DateEvidence(DateType.APPLICATION_DEADLINE, date(2026, 12, 15), True)]))
    opp = repo.upsert(_opp(source_url="https://blog.example/x", is_official_source=False,
                           dates=[DateEvidence(DateType.APPLICATION_DEADLINE, date(2027, 1, 5), False)])).opportunity
    assert opp.deadline == date(2026, 12, 15)


def test_unofficial_source_cannot_reopen_closed(session):
    repo = OpportunityRepository(session)
    repo.upsert(_opp(status=OpportunityStatus.CLOSED))
    opp = repo.upsert(_opp(source_url="https://x.example/y", is_official_source=False,
                           status=OpportunityStatus.OPEN)).opportunity
    assert opp.status == OpportunityStatus.CLOSED


def test_requires_source_url_and_rejects_predicted():
    with pytest.raises(ValueError):
        OpportunityData(title="x", source_url="")
    with pytest.raises(ValueError):
        OpportunityData(title="x", source_url="https://a", status=OpportunityStatus.PREDICTED)


def test_demo_flag(session):
    opp = OpportunityRepository(session).upsert(_opp(is_demo=True)).opportunity
    assert opp.is_demo and opp.verification == VerificationStatus.DEMO
    assert OpportunityRepository(session).list(include_demo=False) == []


def test_refresh_statuses_and_upcoming(session):
    repo = OpportunityRepository(session)
    today = date(2026, 11, 28)
    soon = repo.upsert(_opp(title="A", dates=[DateEvidence(DateType.APPLICATION_DEADLINE, today + timedelta(days=3), True)])).opportunity
    later = repo.upsert(_opp(title="B", dates=[DateEvidence(DateType.APPLICATION_DEADLINE, today + timedelta(days=20), True)])).opportunity
    past = repo.upsert(_opp(title="C", dates=[DateEvidence(DateType.APPLICATION_DEADLINE, today - timedelta(days=1), True)])).opportunity
    nodate = repo.upsert(_opp(title="D")).opportunity
    assert repo.refresh_statuses(today) == 2
    assert soon.status == OpportunityStatus.CLOSING_SOON
    assert later.status == OpportunityStatus.OPEN
    assert past.status == OpportunityStatus.CLOSED
    assert nodate.status == OpportunityStatus.OPEN  # tarih yoksa durum tahmin edilmez
    upcoming = [o.title for o, _ in repo.upcoming_deadlines(today, 30)]
    assert upcoming == ["A", "B"]


def test_application_submission_requires_user_confirmation(session):
    user = UserRepository(session).primary()
    opp = OpportunityRepository(session).upsert(_opp()).opportunity
    repo = ApplicationRepository(session)
    app = repo.get_or_create(user, opp)
    assert repo.get_or_create(user, opp).id == app.id
    repo.set_status(app, ApplicationStatus.PREPARING)
    with pytest.raises(SubmissionNotConfirmedError):
        repo.set_status(app, ApplicationStatus.SUBMITTED)
    with pytest.raises(SubmissionNotConfirmedError):
        repo.set_status(app, ApplicationStatus.ACCEPTED)
    repo.set_status(app, ApplicationStatus.SUBMITTED, user_confirmed=True)
    assert app.submitted_confirmed_by_user and app.submitted_at is not None
    repo.set_status(app, ApplicationStatus.ACCEPTED)
    assert [h["to"] for h in app.status_history] == ["discovered", "preparing", "submitted", "accepted"]


def test_tasks(session):
    user = UserRepository(session).primary()
    opp = OpportunityRepository(session).upsert(_opp()).opportunity
    repo = ApplicationRepository(session)
    app = repo.get_or_create(user, opp)
    tasks = repo.add_tasks(app, ["Başvuru şartlarını incele", "Proje sunumunu güncelle"])
    repo.toggle_task(tasks[0], True)
    assert [t.position for t in app.tasks] == [0, 1]
    assert tasks[0].is_done and tasks[0].done_at is not None


def test_settings_defaults_and_secret_rejected(session):
    repo = SettingsRepository(session)
    assert repo.get("timezone") == "Europe/Istanbul"
    assert sum(repo.get("matching.weights").values()) == 100
    assert repo.get("app.start_with_windows") is False
    repo.set("notifications.daily_limit", 5)
    assert repo.get("notifications.daily_limit") == 5
    with pytest.raises(ValueError):
        repo.set("llm.api_key", "sk-xxx")


def test_datetimes_are_utc_aware_and_naive_rejected(db):
    with db.session() as s:
        opp = OpportunityRepository(s).upsert(_opp()).opportunity
        oid = opp.id
    with db.session() as s:
        opp = s.get(Opportunity, oid)
        assert opp.first_seen_at.tzinfo == timezone.utc
    with pytest.raises(Exception):
        with db.session() as s:
            s.get(Opportunity, oid).last_checked_at = datetime(2026, 1, 1)


def test_notification_dedup_unique(db):
    with pytest.raises(IntegrityError):
        with db.session() as s:
            for _ in range(2):
                s.add(Notification(notification_type=NotificationType.NEW_OPPORTUNITY,
                                   title="t", body="b", dedup_key="new:1"))
            s.flush()


def test_scan_run_tracking(session):
    repo = SourceRepository(session)
    src = repo.get_by_key("tubitak")
    now = datetime.now(timezone.utc)
    assert src in repo.due_for_scan(now)
    for _ in range(3):
        repo.finish_scan(repo.start_scan(src), status=ScanStatus.FAILED, error="HTTP 503")
    assert src.consecutive_failures == 3 and src.last_error == "HTTP 503"
    assert src in repo.unhealthy()
    repo.finish_scan(repo.start_scan(src), status=ScanStatus.SUCCESS, found=4, new=2)
    assert src.consecutive_failures == 0
    assert src not in repo.due_for_scan(now)
    assert src.key in {s.key for s in repo.due_for_scan(now + timedelta(hours=7))}


def test_backup_and_restore(db, tmp_path):
    with db.session() as s:
        OpportunityRepository(s).upsert(_opp())
    backup = db.backup(tmp_path / "backups")
    with db.session() as s:
        s.query(Opportunity).delete()
    with db.session() as s:
        assert s.query(Opportunity).count() == 0
    db.restore(backup)
    with db.session() as s:
        assert s.query(Opportunity).count() == 1


def test_restore_rejects_invalid_file(db, tmp_path):
    bad = tmp_path / "bad.db"
    bad.write_text("not a db", encoding="utf-8")
    with pytest.raises(ValueError):
        db.restore(bad)


def test_shared_listing_page_url_does_not_merge_different_titles(session):
    repo = OpportunityRepository(session)
    a = repo.upsert(_opp(title="2209-A Üniversite Öğrencileri Araştırma Projeleri")).opportunity
    b = repo.upsert(_opp(title="BİGG Bireysel Genç Girişim Programı")).opportunity
    assert a.id != b.id
    assert len(repo.find_by_source_url_all("https://tubitak.gov.tr/yarisma")) == 2


def test_same_url_similar_title_merges(session):
    repo = OpportunityRepository(session)
    a = repo.upsert(_opp(title="Yapay Zekâ Proje Yarışması", organization="TÜBİTAK")).opportunity
    b = repo.upsert(_opp(title="Yapay Zeka Proje Yarışmaları", organization="TÜBİTAK BİDEB")).opportunity
    assert a.id == b.id


def test_rescan_does_not_flip_computed_statuses(session):
    repo = OpportunityRepository(session)
    today = date(2026, 11, 28)
    soon = [DateEvidence(DateType.APPLICATION_DEADLINE, today + timedelta(days=2), True)]
    repo.upsert(_opp(title="Yakında kapanan", dates=soon))
    repo.refresh_statuses(today)
    again = repo.upsert(_opp(title="Yakında kapanan", dates=soon))
    assert again.opportunity.status == OpportunityStatus.CLOSING_SOON and not again.updated

    past = [DateEvidence(DateType.APPLICATION_DEADLINE, date(2020, 1, 1), True)]
    repo.upsert(_opp(title="Geçmiş", period="2020", dates=past))
    repo.refresh_statuses(today)
    r = repo.upsert(_opp(title="Geçmiş", period="2020", dates=past))
    assert r.opportunity.status == OpportunityStatus.CLOSED


def test_upcoming_without_start_not_reopened(session):
    repo = OpportunityRepository(session)
    today = date(2026, 11, 28)
    o = repo.upsert(_opp(title="Yakında", status=OpportunityStatus.UPCOMING,
                         dates=[DateEvidence(DateType.APPLICATION_DEADLINE, today, True)])).opportunity
    repo.refresh_statuses(today)
    assert o.status == OpportunityStatus.UPCOMING
    repo.refresh_statuses(today + timedelta(days=1))
    assert o.status == OpportunityStatus.CLOSED
