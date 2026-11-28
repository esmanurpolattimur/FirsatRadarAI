from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app.ai.prediction import (
    DISCLAIMER, PredictionEngine, ProgramHistory, Skip, backtest, list_predictions, predict_program,
    start_preparation,
)
from app.ai.program_key import is_opening_announcement, program_key
from app.collectors.http_client import Response
from app.collectors.official_sources.tubitak import parse_list
from app.collectors.official_sources.tubitak_archive import HistoryRecord, collect_archive, records_from_entries
from app.database.models import Confidence, HistoricalEvent, Notification, NotificationType, Prediction, Task
from app.notifications.notification_manager import NotificationManager
from app.notifications.windows_toast import LogNotifier

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 11, 28)


@pytest.mark.parametrize("title,key", [
    ("2209-A Üniversite Öğrencileri Araştırma Projeleri Destekleme Programı 2025 Yılı Çağrısı Açıldı", "tubitak-2209-a"),
    ("2211-Yurt İçi Doktora Burs Programları 2026 Yılı 2. Dönem Çağrıları Başvuruya Açıldı", "tubitak-2211-donem2"),
    ("BİDEB 2210-Yurt İçi Yüksek Lisans Burs Programları 2022 Yılı 2. Dönem", "tubitak-2210-donem2"),
    ("2214/A Yurt Dışı Doktora Sırası Araştırma Burs Programı", "tubitak-2214-a"),
    ("4004-Doğa Eğitimi ve Bilim Okulları Destekleme Programı’nın 20. Dönem Çağrısı Yayınlandı", "tubitak-4004"),
])
def test_program_key(title, key):
    assert program_key(title, "TÜBİTAK") == key


def test_program_key_without_code_drops_year():
    a = program_key("Eureka Globalstars Japonya 2026 Çağrısı Açıldı", "TÜBİTAK")
    b = program_key("Eureka Globalstars Japonya 2025 Yılı Çağrısı Açıldı", "TÜBİTAK")
    assert a == b and "2026" not in a


def test_opening_filter():
    assert is_opening_announcement("2205-Lisans Burs Programı 2026 Yılı 2. Dönem Çağrısı Açıldı")
    assert not is_opening_announcement("1707 - Sipariş Ar-Ge 2026 Yılı 2. Dönem Çağrı Sonuçları Açıklandı")
    assert not is_opening_announcement("TÜBİTAK Bilim Söyleşileri 2026 Yılı Başvurularının Süresi Uzatıldı")


def test_records_from_real_list_page():
    recs = records_from_entries(parse_list((FIX / "tubitak_list.html").read_text(encoding="utf-8")))
    assert recs and all(r.source_url.startswith("https://tubitak.gov.tr/") for r in recs)
    assert not any("Sonu" in r.program_name for r in recs)
    star = next(r for r in recs if r.program_key.startswith("tubitak-2247-c"))
    assert star.period == "2026"


# --------------------------------------------------------------------------- #
# Tahmin kuralları
# --------------------------------------------------------------------------- #

def _h(points, irregular=False, key="tubitak-9999"):
    return ProgramHistory(key, "9999 Program", [(y, d, f"https://tubitak.gov.tr/{y}") for y, d in points], irregular)


def test_single_period_never_high():
    r = predict_program(_h([(2026, date(2026, 3, 10))]), TODAY)
    assert r.confidence == Confidence.LOW and r.target_period == 2027
    assert r.start <= date(2027, 3, 10) <= r.end
    assert any("bir geçmiş dönem" in n for n in r.notes)


def test_regular_program_high_confidence():
    pts = [(y, date(y, 10, 8 + (y % 3))) for y in range(2022, 2027)]
    r = predict_program(_h(pts), TODAY)
    assert r.confidence == Confidence.HIGH and r.history_count == 5
    assert r.start <= date(2027, 10, 9) <= r.end and (r.end - r.start).days <= 60


def test_medium_needs_three_similar_periods():
    two = predict_program(_h([(2025, date(2025, 10, 14)), (2026, date(2026, 10, 9))]), TODAY)
    three = predict_program(_h([(2024, date(2024, 10, 1)), (2025, date(2025, 10, 14)), (2026, date(2026, 10, 9))]), TODAY)
    assert two.confidence == Confidence.LOW and three.confidence == Confidence.MEDIUM


def test_stale_and_irregular_skipped():
    stale = [(y, date(y, 10, 2)) for y in (2018, 2019, 2020)]  # yıllık program, 2020'den beri duyuru yok
    assert isinstance(predict_program(_h(stale), TODAY), Skip)
    assert isinstance(predict_program(_h([(2026, date(2026, 3, 1))], irregular=True), TODAY), Skip)


def test_missed_window_rolls_forward_with_low_confidence():
    pts = [(y, date(y, 6, 20)) for y in (2023, 2024, 2025)]  # 2026 Haziran'da duyuru görülmedi
    r = predict_program(_h(pts), TODAY)
    assert r.target_period == 2027 and r.confidence == Confidence.LOW
    assert any("görülmedi" in n for n in r.notes)


def test_two_year_cycle():
    pts = [(y, date(y, 5, 1)) for y in (2020, 2022, 2024, 2026)]
    r = predict_program(_h(pts), TODAY)
    assert r.target_period == 2028 and any("2 yılda bir" in n for n in r.notes)


def test_backtest_measures_error():
    pts = [(y, date(y, 10, 10)) for y in (2023, 2024, 2025)] + [(2026, date(2026, 11, 20))]
    rows = backtest([_h(pts)])
    assert len(rows) == 1 and rows[0]["year"] == 2026 and rows[0]["error_days"] > 30 and not rows[0]["within"]


# --------------------------------------------------------------------------- #
# Motor ve veritabanı
# --------------------------------------------------------------------------- #

def _rec(key, year, d, name=None):
    return HistoryRecord(key, name or f"{key} {year} Yılı Çağrısı Açıldı", str(year), d,
                         f"https://tubitak.gov.tr/tr/duyuru/{key}-{year}-{d.isoformat()}")


def _engine(db):
    return PredictionEngine(db, now=lambda: datetime.combine(TODAY, time(12), timezone.utc))


def test_store_history_dedup_and_irregular(db):
    pe = _engine(db)
    recs = [_rec("tubitak-1007", 2026, date(2026, 3, 1)), _rec("tubitak-1007", 2026, date(2026, 3, 10)),
            _rec("tubitak-1007", 2026, date(2026, 9, 1))]
    assert pe.store_history(recs) == 2  # 10 gün arayla iki duyuru = tek açılış
    assert pe.store_history(recs) == 0
    h = next(x for x in pe.histories() if x.key == "tubitak-1007")
    assert h.irregular


def test_predict_all_resolve_and_accuracy(db):
    pe = _engine(db)
    name = "2205-Lisans Burs Programı {y} Yılı 2. Dönem Çağrısı Açıldı"
    pe.store_history([_rec("tubitak-2205-donem2", y, date(y, 12, 10), name.format(y=y)) for y in range(2022, 2026)])
    pe.predict_all()
    with db.session() as s:
        p = s.scalar(select(Prediction).where(Prediction.program_key == "tubitak-2205-donem2"))
        assert p.target_period == "2026" and p.disclaimer.startswith(DISCLAIMER)
        assert p.preparation_tasks and p.history_count == 4
    pe.store_history([_rec("tubitak-2205-donem2", 2026, date(2026, 12, 9), name.format(y=2026))])
    res = pe.predict_all()
    assert res["resolved"] == 1
    with db.session() as s:
        old = s.scalar(select(Prediction).where(Prediction.target_period == "2026"))
        new = s.scalar(select(Prediction).where(Prediction.target_period == "2027"))
        assert old.actual_date == date(2026, 12, 9) and abs(old.error_days) <= 3 and new is not None
    acc = pe.accuracy()
    assert acc["live_count"] == 1 and acc["backtest_count"] == 1


def test_relevance_filter_and_preparation(db):
    pe = _engine(db)
    lisans = "2205-Lisans Burs Programı {y} Yılı Yapay Zeka Öğrencileri Çağrısı Açıldı"
    doktora = "2211-Yurt İçi Doktora Burs Programları {y} Yılı Çağrısı Açıldı"
    recs = [_rec("tubitak-2205", y, date(y, 1, 20), lisans.format(y=y)) for y in (2024, 2025, 2026)]
    recs += [_rec("tubitak-2211", y, date(y, 1, 20), doktora.format(y=y)) for y in (2024, 2025, 2026)]
    pe.store_history(recs)
    pe.predict_all()
    shown = list_predictions(db, today=TODAY, min_relevance=0)
    assert [v.program_key for v in shown] == ["tubitak-2205"]
    everything = list_predictions(db, today=TODAY, relevant_only=False)
    assert {v.program_key for v in everything} == {"tubitak-2205", "tubitak-2211"}
    assert next(v for v in everything if v.program_key == "tubitak-2211").blockers
    assert start_preparation(db, shown[0].id) == len(shown[0].tasks)
    assert start_preparation(db, shown[0].id) == 0
    with db.session() as s:
        assert s.scalars(select(Task).where(Task.prediction_id == shown[0].id)).all()


def test_preparation_notification_once(db):
    pe = _engine(db)
    title = "2205-Lisans Burs Programı {y} Yılı Yapay Zeka Öğrencileri Çağrısı Açıldı"
    pe.store_history([_rec("tubitak-2205", y, date(y, 1, 5), title.format(y=y)) for y in (2023, 2024, 2025, 2026)])
    pe.predict_all()
    now = datetime.combine(TODAY, time(10), ZoneInfo("Europe/Istanbul"))
    nm = NotificationManager(db, LogNotifier(), now=lambda: now)
    with db.session() as s:
        from app.database.repository import SettingsRepository
        SettingsRepository(s).set("notifications.min_match_score", 0)
    nm.tick()
    nm.tick()
    with db.session() as s:
        notes = s.scalars(select(Notification).where(
            Notification.notification_type == NotificationType.PREPARATION)).all()
        assert len(notes) == 1 and notes[0].title == "HAZIRLIK ZAMANI"
        assert "Henüz yeni dönem resmî olarak açıklanmadı." in notes[0].body
        assert "Resmî başvuru tarihi değildir." in notes[0].body


def test_archive_collection_stops_incrementally():
    page0 = (FIX / "tubitak_list.html").read_text(encoding="utf-8")

    class Client:
        def __init__(self):
            self.pages = []

        def get(self, url, params=None, **_):
            self.pages.append((params or {}).get("page", 0))
            return Response(url, 200, page0 if len(self.pages) < 3 else "<html></html>", "text/html")

    c = Client()
    full = collect_archive(c, since=date(2000, 1, 1))
    assert full.records and full.pages == 3
    c2 = Client()
    inc = collect_archive(c2, since=date(2000, 1, 1), known_urls={r.source_url for r in full.records})
    assert inc.records == [] and c2.pages == [0]
