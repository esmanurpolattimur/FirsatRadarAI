"""Geçmiş dönemlere dayalı çağrı tahmini (bölüm 7).

Yöntem
- Her programın geçmiş açılış tarihleri, ait oldukları dönemin (yıl) başına
  göre gün farkı olarak ifade edilir; tahmin = sonraki dönem + ortanca fark.
- Pencere genişliği geçmişteki yayılıma göre belirlenir (en az ±14, en çok ±45 gün).
- Güven (bölüm 7.2): az/yetersiz dönem → düşük; ≥3 benzer dönem (son 3 dönemde yayılım
  ≤ 30 gün) → orta; düzenli takvim (son 4 dönem ardışık ve yayılım ≤ 14 gün) + yakın
  tarihli resmî kayıt → yüksek.
  Tek dönemden asla yüksek güvenli tahmin yapılmaz.
- Tahmin yapılmayan durumlar: son kaydı eskimiş programlar (yapı değişmiş
  olabilir) ve aynı yıl içinde düzensiz birden çok açılışı olan programlar.
- Her tahmin "resmî başvuru tarihi değildir" uyarısıyla saklanır; gerçek tarih
  görüldüğünde hata (gün) kaydedilir ve doğruluk ölçülür.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from app.applications.task_manager import TEMPLATES
from app.core.event_bus import bus
from app.core.logger import get_logger
from app.database.connection import Database
from app.database.models import (
    Confidence, DateType, HistoricalEvent, OpportunityCategory as C, Prediction, ScanStatus, Source, TrustLevel,
    AccessMethod, utcnow,
)
from app.database.repository import SourceRepository
from app.processors.classifier import classify

log = get_logger("prediction")

ARCHIVE_SOURCE_KEY = "tubitak_archive"
DISCLAIMER = "Tahmin: Geçmiş dönemlere dayalıdır. Resmî başvuru tarihi değildir."
SAME_EVENT_DAYS = 20       # aynı dönemde bu kadar yakın iki duyuru aynı açılış sayılır
STALE_CYCLES = 2           # son kayıt bu kadar dönemden eskiyse tahmin yapılmaz
MIN_HALF_WIDTH, MAX_HALF_WIDTH = 14, 45
RECENT_YEARS = 3           # merkez, son 3 dönemin ortancası (geriye dönük testte en iyi sonuç)


@dataclass
class ProgramHistory:
    key: str
    name: str
    points: list[tuple[int, date, str]]   # (dönem yılı, açılış tarihi, kaynak)
    irregular: bool = False

    @property
    def years(self) -> list[int]:
        return sorted({y for y, _, _ in self.points})


@dataclass
class PredictionResult:
    key: str
    name: str
    target_period: int
    start: date
    end: date
    confidence: Confidence
    history_count: int
    sources: list[str]
    notes: list[str] = field(default_factory=list)


@dataclass
class Skip:
    key: str
    reason: str


def _offset(year: int, d: date) -> int:
    return (d - date(year, 1, 1)).days


def predict_program(h: ProgramHistory, today: date) -> PredictionResult | Skip:
    if h.irregular:
        return Skip(h.key, "Aynı yıl içinde düzensiz birden çok açılış var; dönemsel değil.")
    years = h.years
    if not years:
        return Skip(h.key, "Geçmiş kayıt yok.")
    gaps = [b - a for a, b in zip(years, years[1:])]
    # Yalnızca bütün aralar ≥2 yılsa çok yıllık döngü kabul edilir; tek bir eksik yıl (ör. arşivden
    # kaçan duyuru) yıllık programı "2 yılda bir" yapmamalıdır.
    cycle = min(gaps) if gaps and min(gaps) >= 2 else 1
    last = years[-1]
    if today.year - last > STALE_CYCLES * cycle:
        return Skip(h.key, f"Son kayıt {last} yılında; program yapısı değişmiş olabilir.")
    first_per_year = {}
    for y, d, src in sorted(h.points, key=lambda p: p[1]):
        first_per_year.setdefault(y, (d, src))
    offsets = [_offset(y, first_per_year[y][0]) for y in sorted(first_per_year)]
    recent_offsets = offsets[-RECENT_YEARS:]
    center_off = int(statistics.median(recent_offsets))
    spread = max(recent_offsets) - min(recent_offsets)
    half = min(MAX_HALF_WIDTH, max(MIN_HALF_WIDTH, spread // 2 + 10))
    notes = []
    target = last + cycle
    center = date(target, 1, 1) + timedelta(days=center_off)
    rolled = False
    while center + timedelta(days=half) < today:  # beklenen dönem geçmiş ve duyuru görülmemiş
        target += cycle
        center = date(target, 1, 1) + timedelta(days=center_off)
        rolled = True
    if rolled:
        notes.append("Beklenen dönemde duyuru görülmedi; bir sonraki dönem tahmin edildi.")
    n = len(first_per_year)
    recent = today.year - last <= cycle
    # Yüksek güven için son 4 dönem ardışık (döngüye göre) ve hepsinde yayılım ≤ 14 gün olmalı.
    last4_years = sorted(first_per_year)[-4:]
    last4 = offsets[-4:]
    regular4 = (len(last4_years) == 4 and all(b - a == cycle for a, b in zip(last4_years, last4_years[1:]))
                and max(last4) - min(last4) <= 14)
    # Eşikler geriye dönük testle seçildi (bkz. docs/ILERLEME.md, Aşama 8): güven arttıkça ölçülen
    # isabet de artmalıdır. Gerçek isabet oranları arayüzde ayrıca gösterilir.
    if regular4 and recent and not rolled:
        conf = Confidence.HIGH
    elif n >= 3 and spread <= 30 and not rolled:
        conf = Confidence.MEDIUM
    else:
        conf = Confidence.LOW
    if n == 1:
        notes.append("Yalnızca bir geçmiş dönem var; tahmin zayıftır.")
    if spread > 30:
        notes.append(f"Geçmiş açılış tarihleri arasında {spread} güne varan fark var.")
    if cycle > 1:
        notes.append(f"Program yaklaşık {cycle} yılda bir açılıyor.")
    return PredictionResult(h.key, h.name, target, center - timedelta(days=half), center + timedelta(days=half),
                            conf, n, [src for _, (_, src) in sorted(first_per_year.items())], notes)


def backtest(histories: list[ProgramHistory]) -> list[dict]:
    """Her programın son dönemini, önceki dönemlerinden tahmin edip gerçekle karşılaştırır."""
    rows = []
    for h in histories:
        first = {}
        for y, d, src in sorted(h.points, key=lambda p: p[1]):
            first.setdefault(y, (d, src))
        years = sorted(first)
        if h.irregular or len(years) < 3:
            continue
        actual_year = years[-1]
        actual = first[actual_year][0]
        past = ProgramHistory(h.key, h.name, [(y, d, s) for y, (d, s) in first.items() if y < actual_year])
        res = predict_program(past, date(actual_year, 1, 1) - timedelta(days=60))
        if isinstance(res, Skip) or res.target_period != actual_year:
            continue
        center = res.start + (res.end - res.start) / 2
        rows.append(dict(key=h.key, name=h.name, year=actual_year, predicted_start=res.start,
                         predicted_end=res.end, actual=actual, error_days=(actual - center).days,
                         within=res.start <= actual <= res.end, confidence=res.confidence))
    return rows


def preparation_tasks(name: str) -> list[str]:
    cat, _ = classify(name)
    if cat == C.OTHER:
        cat = C.RESEARCH_GRANT
    return [t for t, _ in TEMPLATES.get(cat, TEMPLATES[C.RESEARCH_GRANT]) if "gönder" not in t.lower()][:5]


# --------------------------------------------------------------------------- #


class PredictionEngine:
    def __init__(self, db: Database, now=None) -> None:
        self.db = db
        self._now = now

    def now(self) -> datetime:
        return self._now() if self._now else datetime.now(timezone.utc)

    # ---------------- geçmiş ----------------
    def _archive_source(self, s) -> Source:
        src = SourceRepository(s).get_by_key(ARCHIVE_SOURCE_KEY)
        if src is None:
            src = Source(key=ARCHIVE_SOURCE_KEY, name="TÜBİTAK duyuru arşivi (geçmiş dönemler)",
                         url="https://tubitak.gov.tr/tr/duyuru", purpose="Geçmiş çağrı açılış tarihleri (tahmin için)",
                         access_method=AccessMethod.OFFICIAL_PAGE, trust_level=TrustLevel.OFFICIAL, is_active=True,
                         integration_verified=True, scan_interval_hours=24 * 7)
            s.add(src)
            s.flush()
        return src

    def refresh_history(self, client, years_back: int = 7, max_pages: int = 200) -> dict:
        """Arşivi tarar ve `historical_events`'i günceller. İlk çalıştırmada tam, sonra artımlı."""
        from app.collectors.official_sources.tubitak_archive import collect_archive

        with self.db.session() as s:
            run_id = SourceRepository(s).start_scan(self._archive_source(s)).id
            known = set(s.scalars(select(HistoricalEvent.source_url)))
        since = date(self.now().year - years_back, 1, 1)
        try:
            result = collect_archive(client, since=since, max_pages=max_pages, known_urls=known)
        except Exception as e:  # noqa: BLE001
            self._finish(run_id, ScanStatus.FAILED, error=str(e))
            raise
        added = self.store_history(result.records)
        if result.errors and result.pages == 0:
            status = ScanStatus.FAILED  # hiç sayfa okunamadı: başarı sayılmaz, yeniden denenir
        else:
            status = ScanStatus.PARTIAL if result.errors else ScanStatus.SUCCESS
        self._finish(run_id, status, found=len(result.records), new=added,
                     error="\n".join(result.errors) if result.errors else None)
        return dict(pages=result.pages, records=len(result.records), added=added, oldest=result.oldest,
                    errors=result.errors)

    def _finish(self, run_id, status, found=0, new=0, error=None) -> None:
        from app.database.models import ScanRun

        with self.db.session() as s:
            SourceRepository(s).finish_scan(s.get(ScanRun, run_id), status=status, found=found, new=new, error=error)

    def store_history(self, records) -> int:
        """Kayıtları ekler. Aynı programın aynı dönemindeki 20 günden yakın duyurular tek açılış sayılır;
        daha uzak ikinci bir açılış "düzensiz" işareti için `YYYY.2` dönemiyle saklanır."""
        added = 0
        with self.db.session() as s:
            for r in sorted(records, key=lambda r: r.application_start):
                existing = list(s.scalars(select(HistoricalEvent).where(
                    HistoricalEvent.program_key == r.program_key, HistoricalEvent.period.like(f"{r.period}%"))))
                if any(e.source_url == r.source_url for e in existing):
                    continue
                if any(abs((e.application_start - r.application_start).days) <= SAME_EVENT_DAYS
                       for e in existing if e.application_start):
                    continue
                period = r.period if not existing else f"{r.period}.{len(existing) + 1}"
                s.add(HistoricalEvent(program_key=r.program_key, program_name=r.program_name, period=period,
                                      application_start=r.application_start, source_url=r.source_url))
                added += 1
        return added

    def histories(self) -> list[ProgramHistory]:
        with self.db.session() as s:
            rows = list(s.scalars(select(HistoricalEvent).where(HistoricalEvent.application_start.isnot(None))))
        by_key: dict[str, ProgramHistory] = {}
        for e in sorted(rows, key=lambda e: e.application_start):
            h = by_key.setdefault(e.program_key, ProgramHistory(e.program_key, e.program_name, []))
            h.name = e.program_name  # en güncel başlık
            if "." in e.period:
                h.irregular = True
            h.points.append((int(e.period[:4]), e.application_start, e.source_url or ""))
        return list(by_key.values())

    # ---------------- tahmin ----------------
    def predict_all(self) -> dict:
        from zoneinfo import ZoneInfo

        today = self.now().astimezone(ZoneInfo("Europe/Istanbul")).date()
        made, skipped, resolved = 0, 0, 0
        histories = self.histories()
        with self.db.session() as s:
            # Gerçekleşen tahminleri kapat (doğruluk ölçümü)
            for p in s.scalars(select(Prediction).where(Prediction.actual_date.is_(None))):
                ev = s.scalar(select(HistoricalEvent).where(HistoricalEvent.program_key == p.program_key,
                                                            HistoricalEvent.period == p.target_period))
                if ev is not None and ev.application_start:
                    center = p.predicted_start + (p.predicted_end - p.predicted_start) / 2
                    p.actual_date = ev.application_start
                    p.error_days = (ev.application_start - center).days
                    resolved += 1
            active_keys = set()
            for h in histories:
                res = predict_program(h, today)
                if isinstance(res, Skip):
                    skipped += 1
                    continue
                active_keys.add((res.key, str(res.target_period)))
                p = s.scalar(select(Prediction).where(Prediction.program_key == res.key,
                                                      Prediction.target_period == str(res.target_period)))
                if p is None:
                    p = Prediction(program_key=res.key, target_period=str(res.target_period))
                    s.add(p)
                elif p.actual_date is not None:
                    continue
                p.program_name = res.name
                p.predicted_start, p.predicted_end = res.start, res.end
                p.date_type = DateType.APPLICATION_START
                p.confidence = res.confidence
                p.history_count = res.history_count
                p.history_sources = res.sources
                p.preparation_tasks = preparation_tasks(res.name)
                p.disclaimer = DISCLAIMER + (" " + " ".join(res.notes) if res.notes else "")
                p.last_verified_at = utcnow()
                made += 1
            # Artık tahmin üretilemeyen (eskimiş/düzensiz/ileri kaydırılmış) açık tahminleri kaldır.
            # Kullanıcının hazırlığına başladığı tahminlerin görevleri yeni tahmine taşınır; yeni tahmin
            # yoksa tahmin silinmez (görevler kaybolmasın).
            from app.database.models import Task

            for p in s.scalars(select(Prediction).where(Prediction.actual_date.is_(None))):
                if (p.program_key, p.target_period) in active_keys:
                    continue
                tasks = list(s.scalars(select(Task).where(Task.prediction_id == p.id)))
                if tasks:
                    successor = s.scalar(select(Prediction).where(
                        Prediction.program_key == p.program_key, Prediction.actual_date.is_(None),
                        Prediction.id != p.id).order_by(Prediction.predicted_start))
                    if successor is None:
                        continue
                    for t in tasks:
                        t.prediction_id = successor.id
                    s.flush()
                s.delete(p)
        bus.publish("predictions.updated")
        log.info("Tahmin: %d üretildi, %d atlandı, %d gerçekleşti.", made, skipped, resolved)
        return dict(made=made, skipped=skipped, resolved=resolved)

    def accuracy(self) -> dict:
        """Geriye dönük test + gerçekleşen tahminlerin hataları."""
        rows = backtest(self.histories())
        with self.db.session() as s:
            live = [abs(p.error_days) for p in s.scalars(select(Prediction).where(Prediction.error_days.isnot(None)))]
        errs = [abs(r["error_days"]) for r in rows]
        return dict(
            backtest_count=len(rows),
            backtest_mae=round(statistics.mean(errs), 1) if errs else None,
            backtest_within=round(100 * sum(r["within"] for r in rows) / len(rows)) if rows else None,
            by_confidence={c.value: (len(sub), round(100 * sum(r["within"] for r in sub) / len(sub)))
                           for c in Confidence if (sub := [r for r in rows if r["confidence"] == c])},
            live_count=len(live), live_mae=round(statistics.mean(live), 1) if live else None,
            rows=rows,
        )


# --------------------------------------------------------------------------- #
# Kişisel uygunluk ve listeleme
# --------------------------------------------------------------------------- #


@dataclass
class PredictionView:
    id: int
    program_key: str
    program_name: str
    target_period: str
    start: date
    end: date
    confidence: Confidence
    history_count: int
    sources: list[str]
    disclaimer: str
    tasks: list[str]
    relevance: float
    blockers: list[str]
    reasons: list[str]
    started_tasks: list[tuple[int, str, bool]]  # (görev id, başlık, tamamlandı)
    last_verified_at: datetime | None


def _relevance_map(s, profile, predictions) -> dict[int, tuple[float, list[str], list[str]]]:
    """Tahmin → (puan, engeller, gerekçeler). Programın veritabanındaki en son ilanı puanlandıysa o
    kullanılır; yoksa program adı üzerinden puanlanır (açıklama olmadığı için daha kaba)."""
    from app.ai.program_key import program_key as key_of
    from app.ai.requirements import analyze
    from app.ai.scorer import OpportunityView, score
    from app.database.models import Opportunity, OpportunityStatus, ParticipationMode
    from sqlalchemy.orm import selectinload

    latest: dict[str, Opportunity] = {}
    for o in s.scalars(select(Opportunity).where(Opportunity.organization == "TÜBİTAK")
                       .options(selectinload(Opportunity.matches))):
        k = key_of(o.title, "TÜBİTAK")
        if k and (k not in latest or o.first_seen_at > latest[k].first_seen_at):
            latest[k] = o
    out = {}
    today = date.today()
    for p in predictions:
        o = latest.get(p.program_key)
        m = next((m for m in o.matches if m.project_id is None), None) if o else None
        if m is not None:
            out[p.id] = (m.score, list(m.hard_blockers or []), list(m.reasons or [])[:3])
            continue
        if profile is None:
            out[p.id] = (0.0, [], [])
            continue
        cat, sub = classify(p.program_name)
        view = OpportunityView(id=-p.id, title=p.program_name, description=None, organization="TÜBİTAK",
                               category=cat if cat != C.OTHER else C.RESEARCH_GRANT, subcategory=sub,
                               status=OpportunityStatus.UPCOMING, deadline=None,
                               participation=ParticipationMode.UNKNOWN, city=None, country="Türkiye",
                               accepts_students=None, requires_company=None)
        r = score(profile, view, analyze(p.program_name, None), today)
        out[p.id] = (r.total, r.blockers, r.reasons[:3])
    return out


def list_predictions(db: Database, *, horizon_days: int = 400, relevant_only: bool = True,
                     min_relevance: float = 50, confidences: set[Confidence] | None = None,
                     today: date | None = None) -> list[PredictionView]:
    from app.ai.matcher import build_profile
    from app.database.models import Task

    today = today or date.today()
    with db.session() as s:
        preds = list(s.scalars(select(Prediction).where(
            Prediction.actual_date.is_(None), Prediction.predicted_end >= today,
            Prediction.predicted_start <= today + timedelta(days=horizon_days))))
        rel = _relevance_map(s, build_profile(s), preds)
        tasks: dict[int, list] = {}
        for t in s.scalars(select(Task).where(Task.prediction_id.in_([p.id for p in preds]))
                           .order_by(Task.position)):
            tasks.setdefault(t.prediction_id, []).append((t.id, t.title, t.is_done))
        views = []
        for p in preds:
            score_, blockers, reasons = rel.get(p.id, (0.0, [], []))
            if relevant_only and (blockers or score_ < min_relevance) and p.id not in tasks:
                continue
            if confidences and p.confidence not in confidences:
                continue
            views.append(PredictionView(
                p.id, p.program_key, p.program_name, p.target_period, p.predicted_start, p.predicted_end,
                p.confidence, p.history_count, list(p.history_sources or []), p.disclaimer,
                list(p.preparation_tasks or []), score_, blockers, reasons, tasks.get(p.id, []),
                p.last_verified_at))
    order = {Confidence.HIGH: 0, Confidence.MEDIUM: 1, Confidence.LOW: 2}
    views.sort(key=lambda v: (v.start, order[v.confidence]))
    return views


def start_preparation(db: Database, prediction_id: int) -> int:
    """Tahminin hazırlık görevlerini görev listesine ekler (tahmine bağlı görevler)."""
    from app.database.models import Task

    with db.session() as s:
        p = s.get(Prediction, prediction_id)
        existing = s.scalar(select(Task.id).where(Task.prediction_id == prediction_id).limit(1))
        if p is None or existing is not None:
            return 0
        for i, title in enumerate(p.preparation_tasks or []):
            s.add(Task(prediction_id=p.id, title=title, position=i))
        n = len(p.preparation_tasks or [])
    bus.publish("predictions.updated")
    return n
