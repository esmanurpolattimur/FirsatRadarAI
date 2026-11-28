"""Kaynak taramalarını yürütür: adaptörü çalıştırır, işlem hattından geçirir,
veritabanına yazar, tarama geçmişini ve kaynak sağlığını günceller."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Callable
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.collectors.base_collector import BaseCollector, CollectResult
from app.collectors.generic_source import ManualLinkCollector
from app.collectors.http_client import CollectorError, PoliteHttpClient
from app.collectors.registry import COLLECTORS
from app.core.event_bus import bus
from app.core.logger import get_logger
from app.database.connection import Database
from app.database.models import AccessMethod, ScanStatus, Source, TrustLevel
from app.database.repository import OpportunityRepository, SettingsRepository, SourceRepository
from app.processors.validator import validate

log = get_logger("collector")

MANUAL_SOURCE_KEY = "manual"


@dataclass
class ScanSummary:
    source_key: str
    source_name: str
    status: ScanStatus
    found: int = 0
    new: int = 0
    updated: int = 0
    errors: list[str] = field(default_factory=list)
    new_ids: list[int] = field(default_factory=list)

    @property
    def message(self) -> str:
        if self.status == ScanStatus.FAILED:
            return f"{self.source_name}: tarama başarısız — {self.errors[0] if self.errors else 'bilinmeyen hata'}"
        if self.status == ScanStatus.SKIPPED:
            return f"{self.source_name}: atlandı — {self.errors[0] if self.errors else ''}"
        text = f"{self.source_name}: {self.found} ilan, {self.new} yeni, {self.updated} güncellendi"
        if self.errors:
            text += f" ({len(self.errors)} uyarı)"
        return text


class SourceManager:
    def __init__(self, db: Database, client: PoliteHttpClient | None = None,
                 collectors: dict[str, type[BaseCollector]] | None = None,
                 today: Callable[[], date] | None = None) -> None:
        self.db = db
        self.collectors = collectors if collectors is not None else COLLECTORS
        if client is None:
            with db.session() as s:
                rpm = int(SettingsRepository(s).get("scan.max_requests_per_minute") or 20)
            client = PoliteHttpClient(requests_per_minute=rpm)
        self.client = client
        self._today = today
        self._lock = threading.Lock()  # aynı anda tek tarama

    def today(self) -> date:
        if self._today:
            return self._today()
        with self.db.session() as s:
            tz = SettingsRepository(s).get("timezone") or "Europe/Istanbul"
        return datetime.now(ZoneInfo(tz)).date()

    # ------------------------------------------------------------------ #
    def sync_verification_flags(self) -> None:
        """Adaptörü olan kaynakları doğrulanmış, olmayanları bekliyor olarak işaretler."""
        with self.db.session() as s:
            for src in SourceRepository(s).list():
                if src.key in (MANUAL_SOURCE_KEY, "tubitak_archive"):
                    continue
                src.integration_verified = src.key in self.collectors

    def has_collector(self, key: str) -> bool:
        return key in self.collectors

    def run_source(self, key: str, *, force: bool = False) -> ScanSummary:
        with self.db.session() as s:
            src = SourceRepository(s).get_by_key(key)
            if src is None:
                raise KeyError(key)
            name, active = src.name, src.is_active
        if key not in self.collectors:
            return ScanSummary(key, name, ScanStatus.SKIPPED, errors=["Bu kaynak için adaptör henüz yazılmadı."])
        if not active and not force:
            return ScanSummary(key, name, ScanStatus.SKIPPED, errors=["Kaynak pasif."])
        collector = self.collectors[key](self.client)
        return self._run(key, name, collector)

    def run_due(self, now: datetime | None = None) -> list[ScanSummary]:
        now = now or datetime.now(timezone.utc)
        with self.db.session() as s:
            due = [x.key for x in SourceRepository(s).due_for_scan(now) if x.key in self.collectors]
        return [self.run_source(k) for k in due]

    def run_all(self) -> list[ScanSummary]:
        with self.db.session() as s:
            keys = [x.key for x in SourceRepository(s).list(active_only=True) if x.key in self.collectors]
        return [self.run_source(k) for k in keys]

    def add_manual_link(self, url: str) -> ScanSummary:
        with self.db.session() as s:
            src = self._manual_source(s)
            name = src.name
            official_hosts = {x.url.split("/")[2].lower() for x in SourceRepository(s).list()
                              if x.trust_level == TrustLevel.OFFICIAL and x.url.count("/") >= 2}
        return self._run(MANUAL_SOURCE_KEY, name, ManualLinkCollector(self.client, url, official_hosts))

    @staticmethod
    def _manual_source(s) -> Source:
        src = s.scalar(select(Source).where(Source.key == MANUAL_SOURCE_KEY))
        if src is None:
            src = Source(key=MANUAL_SOURCE_KEY, name="Elle eklenen bağlantılar", url="https://manual.invalid/",
                         purpose="Kullanıcının eklediği ilan bağlantıları", access_method=AccessMethod.MANUAL,
                         trust_level=TrustLevel.UNKNOWN, is_active=True, integration_verified=True,
                         scan_interval_hours=24 * 365)
            s.add(src)
            s.flush()
        return src

    # ------------------------------------------------------------------ #
    def _run(self, key: str, name: str, collector: BaseCollector) -> ScanSummary:
        if not self._lock.acquire(blocking=False):
            return ScanSummary(key, name, ScanStatus.SKIPPED, errors=["Başka bir tarama sürüyor."])
        try:
            with self.db.session() as s:
                src = SourceRepository(s).get_by_key(key)
                run_id = SourceRepository(s).start_scan(src).id
            log.info("Tarama başladı: %s", name)
            try:
                result: CollectResult = collector.collect()
            except CollectorError as e:
                return self._finish(run_id, ScanSummary(key, name, ScanStatus.FAILED, errors=[str(e)]))
            except Exception as e:  # noqa: BLE001
                log.exception("Adaptör hatası: %s", key)
                return self._finish(run_id, ScanSummary(key, name, ScanStatus.FAILED,
                                                        errors=[f"Beklenmeyen hata: {e}"]))

            summary = ScanSummary(key, name, ScanStatus.SUCCESS, found=len(result.items), errors=list(result.errors))
            created_ids: list[int] = []
            updated_ids: list[tuple] = []
            today = self.today()
            try:
                status_changes = self._store(key, result, summary, today, created_ids, updated_ids)
            except Exception as e:  # noqa: BLE001 - tarama kaydı "çalışıyor" durumunda takılı kalmasın
                log.exception("Tarama sonuçları kaydedilemedi: %s", key)
                return self._finish(run_id, ScanSummary(key, name, ScanStatus.FAILED, found=len(result.items),
                                                        errors=[f"Sonuçlar kaydedilemedi: {e}"]))
            summary.new, summary.updated, summary.new_ids = len(created_ids), len(updated_ids), created_ids
            if summary.errors:
                summary.status = ScanStatus.PARTIAL if result.items else ScanStatus.FAILED
            summary = self._finish(run_id, summary)
            for oid in created_ids:
                bus.publish("opportunity.created", opportunity_id=oid)
            for oid, prev, fields, date_changes in updated_ids:
                bus.publish("opportunity.updated", opportunity_id=oid, previous_status=prev,
                            changed_fields=fields, date_changes=date_changes)
            # Tarihe göre durum değişiklikleri (ör. başvuru başladı → açık) de olay olarak yayınlanır.
            touched = set(created_ids) | {u[0] for u in updated_ids}
            for oid, old, new in status_changes:
                if oid not in touched:
                    bus.publish("opportunity.updated", opportunity_id=oid, previous_status=old,
                                changed_fields=["status"], date_changes=[])
            return summary
        finally:
            self._lock.release()

    def _store(self, key, result, summary, today, created_ids, updated_ids) -> list:
        """Doğrular, kaydeder, durumları tarihe göre günceller. Durum değişikliklerini döner."""
        with self.db.session() as s:
            repo = OpportunityRepository(s)
            source_id = SourceRepository(s).get_by_key(key).id
            for item in result.items:
                report = validate(item, today)
                summary.errors.extend(f"{item.title[:60]}: {w}" for w in report.warnings)
                if not report.ok:
                    continue
                up = repo.upsert(item, source_id=source_id)
                if report.suspicious:
                    repo.mark_suspicious(up.opportunity, report.suspicious)
                if up.created:
                    created_ids.append(up.opportunity.id)
                elif up.updated:
                    updated_ids.append((up.opportunity.id, up.previous_status, list(up.changed_fields),
                                        [c[0].value for c in up.date_changes]))
                    log.debug("Güncellendi #%s: alanlar=%s tarihler=%s", up.opportunity.id,
                              up.changed_fields, up.date_changes)
            closing = int(SettingsRepository(s).get("closing_soon_days") or 7)
            repo.refresh_statuses(today, closing)
            return list(repo.last_status_changes)

    def _finish(self, run_id: int, summary: ScanSummary) -> ScanSummary:
        from app.database.models import ScanRun

        with self.db.session() as s:
            run = s.get(ScanRun, run_id)
            error_text = "\n".join(summary.errors[:10]) if summary.errors else None
            SourceRepository(s).finish_scan(run, status=summary.status, found=summary.found, new=summary.new,
                                            updated=summary.updated, error=error_text)
        log.info(summary.message)
        bus.publish("scan.finished", summary=summary)
        return summary
