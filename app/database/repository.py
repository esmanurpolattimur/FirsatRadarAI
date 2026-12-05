"""Veri erişim katmanı. İş kuralları (tekrarsızlık, tarih geçmişi, başvuru
onayı) burada uygulanır; arayüz ve toplayıcılar doğrudan ORM ile yazmaz."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Iterable

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.logger import get_logger
from app.database.dto import DateEvidence, OpportunityData
from app.database.models import (
    Application,
    ApplicationStatus,
    DateType,
    Opportunity,
    OpportunityDate,
    OpportunityRequirement,
    OpportunitySource,
    OpportunityStatus,
    ScanRun,
    ScanStatus,
    Setting,
    Source,
    Task,
    User,
    VerificationStatus,
    utcnow,
)
from app.processors.normalizer import (
    content_hash,
    core_title,
    dedup_key,
    normalize_text,
    normalize_url,
    title_similarity,
)

TITLE_SIMILARITY_THRESHOLD = 0.85

log = get_logger("repository")

# Alan: (yeni değer boşsa üzerine yazma) — bilinen bilgi bilinmeyenle silinmez.
_UPDATABLE_FIELDS = (
    "organization", "category", "subcategory", "description", "city", "country",
    "participation_mode", "team_required", "team_size_min", "team_size_max", "support_type",
    "support_amount", "support_currency", "reward_description", "requires_company",
    "accepts_students", "startup_stage", "program_duration", "application_url", "official_url",
)
_UNKNOWN_VALUES = {None, "", "unknown", "other"}

def _local_today() -> date:
    """Kullanıcının yerel günü (UTC günü gece 00:00–03:00 arasında bir gün geride kalır)."""
    from zoneinfo import ZoneInfo

    return datetime.now(ZoneInfo("Europe/Istanbul")).date()


# Durumların "kesinlik" sırası: resmî olmayan kaynak resmî durumu ezemez.
_TERMINAL_STATUSES = {OpportunityStatus.CLOSED, OpportunityStatus.CANCELLED}


@dataclass
class UpsertResult:
    opportunity: Opportunity
    created: bool
    changed_fields: list[str] = field(default_factory=list)
    date_changes: list[tuple[DateType, date | None, date]] = field(default_factory=list)
    previous_status: OpportunityStatus | None = None

    @property
    def updated(self) -> bool:
        return not self.created and bool(self.changed_fields or self.date_changes)


# --------------------------------------------------------------------------- #
# Fırsatlar
# --------------------------------------------------------------------------- #


class OpportunityRepository:
    def __init__(self, session: Session) -> None:
        self.s = session
        self.last_status_changes: list[tuple[int, OpportunityStatus, OpportunityStatus]] = []

    def get(self, opportunity_id: int) -> Opportunity | None:
        return self.s.get(Opportunity, opportunity_id)

    def find_by_dedup_key(self, key: str) -> Opportunity | None:
        return self.s.scalar(select(Opportunity).where(Opportunity.dedup_key == key))

    def find_by_source_url_all(self, url: str) -> list[Opportunity]:
        norm = normalize_url(url)
        return list(self.s.scalars(
            select(Opportunity).join(OpportunitySource).where(OpportunitySource.url == norm)
        ))

    def upsert(self, data: OpportunityData, source_id: int | None = None) -> UpsertResult:
        """Yeni fırsatı ekler ya da mevcut kaydı günceller.

        Eşleşme sırası: (1) aynı kaynak URL'si, (2) başlık+kurum+dönem anahtarı.
        Aynı URL farklı döneme aitse (ör. sayfa yeni yılın ilanıyla güncellendi)
        yeni kayıt açılır; geçmiş dönem silinmez.
        """
        key = dedup_key(data.title, data.organization, data.period)
        norm_url = normalize_url(data.source_url)
        now = utcnow()

        opp = self.find_by_dedup_key(key)
        if opp is None:
            # Aynı URL tek başına yeterli değildir: bir duyuru listesi sayfası birçok
            # ilanı barındırabilir. Dönem aynı ve başlık çok benzer olmalıdır.
            for cand in self.find_by_source_url_all(data.source_url):
                if (normalize_text(cand.period) == normalize_text(data.period)
                        and title_similarity(cand.title, data.title) >= TITLE_SIMILARITY_THRESHOLD):
                    opp = cand
                    break
        if opp is None and data.organization and data.period:
            # Aynı kurumun aynı dönemdeki, duyuru eki farklı başlıkları (ör. "Çağrısı Açıldı" /
            # "Süresi Uzatıldı") aynı fırsattır. Çekirdek başlık birebir aynı olmalıdır.
            core = core_title(data.title)
            if len(core) >= 12:
                for cand in self.s.scalars(select(Opportunity).where(
                        Opportunity.organization == data.organization, Opportunity.period == data.period)):
                    if core_title(cand.title) == core:
                        opp = cand
                        break

        created = opp is None
        previous_status = None if created else opp.status
        changed: list[str] = []
        if created:
            opp = Opportunity(
                title=data.title.strip(),
                normalized_title=normalize_text(data.title),
                dedup_key=key,
                period=data.period,
                status=data.status,
                is_demo=data.is_demo,
                first_seen_at=now,
                last_checked_at=now,
            )
            for name in _UPDATABLE_FIELDS:
                setattr(opp, name, getattr(data, name))
            self.s.add(opp)
        else:
            opp.last_checked_at = now
            for name in _UPDATABLE_FIELDS:
                new = getattr(data, name)
                new_cmp = new.value if hasattr(new, "value") else new
                if new_cmp in _UNKNOWN_VALUES:
                    continue
                if getattr(opp, name) != new:
                    setattr(opp, name, new)
                    changed.append(name)
            if self._should_update_status(opp, data):
                opp.status = data.status
                changed.append("status")

        self._attach_source(opp, norm_url, source_id, data, now)
        self._refresh_verification(opp, data)

        date_changes = []
        for ev in data.dates:
            change = self.set_date(opp, ev)
            if change is not None:
                date_changes.append(change)

        if data.requirements:
            self._replace_requirements(opp, data)

        self.s.flush()
        return UpsertResult(opp, created, changed, date_changes, previous_status)

    @staticmethod
    def _should_update_status(opp: Opportunity, data: OpportunityData) -> bool:
        if data.status in (opp.status, OpportunityStatus.UNKNOWN):
            return False
        # "Kapanmak üzere", tarihten hesaplanan bir "açık" alt durumudur; kaynak "açık" dediğinde
        # geri çevrilmez (aksi halde her tarama durumu gidip getirir).
        if opp.status == OpportunityStatus.CLOSING_SOON and data.status == OpportunityStatus.OPEN:
            return False
        # Başvuru başlangıcı geldiyse kaynağın gecikmiş "yakında" etiketi tarihten hesaplanan durumu ezmez.
        start = opp.current_date(DateType.APPLICATION_START)
        if (data.status == OpportunityStatus.UPCOMING and start is not None
                and start.value <= _local_today() and opp.status != OpportunityStatus.UNKNOWN):
            return False
        # Son tarihi geçmiş ilan, kaynak sayfası henüz güncellenmediği için yeniden açılmaz.
        if (opp.status == OpportunityStatus.CLOSED and data.status == OpportunityStatus.OPEN
                and opp.deadline is not None and opp.deadline < _local_today()):
            return False
        # Resmî olmayan kaynak, resmî olarak kapanmış/iptal edilmiş ilanı yeniden açamaz.
        if opp.status in _TERMINAL_STATUSES and not data.is_official_source:
            return False
        return True

    def _attach_source(self, opp: Opportunity, norm_url: str, source_id: int | None,
                       data: OpportunityData, now: datetime) -> None:
        existing = next((s for s in opp.sources if s.url == norm_url), None)
        if existing:
            existing.last_seen_at = now
            existing.content_hash = content_hash(data.description)
            if data.is_official_source:
                existing.is_official = True
            return
        opp.sources.append(OpportunitySource(
            source_id=source_id, url=norm_url, external_id=data.external_id,
            is_official=data.is_official_source, raw_title=data.title,
            content_hash=content_hash(data.description), first_seen_at=now, last_seen_at=now,
        ))

    @staticmethod
    def _refresh_verification(opp: Opportunity, data: OpportunityData) -> None:
        if opp.is_demo or data.is_demo:
            opp.is_demo = True
            opp.verification = VerificationStatus.DEMO
            return
        if opp.verification == VerificationStatus.SUSPICIOUS:
            return  # şüpheli işareti yalnızca bilinçli olarak kaldırılır
        if any(s.is_official for s in opp.sources):
            opp.verification = VerificationStatus.VERIFIED_OFFICIAL
        elif opp.sources:
            opp.verification = VerificationStatus.SECONDARY_SOURCE

    def set_date(self, opp: Opportunity, ev: DateEvidence) -> tuple[DateType, date | None, date] | None:
        """Tarih kaydeder. Değer değiştiyse eski satır kapatılır (geçmiş korunur).

        Resmî olmayan bir kaynak, resmî olarak doğrulanmış tarihi değiştiremez;
        bu durumda çelişki loglanır ve ilan şüpheli olarak işaretlenmez ama
        resmî tarih korunur.
        """
        now = utcnow()
        current = opp.current_date(ev.date_type)
        if current is not None and current.value == ev.value:
            current.verified_at = now
            if ev.is_official and not current.is_official:
                current.is_official = True
                current.confidence = ev.confidence
                current.source_url = ev.source_url or current.source_url
                current.evidence = ev.evidence or current.evidence
            return None
        if current is not None and current.is_official and not ev.is_official:
            log.warning("Resmî olmayan kaynak resmî tarihi değiştirmeye çalıştı (fırsat=%s, %s: %s -> %s)",
                        opp.id, ev.date_type.value, current.value, ev.value)
            return None
        old_value = None
        if current is not None:
            current.superseded_at = now
            old_value = current.value
        opp.dates.append(OpportunityDate(
            date_type=ev.date_type, value=ev.value, value_datetime=ev.value_datetime,
            source_url=ev.source_url, evidence=ev.evidence, is_official=ev.is_official,
            confidence=ev.confidence, verified_at=now if ev.is_official else None, recorded_at=now,
        ))
        return (ev.date_type, old_value, ev.value)

    def date_history(self, opp: Opportunity, date_type: DateType) -> list[OpportunityDate]:
        return sorted((d for d in opp.dates if d.date_type == date_type), key=lambda d: d.recorded_at)

    def _replace_requirements(self, opp: Opportunity, data: OpportunityData) -> None:
        opp.requirements.clear()
        for r in data.requirements:
            opp.requirements.append(OpportunityRequirement(
                requirement_type=r.requirement_type, value=r.value, is_mandatory=r.is_mandatory,
                evidence=r.evidence, extracted_by=r.extracted_by,
            ))

    def mark_suspicious(self, opp: Opportunity, note: str) -> None:
        opp.verification = VerificationStatus.SUSPICIOUS
        opp.verification_note = note

    def list(self, *, statuses: Iterable[OpportunityStatus] | None = None,
             categories: Iterable[Any] | None = None, include_demo: bool = True,
             limit: int | None = None) -> list[Opportunity]:
        q = select(Opportunity).options(selectinload(Opportunity.dates), selectinload(Opportunity.sources))
        if statuses:
            q = q.where(Opportunity.status.in_(list(statuses)))
        if categories:
            q = q.where(Opportunity.category.in_(list(categories)))
        if not include_demo:
            q = q.where(Opportunity.is_demo.is_(False))
        q = q.order_by(Opportunity.first_seen_at.desc())
        if limit:
            q = q.limit(limit)
        return list(self.s.scalars(q))

    def upcoming_deadlines(self, today: date, within_days: int = 30) -> list[tuple[Opportunity, OpportunityDate]]:
        """Geçerli son başvuru tarihi [bugün, bugün+N] aralığındaki fırsatlar."""
        q = (
            select(Opportunity, OpportunityDate)
            .join(OpportunityDate)
            .where(
                OpportunityDate.date_type == DateType.APPLICATION_DEADLINE,
                OpportunityDate.superseded_at.is_(None),
                OpportunityDate.value >= today,
                OpportunityDate.value <= today + timedelta(days=within_days),
                Opportunity.status.notin_(list(_TERMINAL_STATUSES)),
            )
            .order_by(OpportunityDate.value)
        )
        return [(o, d) for o, d in self.s.execute(q)]

    def refresh_statuses(self, today: date, closing_soon_days: int = 7) -> int:
        """Tarihlere göre durumları günceller. Değişen kayıt sayısını döner.

        Yalnızca tarihi bilinen ve açık/yakında kapanacak/duyurulmuş ilanlar
        etkilenir; tarih bilinmiyorsa durum tahmin edilmez.
        """
        changed = 0
        active = (OpportunityStatus.OPEN, OpportunityStatus.CLOSING_SOON,
                  OpportunityStatus.ANNOUNCED, OpportunityStatus.UPCOMING)
        for opp in self.list(statuses=active):
            deadline = opp.deadline
            start = opp.current_date(DateType.APPLICATION_START)
            new = opp.status
            if deadline is not None and deadline < today:
                new = OpportunityStatus.CLOSED
            elif opp.status == OpportunityStatus.UPCOMING and start is None:
                pass  # kaynak "henüz açılmadı" diyor ve başlangıç bilinmiyor: tahmin etme
            elif deadline is not None and (deadline - today).days <= closing_soon_days and (
                    start is None or start.value <= today):
                new = OpportunityStatus.CLOSING_SOON
            elif start is not None and start.value > today:
                new = OpportunityStatus.UPCOMING
            elif start is not None and start.value <= today:
                new = OpportunityStatus.OPEN
            if new != opp.status:
                self.last_status_changes.append((opp.id, opp.status, new))
                opp.status = new
                changed += 1
        return changed

    def count_by_status(self) -> dict[OpportunityStatus, int]:
        rows = self.s.execute(select(Opportunity.status, func.count()).group_by(Opportunity.status))
        return {status: n for status, n in rows}


# --------------------------------------------------------------------------- #
# Kaynaklar
# --------------------------------------------------------------------------- #


class SourceRepository:
    def __init__(self, session: Session) -> None:
        self.s = session

    def get_by_key(self, key: str) -> Source | None:
        return self.s.scalar(select(Source).where(Source.key == key))

    def list(self, active_only: bool = False) -> list[Source]:
        q = select(Source).order_by(Source.name)
        if active_only:
            q = q.where(Source.is_active.is_(True))
        return list(self.s.scalars(q))

    def due_for_scan(self, now: datetime) -> list[Source]:
        due = []
        for src in self.list(active_only=True):
            if src.last_success_at is None or now - src.last_success_at >= timedelta(hours=src.scan_interval_hours):
                due.append(src)
        return due

    def start_scan(self, source: Source) -> ScanRun:
        run = ScanRun(source=source, started_at=utcnow(), status=ScanStatus.RUNNING)
        self.s.add(run)
        self.s.flush()
        return run

    def finish_scan(self, run: ScanRun, *, status: ScanStatus, found: int = 0, new: int = 0,
                    updated: int = 0, error: str | None = None) -> None:
        now = utcnow()
        run.finished_at = now
        run.status = status
        run.items_found, run.items_new, run.items_updated = found, new, updated
        run.error_message = error
        src = run.source
        if status in (ScanStatus.SUCCESS, ScanStatus.PARTIAL):
            src.last_success_at = now
            src.consecutive_failures = 0
        if status in (ScanStatus.FAILED, ScanStatus.PARTIAL) and error:
            src.last_error_at = now
            src.last_error = error
        if status == ScanStatus.FAILED:
            src.consecutive_failures += 1

    def unhealthy(self, failure_threshold: int = 3) -> list[Source]:
        return [s for s in self.list(active_only=True) if s.consecutive_failures >= failure_threshold]


# --------------------------------------------------------------------------- #
# Başvurular
# --------------------------------------------------------------------------- #


class SubmissionNotConfirmedError(ValueError):
    """Başvuru gönderildi bilgisi kullanıcı onayı olmadan kaydedilemez."""


_STATUSES_BEFORE_SUBMISSION = {ApplicationStatus.DISCOVERED, ApplicationStatus.REVIEWING, ApplicationStatus.ELIGIBLE,
                               ApplicationStatus.PREPARING}
_STATUSES_AFTER_SUBMISSION = {ApplicationStatus.SUBMITTED, ApplicationStatus.ACCEPTED,
                              ApplicationStatus.REJECTED}


class ApplicationRepository:
    def __init__(self, session: Session) -> None:
        self.s = session

    def get_or_create(self, user: User, opp: Opportunity, project_id: int | None = None) -> Application:
        app = self.s.scalar(select(Application).where(
            Application.user_id == user.id, Application.opportunity_id == opp.id,
            Application.project_id.is_(None) if project_id is None else Application.project_id == project_id,
        ))
        if app is None:
            app = Application(user_id=user.id, opportunity=opp, project_id=project_id,
                              status=ApplicationStatus.DISCOVERED,
                              status_history=[_history_entry(None, ApplicationStatus.DISCOVERED)])
            self.s.add(app)
            self.s.flush()
        return app

    def set_status(self, app: Application, status: ApplicationStatus, *, user_confirmed: bool = False,
                   note: str | None = None) -> None:
        if status == app.status:
            return
        if status == ApplicationStatus.SUBMITTED:
            if not user_confirmed:
                raise SubmissionNotConfirmedError(
                    "Başvurunun gönderildiği yalnızca kullanıcı onayıyla işaretlenebilir.")
            app.submitted_confirmed_by_user = True
            app.submitted_at = utcnow()
        elif status in _STATUSES_AFTER_SUBMISSION and not app.submitted_confirmed_by_user:
            raise SubmissionNotConfirmedError(
                "Kabul/ret durumu için önce başvurunun gönderildiği kullanıcı tarafından onaylanmalıdır.")
        elif status in _STATUSES_BEFORE_SUBMISSION:
            # Gönderim geri alındı: onay ve tarih geçersizleşir; kabul/ret için yeniden onay gerekir.
            app.submitted_confirmed_by_user = False
            app.submitted_at = None
        app.status_history = [*app.status_history, _history_entry(app.status, status, note)]
        app.status = status

    def add_tasks(self, app: Application, titles: Iterable[str], due_date: date | None = None) -> list[Task]:
        start = len(app.tasks)
        tasks = [Task(title=t, due_date=due_date, position=start + i) for i, t in enumerate(titles)]
        app.tasks.extend(tasks)
        self.s.flush()
        return tasks

    @staticmethod
    def toggle_task(task: Task, done: bool) -> None:
        task.is_done = done
        task.done_at = utcnow() if done else None

    def list(self, statuses: Iterable[ApplicationStatus] | None = None) -> list[Application]:
        q = select(Application).options(selectinload(Application.tasks), selectinload(Application.opportunity))
        if statuses:
            q = q.where(Application.status.in_(list(statuses)))
        return list(self.s.scalars(q.order_by(Application.updated_at.desc())))


def _history_entry(old: ApplicationStatus | None, new: ApplicationStatus, note: str | None = None) -> dict:
    return {"from": old.value if old else None, "to": new.value, "at": utcnow().isoformat(), "note": note}


# --------------------------------------------------------------------------- #
# Ayarlar
# --------------------------------------------------------------------------- #

DEFAULT_SETTINGS: dict[str, Any] = {
    "timezone": "Europe/Istanbul",
    "notifications.enabled": True,
    "notifications.quiet_hours": {"start": "23:00", "end": "08:00"},
    "notifications.daily_limit": 10,
    "notifications.min_match_score": 70,
    "notifications.reminder_min_score": 80,
    "notifications.repeat_hours": 24,
    "notifications.reminder_hour": 9,
    "notifications.categories": {
        "competition": True, "internship": True, "entrepreneurship": True,
        "research_grant": True, "education": True, "scholarship": True, "research": True,
        "event": True, "other": True,
    },
    "deadline_reminder_days": [7, 3, 1, 0],
    "closing_soon_days": 7,
    "app.minimize_to_tray": True,
    "app.start_with_windows": False,  # yalnızca kullanıcı açıkça etkinleştirirse
    "app.auto_update_check": True,  # açılışta ve günde bir yeni sürümü denetle
    "update.skipped_version": None,  # kullanıcının "bu sürümü atla" dediği sürüm
    "app.theme": "light",  # tasarımdaki açık tema; "dark" isteğe bağlı
    "scan.default_interval_hours": 24,
    "scan.max_requests_per_minute": 20,
    "matching.weights": {
        "department": 20, "skills": 25, "projects": 20, "academic": 15,
        "career_goals": 10, "location": 5, "timing": 5,
    },
    "llm.enabled": False,
    "llm.provider": None,  # API anahtarı ortam değişkeninden okunur, burada saklanmaz
}


class SettingsRepository:
    def __init__(self, session: Session) -> None:
        self.s = session

    def get(self, key: str, default: Any = None) -> Any:
        row = self.s.get(Setting, key)
        if row is not None:
            return row.value
        return DEFAULT_SETTINGS.get(key, default)

    def set(self, key: str, value: Any) -> None:
        if "api_key" in key.lower() or "token" in key.lower() or "secret" in key.lower():
            raise ValueError("API anahtarları ayarlarda saklanmaz; ortam değişkeni kullanın.")
        row = self.s.get(Setting, key)
        if row is None:
            self.s.add(Setting(key=key, value=value))
        else:
            row.value = value

    def all(self) -> dict[str, Any]:
        merged = dict(DEFAULT_SETTINGS)
        merged.update({r.key: r.value for r in self.s.scalars(select(Setting))})
        return merged


# --------------------------------------------------------------------------- #
# Kullanıcı
# --------------------------------------------------------------------------- #


class UserRepository:
    def __init__(self, session: Session) -> None:
        self.s = session

    def primary(self) -> User | None:
        """V1 tek kullanıcılıdır; ilk kullanıcı birincil profildir."""
        return self.s.scalar(
            select(User).options(selectinload(User.skills), selectinload(User.interests),
                                 selectinload(User.projects)).order_by(User.id).limit(1)
        )


__all__ = [
    "ApplicationRepository", "OpportunityRepository", "SettingsRepository", "SourceRepository",
    "SubmissionNotConfirmedError", "UpsertResult", "UserRepository", "DEFAULT_SETTINGS",
]
