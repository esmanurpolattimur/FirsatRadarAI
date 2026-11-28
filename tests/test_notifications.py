from datetime import date, datetime, time, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app.core import autostart
from app.database.dto import DateEvidence, OpportunityData
from app.database.models import (
    Application, ApplicationStatus, DateType, Notification, NotificationPriority as P, NotificationType as T,
    Opportunity, OpportunityCategory as C, OpportunityMatch, OpportunityStatus as S, Reminder, ScanStatus,
)
from app.database.repository import OpportunityRepository, SettingsRepository, SourceRepository, UserRepository
from app.notifications.calendar_export import build_ics, write_ics
from app.notifications.notification_manager import NotificationManager
from app.notifications.notification_rules import NotificationSettings, in_quiet_hours
from app.notifications.windows_toast import LogNotifier

IST = ZoneInfo("Europe/Istanbul")


def at(day: date, hh: int, mm: int = 0) -> datetime:
    return datetime.combine(day, time(hh, mm), IST).astimezone(timezone.utc)


TODAY = date(2026, 11, 28)


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


def _manager(db, clock, notifier=None):
    return NotificationManager(db, notifier or LogNotifier(), now=clock)


def _opp(session, title="AI Hackathon", deadline_days=10, score=85.0, status=S.OPEN, blockers=(), demo=False,
         official=True, category=C.COMPETITION, **kw):
    dates = [] if deadline_days is None else [
        DateEvidence(DateType.APPLICATION_DEADLINE, TODAY + timedelta(days=deadline_days), official)]
    o = OpportunityRepository(session).upsert(OpportunityData(
        title=title, source_url=f"https://devpost.com/{abs(hash(title))}", organization="Devpost", period="2026",
        category=category, status=status, is_official_source=official, is_demo=demo, dates=dates, **kw)).opportunity
    if score is not None:
        user = UserRepository(session).primary()
        session.add(OpportunityMatch(opportunity=o, user_id=user.id, project_id=None, score=score,
                                     hard_blockers=list(blockers), reasons=["neden"], related_project_ids=[]))
    session.flush()
    return o.id


def _notes(db):
    with db.session() as s:
        return [(n.notification_type, n.priority, n.title, n.delivered_at is not None, n.suppressed_reason)
                for n in s.scalars(select(Notification).order_by(Notification.id))]


def _settings(**over):
    base = dict(notifications_enabled=True)
    get = {"notifications.enabled": True, "notifications.quiet_hours": {"start": "23:00", "end": "08:00"},
           "notifications.daily_limit": 10, "notifications.min_match_score": 70,
           "notifications.reminder_min_score": 80, "notifications.categories": {},
           "deadline_reminder_days": [7, 3, 1, 0], "notifications.reminder_hour": 9, "timezone": "Europe/Istanbul"}
    get.update(over)
    return NotificationSettings.from_store(get.get)


# --------------------------------------------------------------------------- #
# Kurallar
# --------------------------------------------------------------------------- #

def test_quiet_hours_across_midnight_and_disabled():
    s = _settings()
    assert in_quiet_hours(at(TODAY, 23, 30), s) and in_quiet_hours(at(TODAY, 7, 59), s)
    assert not in_quiet_hours(at(TODAY, 8, 0), s) and not in_quiet_hours(at(TODAY, 14, 0), s)
    day = _settings(**{"notifications.quiet_hours": {"start": "12:00", "end": "13:00"}})
    assert in_quiet_hours(at(TODAY, 12, 30), day) and not in_quiet_hours(at(TODAY, 13, 30), day)
    off = _settings(**{"notifications.quiet_hours": {"start": None, "end": None}})
    assert not in_quiet_hours(at(TODAY, 3, 0), off)


# --------------------------------------------------------------------------- #
# Son tarih hatırlatmaları
# --------------------------------------------------------------------------- #

def test_reminders_planned_at_local_9am_and_fire_once(db):
    with db.session() as s:
        oid = _opp(s, deadline_days=10)
    clock = Clock(at(TODAY, 10))
    nm = _manager(db, clock)
    nm.tick()
    with db.session() as s:
        rems = s.scalars(select(Reminder).where(Reminder.opportunity_id == oid).order_by(Reminder.remind_at)).all()
        assert [r.reminder_type for r in rems] == [T.DEADLINE_7D, T.DEADLINE_3D, T.DEADLINE_1D, T.DEADLINE_TODAY]
        assert rems[0].remind_at == at(TODAY + timedelta(days=3), 9)
    for days_after, expected in [(3, (T.DEADLINE_7D, P.MEDIUM)), (7, (T.DEADLINE_3D, P.MEDIUM)),
                                 (9, (T.DEADLINE_1D, P.HIGH)), (10, (T.DEADLINE_TODAY, P.CRITICAL))]:
        clock.t = at(TODAY + timedelta(days=days_after), 9, 1)
        nm.tick()
        nm.tick()  # aynı dakikada tekrar: çoğaltmaz
        assert _notes(db)[-1][:2] == expected
    titles = [n[2] for n in _notes(db)]
    assert titles == ["Son başvuruya 7 gün kaldı", "Son başvuruya 3 gün kaldı", "Son başvuruya 1 gün kaldı",
                      "Son gün bugün"]
    assert all(n[3] for n in _notes(db))


def test_late_discovery_skips_past_reminders(db):
    with db.session() as s:
        oid = _opp(s, deadline_days=2)
    nm = _manager(db, Clock(at(TODAY, 15)))
    nm.tick()
    with db.session() as s:
        types = {r.reminder_type for r in s.scalars(select(Reminder).where(Reminder.opportunity_id == oid))}
    assert types == {T.DEADLINE_1D, T.DEADLINE_TODAY}


def test_deadline_change_replans_and_close_cancels(db):
    with db.session() as s:
        oid = _opp(s, title="Uzayan çağrı", deadline_days=10)
    nm = _manager(db, Clock(at(TODAY, 10)))
    nm.tick()
    with db.session() as s:
        OpportunityRepository(s).set_date(s.get(Opportunity, oid), DateEvidence(
            DateType.APPLICATION_DEADLINE, TODAY + timedelta(days=20), True))
    nm.tick()
    with db.session() as s:
        active = s.scalars(select(Reminder).where(Reminder.opportunity_id == oid, Reminder.is_cancelled.is_(False))).all()
        cancelled = s.scalars(select(Reminder).where(Reminder.opportunity_id == oid, Reminder.is_cancelled.is_(True))).all()
        assert len(active) == 4 and len(cancelled) == 4
        assert min(r.remind_at for r in active) == at(TODAY + timedelta(days=13), 9)
        s.get(Opportunity, oid).status = S.CLOSED
    nm.tick()
    with db.session() as s:
        assert not s.scalars(select(Reminder).where(Reminder.opportunity_id == oid, Reminder.is_cancelled.is_(False),
                                                    Reminder.is_sent.is_(False))).all()


def test_tracking_rules(db):
    with db.session() as s:
        low = _opp(s, title="Düşük puan", score=40)
        strong_not_reminded = _opp(s, title="Çok uygun ama hatırlatma eşiğinin altında", score=75)
        blocked = _opp(s, title="Engelli", score=90, blockers=["doktora"])
        demo = _opp(s, title="Demo", score=95, demo=True)
        tracked_app = _opp(s, title="Başvurum var", score=10)
        submitted = _opp(s, title="Gönderildi", score=95)
        user = UserRepository(s).primary()
        s.add(Application(user_id=user.id, opportunity_id=tracked_app, status=ApplicationStatus.PREPARING))
        s.add(Application(user_id=user.id, opportunity_id=submitted, status=ApplicationStatus.SUBMITTED,
                          submitted_confirmed_by_user=True))
    _manager(db, Clock(at(TODAY, 10))).tick()
    with db.session() as s:
        with_rem = {r.opportunity_id for r in s.scalars(select(Reminder))}
    assert with_rem == {tracked_app}


# --------------------------------------------------------------------------- #
# Teslim kuralları
# --------------------------------------------------------------------------- #

def test_quiet_hours_defer_then_deliver(db):
    with db.session() as s:
        _opp(s, deadline_days=0)
    clock = Clock(at(TODAY, 6, 0))  # sessiz saat; bugünün 09:00 hatırlatması henüz gelmedi
    nm = _manager(db, clock)
    nm.tick()
    assert _notes(db) == []
    clock.t = at(TODAY, 9, 0)
    with db.session() as s:
        SettingsRepository(s).set("notifications.quiet_hours", {"start": "08:30", "end": "10:00"})
    nm.tick()
    assert _notes(db)[0][3] is False and _notes(db)[0][4] is None  # bekliyor
    clock.t = at(TODAY, 10, 1)
    nm.tick()
    assert _notes(db)[0][3] is True


def test_daily_limit_suppresses_but_not_critical(db):
    with db.session() as s:
        SettingsRepository(s).set("notifications.daily_limit", 1)
        _opp(s, title="Bir", deadline_days=1)
        _opp(s, title="İki", deadline_days=1)
        _opp(s, title="Bugün", deadline_days=0)
    _manager(db, Clock(at(TODAY, 9, 5))).tick()
    notes = _notes(db)
    delivered = [n for n in notes if n[3]]
    # Öncelik sırası: kritik önce teslim edilir ve sınırı doldurur. Son tarih hatırlatmaları
    # kaybolmaz; bastırılmadan bekletilir (yarın, son tarih geçmediyse teslim edilir).
    assert [n[1] for n in delivered] == [P.CRITICAL]
    assert sum(1 for n in notes if n[4] == "Günlük bildirim sınırı aşıldı") == 0
    assert sum(1 for n in notes if not n[3] and n[4] is None) == 2
    # Sınır dolduktan sonra gelen kritik bildirim yine de teslim edilir.
    with db.session() as s:
        _opp(s, title="Bugün de", deadline_days=0)
    _manager(db, Clock(at(TODAY, 9, 10))).tick()
    assert sum(1 for n in _notes(db) if n[3] and n[1] == P.CRITICAL) == 2


def test_disabled_and_category_off(db):
    with db.session() as s:
        _opp(s, title="Staj", deadline_days=0, category=C.INTERNSHIP)
        SettingsRepository(s).set("notifications.categories", {"internship": False})
    _manager(db, Clock(at(TODAY, 9, 5))).tick()
    assert _notes(db)[0][4] == "Bu kategori için bildirimler kapalı"
    with db.session() as s:
        _opp(s, title="Yarışma", deadline_days=0)
        SettingsRepository(s).set("notifications.enabled", False)
    _manager(db, Clock(at(TODAY, 9, 6))).tick()
    assert _notes(db)[-1][4] == "Bildirimler kapalı"


def test_notifier_failure_recorded_not_retried(db):
    class Broken:
        name = "broken"

        def show(self, toast):
            raise OSError("bildirim servisi yok")

    with db.session() as s:
        _opp(s, deadline_days=0)
    nm = _manager(db, Clock(at(TODAY, 9, 5)), Broken())
    nm.tick()
    nm.tick()
    with db.session() as s:
        n = s.scalars(select(Notification)).one()
        assert "bildirim servisi yok" in n.delivery_error and n.delivered_at is None


# --------------------------------------------------------------------------- #
# Olay tabanlı bildirimler
# --------------------------------------------------------------------------- #

def test_high_match_individual_then_grouped(db):
    notifier = LogNotifier()
    nm = _manager(db, Clock(at(TODAY, 12)), notifier)
    with db.session() as s:
        ids = [_opp(s, title=f"Çok uygun {i}", score=80 + i) for i in range(2)]
        low = _opp(s, title="Uygun değil", score=30)
    nm._on_matches_updated(opportunity_ids=ids + [low])
    nm._on_matches_updated(opportunity_ids=ids)  # tekrar: çoğaltmaz
    highs = [n for n in _notes(db) if n[0] == T.HIGH_MATCH]
    assert len(highs) == 2 and all(n[2] == "Çok uygun yeni fırsat" and n[3] for n in highs)
    assert "Uygunluk: %8" in notifier.shown[0].body
    with db.session() as s:
        many = [_opp(s, title=f"Toplu {i}", score=90) for i in range(5)]
    nm._on_matches_updated(opportunity_ids=many)
    notes = _notes(db)
    group = [n for n in notes if n[2] == "5 çok uygun yeni fırsat"]
    assert len(group) == 1 and group[0][3]
    assert sum(1 for n in notes if n[4] == "Toplu bildirimde yer aldı") == 5


def test_application_opened_requires_official_and_tracked(db):
    nm = _manager(db, Clock(at(TODAY, 12)))
    with db.session() as s:
        good = _opp(s, title="Resmî açıldı", score=85)
        unofficial = _opp(s, title="İkincil açıldı", score=85, official=False)
    nm._on_opportunity_updated(opportunity_id=good, previous_status=S.UPCOMING)
    nm._on_opportunity_updated(opportunity_id=unofficial, previous_status=S.UPCOMING)
    nm._on_opportunity_updated(opportunity_id=good, previous_status=S.OPEN)  # değişiklik değil
    nm.deliver_pending()
    opened = [n for n in _notes(db) if n[0] == T.APPLICATION_OPENED]
    assert len(opened) == 1 and opened[0][2] == "Başvurular açıldı"


def test_scan_digest_and_source_error_once_per_streak(db):
    nm = _manager(db, Clock(at(TODAY, 12)))
    nm._on_scan_finished(SimpleNamespace(source_key="devpost", source_name="Devpost", new=12, status=ScanStatus.SUCCESS))
    assert _notes(db)[-1][:2] == (T.NEW_OPPORTUNITY, P.LOW) and _notes(db)[-1][3]
    with db.session() as s:
        repo = SourceRepository(s)
        src = repo.get_by_key("tubitak")
        for _ in range(3):
            repo.finish_scan(repo.start_scan(src), status=ScanStatus.FAILED, error="HTTP 503")
    failed = SimpleNamespace(source_key="tubitak", source_name="TÜBİTAK", new=0, status=ScanStatus.FAILED)
    nm._on_scan_finished(failed)
    nm._on_scan_finished(failed)
    errors = [n for n in _notes(db) if n[0] == T.SOURCE_ERROR]
    assert len(errors) == 1 and "TÜBİTAK" not in errors[0][2]


def test_snooze_reminds_later(db):
    clock = Clock(at(TODAY, 9, 5))
    nm = _manager(db, clock)
    with db.session() as s:
        _opp(s, deadline_days=0)
    nm.tick()
    with db.session() as s:
        nid = s.scalars(select(Notification.id)).one()
    assert nm.snooze(nid, hours=3)
    clock.t = at(TODAY, 12, 10)
    nm.tick()
    notes = _notes(db)
    assert len(notes) == 2 and notes[-1][0] == T.APPLICATION_FOLLOWUP and notes[-1][3]
    assert nm.unread_count() == 1
    nm.mark_read()
    assert nm.unread_count() == 0


def test_send_test(db):
    notifier = LogNotifier()
    assert _manager(db, Clock(at(TODAY, 12)), notifier).send_test()
    assert notifier.shown[0].title == "FırsatRadar AI test bildirimi"


# --------------------------------------------------------------------------- #
# Takvim ve otomatik başlatma
# --------------------------------------------------------------------------- #

def test_ics_format(tmp_path):
    ics = build_ics("opp-1", "Yapay Zekâ; Yarışması, 2027", date(2027, 1, 15), "https://ornek.org/ilan")
    assert ics.startswith("BEGIN:VCALENDAR\r\n") and ics.endswith("END:VCALENDAR\r\n")
    assert "DTSTART;VALUE=DATE:20270115" in ics and "DTEND;VALUE=DATE:20270116" in ics
    assert "Yarışması\\, 2027" in ics and "Zekâ\\;" in ics
    assert all(len(line.encode()) <= 75 for line in ics.split("\r\n"))
    path = write_ics(1, "Test İlanı", date(2027, 1, 15), None, directory=tmp_path)
    assert path.suffix == ".ics" and b"\r\n" in path.read_bytes()


class FakeWinreg:
    HKEY_CURRENT_USER, KEY_READ, REG_SZ = object(), 1, 1

    def __init__(self):
        self.values = {}

    class _Key:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def OpenKey(self, *a):  # noqa: N802
        return self._Key()

    def CreateKey(self, *a):  # noqa: N802
        return self._Key()

    def QueryValueEx(self, key, name):  # noqa: N802
        if name not in self.values:
            raise FileNotFoundError(name)
        return self.values[name], 1

    def SetValueEx(self, key, name, _r, _t, value):  # noqa: N802
        self.values[name] = value

    def DeleteValue(self, key, name):  # noqa: N802
        if name not in self.values:
            raise FileNotFoundError(name)
        del self.values[name]


def test_autostart_registry_roundtrip():
    reg = FakeWinreg()
    assert not autostart.is_enabled(reg)
    autostart.set_enabled(True, reg)
    assert autostart.is_enabled(reg) and "--minimized" in reg.values[autostart.VALUE_NAME]
    autostart.set_enabled(False, reg)
    autostart.set_enabled(False, reg)  # zaten kapalı: hata yok
    assert not autostart.is_enabled(reg)


def test_low_priority_suppressed_by_daily_limit_and_zero_values(db):
    nm = _manager(db, Clock(at(TODAY, 12)))
    with db.session() as s:
        SettingsRepository(s).set("notifications.daily_limit", 1)
        SettingsRepository(s).set("notifications.reminder_hour", 0)
    nm._on_scan_finished(SimpleNamespace(source_key="a", source_name="A", new=3, status=ScanStatus.SUCCESS))
    nm._on_scan_finished(SimpleNamespace(source_key="b", source_name="B", new=3, status=ScanStatus.SUCCESS))
    assert [n[4] for n in _notes(db)] == [None, "Günlük bildirim sınırı aşıldı"]
    with db.session() as s:
        cfg = nm.settings(s)
    assert cfg.reminder_hour == 0  # 0 (gece yarısı) varsayılana dönmez


def test_snooze_after_deadline_does_not_say_last_day(db):
    clock = Clock(at(TODAY, 9, 5))
    nm = _manager(db, clock)
    with db.session() as s:
        _opp(s, deadline_days=0)
    nm.tick()
    with db.session() as s:
        nid = s.scalars(select(Notification.id)).one()
    nm.snooze(nid, hours=48)
    clock.t = at(TODAY + timedelta(days=2), 10)
    nm.tick()
    with db.session() as s:
        last = s.scalars(select(Notification).order_by(Notification.id.desc())).first()
    assert "Son başvuru tarihi geçti" in last.body and last.title == "Hatırlatma"


def test_failed_delivery_can_be_recorded_later(db):
    from app.notifications.notification_manager import record_delivery_failure

    nm = _manager(db, Clock(at(TODAY, 12)))
    nm.send_test()
    with db.session() as s:
        nid = s.scalars(select(Notification.id)).one()
    record_delivery_failure(db, nid, OSError("tepsi yok"))
    with db.session() as s:
        n = s.get(Notification, nid)
        assert n.delivered_at is None and "tepsi yok" in n.delivery_error
