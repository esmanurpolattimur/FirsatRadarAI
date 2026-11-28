"""Toplayıcı testleri: gerçek kaynaklardan alınmış (küçültülmüş) yanıtlarla, ağsız."""

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.collectors.base_collector import BaseCollector, CollectResult
from app.collectors.event_sources.devpost import DevpostCollector
from app.collectors.generic_source import ManualLinkCollector
from app.collectors.http_client import AccessBlockedError, CollectorError, Response
from app.collectors.official_sources.teknofest import TeknofestCollector, map_status
from app.collectors.official_sources.tubitak import TubitakCollector, is_relevant
from app.collectors.source_manager import SourceManager
from app.core.event_bus import bus
from app.database.dto import OpportunityData
from app.database.models import (
    DateType, Opportunity, OpportunityCategory, OpportunityStatus, ParticipationMode, ScanRun, ScanStatus,
    VerificationStatus,
)
from app.database.repository import SourceRepository

FIX = Path(__file__).parent / "fixtures"


class FakeClient:
    """URL → yanıt eşlemesi. Eşleşmeyen URL için CollectorError."""

    def __init__(self, routes: dict[str, str], content_type: str = "text/html") -> None:
        self.routes = routes
        self.content_type = content_type
        self.calls: list[tuple[str, dict | None]] = []
        self.request_count = 0

    def get(self, url, params=None, *, accept=None):
        self.calls.append((url, params))
        self.request_count += 1
        key = url if not params or "page" not in params or params["page"] in (0, 1) else f"{url}#{params['page']}"
        if key not in self.routes:
            raise CollectorError(f"HTTP 404: {url}")
        body = self.routes[key]
        if isinstance(body, Exception):
            raise body
        ct = "application/json" if body.lstrip().startswith("{") else self.content_type
        return Response(url, 200, body, ct)


# --------------------------------------------------------------------------- #
# Devpost
# --------------------------------------------------------------------------- #

def test_devpost_parse_real_page():
    client = FakeClient({"https://devpost.com/api/hackathons": (FIX / "devpost_page1.json").read_text(encoding="utf-8")})
    col = DevpostCollector(client)
    col.max_pages = 1
    result = col.collect()
    assert len(result.items) == 9 and not result.errors
    first = result.items[0]
    assert first.title == "Kiroween 2026"
    assert first.category == OpportunityCategory.COMPETITION
    assert first.participation_mode == ParticipationMode.ONLINE
    assert first.support_amount == 100000 and first.support_currency == "USD"
    deadline = next(d for d in first.dates if d.date_type == DateType.APPLICATION_DEADLINE)
    start = next(d for d in first.dates if d.date_type == DateType.APPLICATION_START)
    assert (start.value, deadline.value) == (date(2026, 10, 30), date(2026, 12, 4))
    assert deadline.is_official and "Oct 30 - Dec 04, 2026" in deadline.evidence
    assert all(i.source_url.startswith("https://") for i in result.items)


def test_devpost_skips_invite_only_and_missing():
    assert DevpostCollector.parse({"title": "X", "url": "https://x.devpost.com", "invite_only": True}) is None
    assert DevpostCollector.parse({"title": "", "url": "https://x"}) is None


def test_devpost_stops_at_total_count():
    page = json.loads((FIX / "devpost_page1.json").read_text(encoding="utf-8"))
    page["meta"]["total_count"] = 9
    client = FakeClient({"https://devpost.com/api/hackathons": json.dumps(page)})
    DevpostCollector(client).collect()
    assert len(client.calls) == 1


# --------------------------------------------------------------------------- #
# TÜBİTAK
# --------------------------------------------------------------------------- #

def _tubitak_client():
    routes = {"https://tubitak.gov.tr/tr/duyuru": (FIX / "tubitak_list.html").read_text(encoding="utf-8")}
    return FakeClient(routes)


def test_tubitak_relevance_filter():
    assert is_relevant("2209-A Üniversite Öğrencileri Araştırma Projeleri Destekleme Programı Çağrısı Açıldı")
    assert not is_relevant("1707 - Sipariş Ar-Ge 2026 Yılı 2. Dönem Çağrı Sonuçları Açıklandı")
    assert not is_relevant("Başkanımız fuarı ziyaret etti")


def test_tubitak_detail_single_deadline():
    entry = {"title": "4004-Doğa Eğitimi ve Bilim Okulları Destekleme Programı’nın 20. Dönem Çağrısı Yayınlandı",
             "url": "https://tubitak.gov.tr/tr/duyuru/4004", "published": "2026-11-13", "summary": "Özet"}
    item = TubitakCollector(_tubitak_client()).build(entry, (FIX / "tubitak_detail_4004.html").read_text(encoding="utf-8"))
    assert item.category == OpportunityCategory.RESEARCH_GRANT
    dl = next(d for d in item.dates if d.date_type == DateType.APPLICATION_DEADLINE)
    assert dl.value == date(2026, 12, 14) and dl.is_official
    assert "tarihine kadar" in dl.evidence
    assert item.status == OpportunityStatus.OPEN and item.organization == "TÜBİTAK"


def test_tubitak_detail_multiple_deadlines_not_guessed():
    entry = {"title": "FutureFoodS 2026 Uluslararası Ortak Çağrısı Açıldı",
             "url": "https://tubitak.gov.tr/tr/duyuru/ff", "published": "2026-11-27", "summary": "Özet"}
    item = TubitakCollector(_tubitak_client()).build(entry, (FIX / "tubitak_detail_futurefoods.html").read_text(encoding="utf-8"))
    assert not any(d.date_type == DateType.APPLICATION_DEADLINE for d in item.dates)
    assert item.status == OpportunityStatus.ANNOUNCED
    assert "birden fazla son başvuru" in item.description and "13.01.2027" in item.description
    assert item.period == "2026"


def test_tubitak_collect_records_detail_errors():
    client = _tubitak_client()  # detay sayfaları yok → her biri hata
    col = TubitakCollector(client)
    col.pages = 1
    result = col.collect()
    assert result.items == [] and len(result.errors) >= 5
    assert all(url.startswith("https://tubitak.gov.tr/") for url, _ in client.calls)


def test_tubitak_empty_list_is_failure():
    col = TubitakCollector(FakeClient({"https://tubitak.gov.tr/tr/duyuru": "<html></html>"}))
    with pytest.raises(CollectorError):
        col.collect()


# --------------------------------------------------------------------------- #
# TEKNOFEST
# --------------------------------------------------------------------------- #

def test_teknofest_parse_real_list():
    client = FakeClient({"https://www.teknofest.org/tr/yarismalar/": (FIX / "teknofest_list.html").read_text(encoding="utf-8")})
    result = TeknofestCollector(client).collect()
    assert len(result.items) == 8 and not result.errors
    item = result.items[0]
    assert item.period == "2026" and item.status == OpportunityStatus.CLOSED
    assert item.dates == []  # sayfada tarih yok → uydurulmaz
    assert item.source_url.startswith("https://www.teknofest.org/tr/yarismalar/")


@pytest.mark.parametrize("label,status", [("Başvuru Tamamlandı", OpportunityStatus.CLOSED),
                                          ("Başvuru Devam Ediyor", OpportunityStatus.OPEN),
                                          ("Başvurular Yakında", OpportunityStatus.UPCOMING),
                                          ("", OpportunityStatus.UNKNOWN)])
def test_teknofest_status_labels(label, status):
    assert map_status(label) == status


# --------------------------------------------------------------------------- #
# Elle eklenen bağlantı
# --------------------------------------------------------------------------- #

PAGE = """<html><head><title>Sayfa</title><meta property="og:title" content="Örnek Datathon 2027">
<meta property="og:description" content="Veri bilimi yarışması."><meta property="og:site_name" content="Örnek Kulüp">
</head><body><main><p>Son başvuru tarihi: 15 Ocak 2027.</p></main></body></html>"""


def test_manual_link_unofficial():
    client = FakeClient({"https://kulup.example.org/datathon": PAGE})
    item = ManualLinkCollector(client, "https://kulup.example.org/datathon", {"tubitak.gov.tr"}).collect().items[0]
    assert item.title == "Örnek Datathon 2027" and item.subcategory == "Datathon"
    assert not item.is_official_source
    dl = item.dates[0]
    assert dl.value == date(2027, 1, 15) and not dl.is_official


def test_manual_link_official_host_and_bad_scheme():
    client = FakeClient({"https://www.tubitak.gov.tr/x": PAGE})
    item = ManualLinkCollector(client, "https://www.tubitak.gov.tr/x", {"www.tubitak.gov.tr"}).collect().items[0]
    assert item.is_official_source and item.dates[0].is_official
    with pytest.raises(CollectorError):
        ManualLinkCollector(client, "javascript:alert(1)").collect()


# --------------------------------------------------------------------------- #
# Kaynak yöneticisi
# --------------------------------------------------------------------------- #

class StubCollector(BaseCollector):
    key = "tubitak"
    items: list = []
    errors: list = []
    exc: Exception | None = None

    def collect(self):
        if self.exc:
            raise self.exc
        return CollectResult(items=[OpportunityData(**i) for i in self.items], errors=list(self.errors))


def _stub(items=(), errors=(), exc=None):
    return type("S", (StubCollector,), {"items": list(items), "errors": list(errors), "exc": exc})


ITEM = dict(title="2209-A Çağrısı", source_url="https://tubitak.gov.tr/tr/duyuru/2209", organization="TÜBİTAK",
            period="2026", is_official_source=True, status=OpportunityStatus.OPEN)


def _manager(db, collector):
    return SourceManager(db, FakeClient({}), {"tubitak": collector}, today=lambda: date(2026, 11, 28))


def test_source_manager_success_and_dedup(db):
    created = []
    handler = lambda opportunity_id: created.append(opportunity_id)  # noqa: E731
    bus.subscribe("opportunity.created", handler)
    try:
        sm = _manager(db, _stub([ITEM]))
        s1 = sm.run_source("tubitak")
        s2 = sm.run_source("tubitak")
    finally:
        bus.unsubscribe("opportunity.created", handler)
    assert (s1.status, s1.new, s2.new) == (ScanStatus.SUCCESS, 1, 0)
    assert len(created) == 1
    with db.session() as s:
        assert s.query(Opportunity).count() == 1
        runs = s.query(ScanRun).all()
        assert len(runs) == 2 and all(r.finished_at for r in runs)
        src = SourceRepository(s).get_by_key("tubitak")
        assert src.last_success_at is not None and src.consecutive_failures == 0
        assert s.query(Opportunity).one().verification == VerificationStatus.VERIFIED_OFFICIAL


def test_source_manager_failure_is_logged_on_source(db):
    sm = _manager(db, _stub(exc=AccessBlockedError("Kaynak erişimi engelledi (HTTP 403).")))
    for _ in range(3):
        summary = sm.run_source("tubitak")
    assert summary.status == ScanStatus.FAILED and "engelledi" in summary.message
    with db.session() as s:
        src = SourceRepository(s).get_by_key("tubitak")
        assert src.consecutive_failures == 3 and "403" in src.last_error
        assert src in SourceRepository(s).unhealthy()


def test_source_manager_partial_and_invalid_dates(db):
    from app.database.dto import DateEvidence

    bad = dict(ITEM, title="Uzak tarih", source_url="https://tubitak.gov.tr/x",
               dates=[DateEvidence(DateType.APPLICATION_DEADLINE, date(2035, 1, 1), True)])
    sm = _manager(db, _stub([ITEM, bad], errors=["bir detay sayfası açılamadı"]))
    summary = sm.run_source("tubitak")
    assert summary.status == ScanStatus.PARTIAL and summary.new == 2
    assert any("Mantıksız tarih" in e for e in summary.errors)
    with db.session() as s:
        o = s.query(Opportunity).filter_by(title="Uzak tarih").one()
        assert o.deadline is None


def test_source_manager_skips_inactive_and_unknown(db):
    sm = _manager(db, _stub([ITEM]))
    with db.session() as s:
        SourceRepository(s).get_by_key("tubitak").is_active = False
    assert sm.run_source("tubitak").status == ScanStatus.SKIPPED
    assert sm.run_source("tubitak", force=True).status == ScanStatus.SUCCESS
    assert sm.run_source("kosgeb").status == ScanStatus.SKIPPED  # adaptör yok


def test_run_due_survives_restart(db):
    """Zamanlama durumu veritabanındadır: yeni yönetici nesnesi aynı kararı verir."""
    sm = _manager(db, _stub([ITEM]))
    now = datetime.now(timezone.utc)
    assert [r.source_key for r in sm.run_due(now)] == ["tubitak"]
    assert sm.run_due(now) == []
    restarted = _manager(db, _stub([ITEM]))
    assert restarted.run_due(now + timedelta(hours=1)) == []
    assert [r.source_key for r in restarted.run_due(now + timedelta(hours=7))] == ["tubitak"]


def test_manual_link_via_manager(db):
    client = FakeClient({"https://kulup.example.org/datathon": PAGE})
    sm = SourceManager(db, client, {}, today=lambda: date(2026, 11, 28))
    summary = sm.add_manual_link("https://kulup.example.org/datathon")
    assert summary.status == ScanStatus.SUCCESS and summary.new == 1
    with db.session() as s:
        o = s.query(Opportunity).one()
        assert o.verification == VerificationStatus.SECONDARY_SOURCE
        assert o.deadline == date(2027, 1, 15)
