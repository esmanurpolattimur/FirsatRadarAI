"""Aşama 9 bağımsız kod incelemesinde bulunan hataların regresyon testleri."""

import os
from datetime import date, datetime, time, timedelta, timezone

import pytest
from sqlalchemy import select

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.ai.prediction import PredictionEngine, ProgramHistory, predict_program, start_preparation  # noqa: E402
from app.ai.program_key import program_key  # noqa: E402
from app.ai.requirements import analyze  # noqa: E402
from app.collectors.base_collector import BaseCollector, CollectResult  # noqa: E402
from app.collectors.official_sources.tubitak_archive import ArchiveResult, HistoryRecord  # noqa: E402
from app.collectors.source_manager import SourceManager  # noqa: E402
from app.core.event_bus import bus  # noqa: E402
from app.database.dto import DateEvidence, OpportunityData  # noqa: E402
from app.database.models import (  # noqa: E402
    ApplicationStatus as A, Confidence, DateType, OpportunityCategory as C, OpportunityStatus as S, ScanRun,
    ScanStatus, Task,
)
from app.database.repository import OpportunityRepository, SourceRepository  # noqa: E402
from app.processors.classifier import classify  # noqa: E402
from app.processors.date_extractor import classify_dates, find_dates  # noqa: E402

TODAY = date(2026, 11, 28)


# ---------------------------------------------------------------- tarih çıkarımı
@pytest.mark.parametrize("text,expected", [
    ("Apr 01 - May 15, 2027", [date(2027, 4, 1), date(2027, 5, 15)]),
    ("Feb 10 - Mar 20, 2027", [date(2027, 2, 10), date(2027, 3, 20)]),
    ("May 03 - 30, 2027", [date(2027, 5, 3), date(2027, 5, 30)]),
])
def test_english_march_may(text, expected):
    assert [d for d, _, _ in find_dates(text)] == expected


def test_non_application_dates_are_not_deadlines():
    kinds = {c.value: c.date_type for c in classify_dates(
        "Başvurular 1 Mart 2027 tarihinden itibaren alınacaktır. Desteklenen projeler en geç 31 Aralık 2027 "
        "tarihine kadar tamamlanmalıdır. Proje bitiş tarihi 31 Aralık 2028.")}
    assert kinds[date(2027, 12, 31)] != DateType.APPLICATION_DEADLINE
    assert kinds[date(2028, 12, 31)] != DateType.APPLICATION_DEADLINE
    kinds = {c.value: c.date_type for c in classify_dates(
        "Son başvuru tarihi 15 Mart 2027 olup sonuçlar 30 Nisan 2027 tarihinde açıklanacaktır.")}
    assert kinds[date(2027, 3, 15)] == DateType.APPLICATION_DEADLINE
    assert kinds[date(2027, 4, 30)] != DateType.APPLICATION_DEADLINE


# ---------------------------------------------------------------- sınıflandırma / şartlar / anahtar
@pytest.mark.parametrize("title,cat", [("International Scholarship Programme", C.SCHOLARSHIP),
                                       ("Internet of Things Summit", C.EVENT), ("Bursa Teknoloji Zirvesi", C.EVENT),
                                       ("ML Interns wanted", C.INTERNSHIP), ("Doktora Bursları", C.SCHOLARSHIP)])
def test_classifier_word_boundaries(title, cat):
    assert classify(title)[0] == cat


@pytest.mark.parametrize("text,grade", [("Lisans 2., 3. ve 4. sınıf öğrencileri başvurabilir", 2),
                                        ("en fazla 4. sınıf", None), ("3. ve 4. sınıflarında öğrenim gören", 3)])
def test_grade_lists(text, grade):
    assert analyze("X", text).grade_min == grade


def test_year_is_not_program_code():
    assert program_key("2026 Yılı Sanayi Ar-Ge Projeleri Çağrısı Açıldı") == \
        program_key("2027 Yılı Sanayi Ar-Ge Projeleri Çağrısı Açıldı") != "tubitak-2026"


# ---------------------------------------------------------------- tahmin
def _h(years, month=10, day=8):
    return ProgramHistory("tubitak-9999", "9999 Programı", [(y, date(y, month, day), "u") for y in years])


def test_missing_year_does_not_make_biennial():
    r = predict_program(_h([2023, 2024, 2026], 12, 10), TODAY)
    assert r.target_period == 2027 and not any("yılda bir" in n for n in r.notes)


def test_high_confidence_requires_regular_last_four():
    pts = [(2023, date(2023, 6, 20)), (2024, date(2024, 3, 1)), (2025, date(2025, 3, 2)), (2026, date(2026, 3, 3))]
    r = predict_program(ProgramHistory("k", "n", [(y, d, "u") for y, d in pts]), TODAY)
    assert r.confidence != Confidence.HIGH
    gap = ProgramHistory("k", "n", [(y, date(y, 3, 2), "u") for y in (2020, 2024, 2025, 2026)])
    assert predict_program(gap, TODAY).confidence != Confidence.HIGH


def test_archive_total_failure_is_failed(db, monkeypatch):
    import app.collectors.official_sources.tubitak_archive as arch

    monkeypatch.setattr(arch, "collect_archive", lambda *a, **k: ArchiveResult([], 0, None, ["Sayfa 0: HTTP 503"]))
    PredictionEngine(db).refresh_history(client=None)
    with db.session() as s:
        src = SourceRepository(s).get_by_key("tubitak_archive")
        assert src.last_success_at is None and src.consecutive_failures == 1


def test_started_preparation_survives_roll_forward(db):
    now = [datetime.combine(TODAY, time(12), timezone.utc)]
    pe = PredictionEngine(db, now=lambda: now[0])
    pe.store_history([HistoryRecord("tubitak-2205", f"2205 Lisans Burs {y} Çağrısı Açıldı", str(y), date(y, 1, 20),
                                    f"https://tubitak.gov.tr/{y}") for y in range(2023, 2027)])
    pe.predict_all()
    from app.database.models import Prediction
    with db.session() as s:
        pid = s.scalar(select(Prediction.id).where(Prediction.target_period == "2027"))
    n = start_preparation(db, pid)
    now[0] = datetime.combine(date(2027, 4, 15), time(12), timezone.utc)  # pencere duyurusuz geçti
    pe.predict_all()
    with db.session() as s:
        tasks = s.scalars(select(Task).where(Task.prediction_id.isnot(None))).all()
        assert len(tasks) == n
        assert s.get(Prediction, tasks[0].prediction_id).target_period == "2028"


# ---------------------------------------------------------------- tarama
class _Stub(BaseCollector):
    key = "devpost"
    items: list = []

    def collect(self):
        return CollectResult(items=[OpportunityData(**i) for i in self.items])


def test_date_based_opening_publishes_event(db):
    start = TODAY - timedelta(days=1)
    item = dict(title="Yakında Hackathon", source_url="https://devpost.com/x", organization="D", period="2026",
                category=C.COMPETITION, status=S.UPCOMING, is_official_source=True,
                dates=[DateEvidence(DateType.APPLICATION_START, start, True),
                       DateEvidence(DateType.APPLICATION_DEADLINE, TODAY + timedelta(days=20), True)])
    events = []
    handler = lambda **kw: events.append(kw)  # noqa: E731
    day = [start - timedelta(days=2)]  # ilk taramada başvurular henüz açılmamış
    sm = SourceManager(db, object(), {"devpost": type("S", (_Stub,), {"items": [item]})}, today=lambda: day[0])
    sm.run_source("devpost")
    day[0] = TODAY  # sonraki tarama: başlangıç tarihi geçti, kaynak hâlâ "yakında" diyor
    bus.subscribe("opportunity.updated", handler)
    try:
        sm.run_source("devpost")
    finally:
        bus.unsubscribe("opportunity.updated", handler)
    assert any(e.get("previous_status") == S.UPCOMING for e in events)


def test_store_failure_finishes_scan_run(db, monkeypatch):
    sm = SourceManager(db, object(), {"devpost": type("S", (_Stub,), {"items": [
        dict(title="Bir ilan", source_url="https://devpost.com/y")]})}, today=lambda: TODAY)
    monkeypatch.setattr(OpportunityRepository, "upsert", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("disk")))
    summary = sm.run_source("devpost")
    assert summary.status == ScanStatus.FAILED
    with db.session() as s:
        assert all(r.finished_at for r in s.scalars(select(ScanRun)))


def test_robots_rules_for_this_app_are_respected():
    from app.collectors.http_client import PoliteHttpClient

    class Resp:
        status_code, text, headers, encoding, apparent_encoding, url = 200, "User-agent: FirsatRadarAI\nDisallow: /", {}, "utf-8", "utf-8", ""

    class Sess:
        headers = {}

        def get(self, url, **kw):
            return Resp()

    assert not PoliteHttpClient(session=Sess(), sleep=lambda s: None).allowed("https://a.com/x")


# ---------------------------------------------------------------- başvuru ve arayüz
def test_reverting_submission_clears_confirmation(db):
    from app.applications.application_manager import ApplicationManager
    from app.database.repository import SubmissionNotConfirmedError

    with db.session() as s:
        oid = OpportunityRepository(s).upsert(OpportunityData(title="Program", source_url="https://a.org/p")).opportunity.id
    am = ApplicationManager(db, today=lambda: TODAY)
    aid = am.track(oid)
    am.set_status(aid, A.SUBMITTED, user_confirmed=True)
    am.set_status(aid, A.PREPARING)
    assert am.get(aid).submitted_at is None
    with pytest.raises(SubmissionNotConfirmedError):
        am.set_status(aid, A.ACCEPTED)


def test_plain_text_labels_keep_angle_brackets():
    from app.ui.app import create_qt_app
    from app.ui.components.widgets import Notice, TextLabel, esc

    create_qt_app(["t"])
    assert TextLabel("Sınıf<3 öğrenciler").text() == "Sınıf<3 öğrenciler"
    assert Notice("Teknofest <Yapay Zeka> Yarışması").textFormat().name == "PlainText"
    assert esc("yaş <25") == "yaş &lt;25"


def test_close_quits_when_tray_disabled(db, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from app.database.repository import SettingsRepository
    from app.ui.app import create_qt_app
    from app.ui.data import UIData
    from app.ui.main_window import MainWindow

    create_qt_app(["t"])
    quits = []
    monkeypatch.setattr(QApplication, "quit", lambda *a: quits.append(1))
    with db.session() as s:
        SettingsRepository(s).set("app.minimize_to_tray", False)
    win = MainWindow(UIData(db))
    win.tray = type("Tray", (), {"hide": lambda self: None})()
    win.close()
    assert quits


def test_background_refresh_keeps_unsaved_notes(db):
    from app.applications.application_manager import ApplicationManager
    from app.ui.app import create_qt_app
    from app.ui.data import UIData
    from app.ui.main_window import MainWindow

    create_qt_app(["t"])
    with db.session() as s:
        oid = OpportunityRepository(s).upsert(OpportunityData(title="Program", source_url="https://a.org/p")).opportunity.id
    aid = ApplicationManager(db).track(oid)
    win = MainWindow(UIData(db))
    win.open_application(aid)
    page = win.pages["applications"]
    page.notes.setPlainText("yarım kalan not")
    win._refresh_current()
    assert page.notes.toPlainText() == "yarım kalan not"
    win.close()
