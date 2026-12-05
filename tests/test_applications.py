from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app.applications.application_manager import ApplicationManager
from app.applications.task_manager import tasks_for
from app.core.event_bus import bus
from app.database.dto import DateEvidence, OpportunityData
from app.database.models import (
    ApplicationStatus as A, DateType, Notification, NotificationType as T, OpportunityCategory as C,
    OpportunityStatus as S, Reminder,
)
from app.database.repository import OpportunityRepository, SubmissionNotConfirmedError
from app.notifications.calendar_export import build_calendar
from app.notifications.notification_manager import NotificationManager
from app.notifications.windows_toast import LogNotifier
from app.ui.data import calendar_events

TODAY = date(2026, 11, 28)
IST = ZoneInfo("Europe/Istanbul")


def _opp(db, title="Akıllı Kampüs Girişim Programı", days=20, category=C.ENTREPRENEURSHIP, official=True, status=S.OPEN):
    with db.session() as s:
        dates = [] if days is None else [DateEvidence(DateType.APPLICATION_DEADLINE, TODAY + timedelta(days=days),
                                                      official)]
        return OpportunityRepository(s).upsert(OpportunityData(
            title=title, source_url=f"https://ornek.org/{abs(hash(title))}", organization="Kurum", period="2026",
            category=category, status=status, is_official_source=official, dates=dates)).opportunity.id


def _am(db):
    return ApplicationManager(db, today=lambda: TODAY)


def test_task_templates_follow_plan_example():
    tasks = tasks_for(C.ENTREPRENEURSHIP, TODAY + timedelta(days=20), TODAY)
    assert [t for t, _ in tasks] == ["Başvuru şartlarını incele", "Proje sunumunu güncelle", "İş modelini hazırla",
                                     "Takım bilgilerini düzenle", "Bütçe dosyasını hazırla", "Başvuru formunu doldur",
                                     "Başvuruyu gönder"]
    assert tasks[-1][1] == TODAY + timedelta(days=19)
    # Son tarihe az kaldıysa geçmişe düşen hedefler bugüne çekilir.
    short = tasks_for(C.ENTREPRENEURSHIP, TODAY + timedelta(days=3), TODAY)
    assert all(d >= TODAY for _, d in short)
    assert all(d is None for _, d in tasks_for(C.COMPETITION, None, TODAY))  # tarih uydurulmaz


def test_track_is_idempotent_and_creates_tasks(db):
    oid = _opp(db)
    events = []
    handler = lambda **kw: events.append(kw)  # noqa: E731
    bus.subscribe("applications.changed", handler)
    try:
        am = _am(db)
        a1 = am.track(oid)
        a2 = am.track(oid)
    finally:
        bus.unsubscribe("applications.changed", handler)
    assert a1 == a2 and events
    v = am.get(a1)
    assert v.status == A.DISCOVERED and len(v.tasks) == 7 and v.progress == (0, 7)
    assert am.find_for_opportunity(oid) == a1


def test_status_flow_requires_confirmation_and_keeps_history(db):
    am = _am(db)
    aid = am.track(_opp(db))
    for st in (A.REVIEWING, A.ELIGIBLE, A.PREPARING):
        am.set_status(aid, st)
    with pytest.raises(SubmissionNotConfirmedError):
        am.set_status(aid, A.SUBMITTED)
    with pytest.raises(SubmissionNotConfirmedError):
        am.set_status(aid, A.ACCEPTED)
    am.set_status(aid, A.SUBMITTED, user_confirmed=True)
    am.set_status(aid, A.ACCEPTED)
    v = am.get(aid)
    assert v.submitted_at is not None
    assert [h["to"] for h in v.history] == ["discovered", "reviewing", "eligible", "preparing", "submitted", "accepted"]


def test_task_crud_and_order(db):
    am = _am(db)
    aid = am.track(_opp(db, category=C.EDUCATION))
    tid = am.add_task(aid, "Ek belge yükle", TODAY + timedelta(days=2))
    v = am.get(aid)
    assert v.tasks[-1].title == "Ek belge yükle"
    am.move_task(tid, -10)
    assert am.get(aid).tasks[0].id == tid
    am.update_task(tid, done=True, title="Ek belgeyi yükle")
    t0 = am.get(aid).tasks[0]
    assert t0.is_done and t0.title == "Ek belgeyi yükle"
    am.update_task(tid, due_date=None)
    assert am.get(aid).tasks[0].due_date is None
    am.delete_task(tid)
    assert all(t.id != tid for t in am.get(aid).tasks)
    with pytest.raises(Exception):
        am.add_task(aid, "   ")


def test_upcoming_tasks_and_lists(db):
    am = _am(db)
    a = am.track(_opp(db, title="Yakın", days=5))
    am.track(_opp(db, title="Uzak", days=60))
    done = am.track(_opp(db, title="Bitti", days=5))
    am.set_status(done, A.WITHDRAWN)
    titles = {v.opportunity_title for _, v in am.upcoming_tasks(14)}
    assert titles == {"Yakın"}
    assert [v.id for v in am.list([A.WITHDRAWN])] == [done]
    am.delete(a)
    assert am.get(a) is None


def test_tracking_enables_deadline_reminders_regardless_of_score(db):
    am = _am(db)
    oid = _opp(db, title="Puanı düşük ama takipte", days=10)
    clock = datetime.combine(TODAY, time(10), IST).astimezone(timezone.utc)
    nm = NotificationManager(db, LogNotifier(), now=lambda: clock)
    nm.tick()
    with db.session() as s:
        assert not s.scalars(select(Reminder).where(Reminder.opportunity_id == oid)).all()
    am.track(oid)
    nm.tick()
    with db.session() as s:
        assert len(s.scalars(select(Reminder).where(Reminder.opportunity_id == oid)).all()) == 4


def test_followups_for_due_tasks_and_unconfirmed_submission(db):
    am = _am(db)
    aid = am.track(_opp(db, title="Süresi geçmiş", days=-1, category=C.EDUCATION))
    am.set_status(aid, A.PREPARING)
    now = [datetime.combine(TODAY, time(8), IST).astimezone(timezone.utc)]
    nm = NotificationManager(db, LogNotifier(), now=lambda: now[0])
    nm.tick()
    assert not _followups(db)  # hatırlatma saatinden (09:00) önce oluşmaz
    now[0] = datetime.combine(TODAY, time(9, 30), IST).astimezone(timezone.utc)
    nm.tick()
    nm.tick()
    titles = [n.title for n in _followups(db)]
    assert "Başvuruyu gönderdin mi?" in titles
    assert sum(t.startswith("Yapılacaklar:") for t in titles) == 1  # günde bir kez
    am.set_status(aid, A.SUBMITTED, user_confirmed=True)
    now[0] += timedelta(days=1)
    nm.tick()
    assert sum(n.title == "Başvuruyu gönderdin mi?" for n in _followups(db)) == 1


def _followups(db):
    with db.session() as s:
        return s.scalars(select(Notification).where(Notification.notification_type == T.APPLICATION_FOLLOWUP)).all()


def test_calendar_events(db):
    am = _am(db)
    tracked = _opp(db, title="Takipteki", days=5)
    _opp(db, title="Doğrulanmamış", days=6, official=False)
    _opp(db, title="Kapalı", days=7, status=S.CLOSED)
    am.track(tracked)
    evs = calendar_events(db, TODAY, TODAY + timedelta(days=30))
    kinds = {(e.title.split(": ", 1)[1], e.kind) for e in evs if e.kind.startswith("deadline")}
    assert kinds == {("Takipteki", "deadline"), ("Doğrulanmamış", "deadline_unverified")}
    assert any(e.kind == "task" and e.tracked for e in evs)
    only = calendar_events(db, TODAY, TODAY + timedelta(days=30), tracked_only=True)
    assert all(e.tracked for e in only) and only


def test_build_calendar_multiple_events():
    ics = build_calendar([("a", "Son başvuru: A", TODAY, None, None), ("b", "Görev: B", TODAY, "https://x.org", "d")])
    assert ics.count("BEGIN:VEVENT") == 2 and ics.count("BEGIN:VALARM") == 2
