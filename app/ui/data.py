"""Arayüzün veri katmanı: veritabanını okuyup düz veri nesneleri döner.

Ekranlar ORM nesnelerine doğrudan dokunmaz; böylece oturum kapandıktan sonra
tembel yükleme hataları olmaz ve ekranlar test edilebilir kalır.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import object_session, selectinload

from app.database.connection import Database
from app.database.models import (
    Application, ApplicationStatus, DateType, Opportunity, OpportunityCategory, OpportunityStatus,
    ScanRun, Source, VerificationStatus,
)
from app.database.repository import (
    OpportunityRepository, SettingsRepository, SourceRepository, UserRepository,
)

ACTIVE_STATUSES = (OpportunityStatus.OPEN, OpportunityStatus.CLOSING_SOON,
                   OpportunityStatus.ANNOUNCED, OpportunityStatus.UPCOMING)
OPEN_APPLICATION_STATUSES = (ApplicationStatus.REVIEWING, ApplicationStatus.ELIGIBLE, ApplicationStatus.PREPARING)
DONE_APPLICATION_STATUSES = (ApplicationStatus.ACCEPTED, ApplicationStatus.REJECTED,
                             ApplicationStatus.COMPLETED, ApplicationStatus.WITHDRAWN)


@dataclass
class DateRow:
    date_type: DateType
    value: date
    is_official: bool
    confidence: str
    source_url: str | None
    evidence: str | None
    verified_at: datetime | None
    superseded: bool


@dataclass
class MatchInfo:
    score: float
    breakdown: dict[str, float]
    reasons: list[str]
    gaps: list[str]
    blockers: list[str]
    recommendation: str | None
    related_projects: list[str]
    requirements: list[tuple[str, str, str | None]]  # (tür, değer, kanıt)


@dataclass
class OpportunityRow:
    id: int
    title: str
    organization: str | None
    category: OpportunityCategory
    subcategory: str | None
    status: OpportunityStatus
    verification: VerificationStatus
    deadline: date | None
    deadline_official: bool
    official_url: str | None
    application_url: str | None
    primary_url: str
    source_count: int
    first_seen_at: datetime
    last_checked_at: datetime
    is_demo: bool
    match_score: float | None = None
    description: str | None = None
    city: str | None = None
    country: str | None = None
    participation: str | None = None
    support: str | None = None
    reward: str | None = None
    source_urls: list[tuple[str, bool]] = field(default_factory=list)
    dates: list[DateRow] = field(default_factory=list)
    has_blockers: bool = False
    match: MatchInfo | None = None
    participation_mode: object = None


@dataclass
class SourceRow:
    id: int
    key: str
    name: str
    url: str
    purpose: str | None
    access_method: str
    trust_level: str
    is_active: bool
    integration_verified: bool
    scan_interval_hours: int
    last_success_at: datetime | None
    last_error: str | None
    consecutive_failures: int
    terms_note: str | None


@dataclass
class ApplicationRow:
    id: int
    opportunity_id: int
    opportunity_title: str
    status: ApplicationStatus
    deadline: date | None
    tasks_done: int
    tasks_total: int
    updated_at: datetime


@dataclass
class DashboardData:
    today: date
    new_today: int
    active_opportunities: int
    upcoming_deadlines: list[OpportunityRow]
    recent: list[OpportunityRow]
    open_applications: int
    submitted_applications: int
    done_applications: int
    sources_total: int
    sources_active: int
    sources_verified: int
    sources_unhealthy: list[SourceRow]
    last_scan_at: datetime | None
    demo_count: int
    top_matches: list[OpportunityRow] = field(default_factory=list)
    upcoming_deadlines_all: list[OpportunityRow] = field(default_factory=list)


class UIData:
    def __init__(self, db: Database) -> None:
        self.db = db

    # ------------------------------------------------------------------ #
    def timezone(self) -> str:
        with self.db.session() as s:
            return SettingsRepository(s).get("timezone") or "Europe/Istanbul"

    def today(self) -> date:
        return datetime.now(ZoneInfo(self.timezone())).date()

    # ------------------------------------------------------------------ #
    @staticmethod
    def _to_row(o: Opportunity, detail: bool = False) -> OpportunityRow:
        deadline = o.current_date(DateType.APPLICATION_DEADLINE)
        official_sources = [s for s in o.sources if s.is_official]
        primary = (o.official_url or (official_sources[0].url if official_sources else None)
                   or (o.sources[0].url if o.sources else ""))
        general = next((m for m in o.matches if m.project_id is None), None)
        best_match = general.score if general else None
        row = OpportunityRow(
            id=o.id, title=o.title, organization=o.organization, category=o.category,
            subcategory=o.subcategory, status=o.status, verification=o.verification,
            deadline=deadline.value if deadline else None,
            deadline_official=bool(deadline and deadline.is_official),
            official_url=o.official_url, application_url=o.application_url, primary_url=primary,
            source_count=len(o.sources), first_seen_at=o.first_seen_at, last_checked_at=o.last_checked_at,
            is_demo=o.is_demo, match_score=best_match, has_blockers=bool(general and general.hard_blockers),
        )
        from app.ui import labels as L

        # Keşfet filtreleri (alan, konum) ve arama için hafif alanlar her satırda doldurulur.
        row.description = o.description
        row.city, row.country = o.city, o.country
        row.participation = L.PARTICIPATION[o.participation_mode]
        row.participation_mode = o.participation_mode
        if detail:
            row.support = L.SUPPORT[o.support_type]
            if o.support_amount:
                row.support += f" — {o.support_amount:,.0f} {o.support_currency or ''}".rstrip()
            row.reward = o.reward_description
            row.source_urls = [(s.url, s.is_official) for s in o.sources]
            if general is not None:
                from app.database.models import Project

                names = {p.id: p.name for p in object_session(o).query(Project).all()}
                row.match = MatchInfo(
                    general.score, dict(general.score_breakdown or {}), list(general.reasons or []),
                    list(general.gaps or []), list(general.hard_blockers or []), general.recommendation,
                    [names[i] for i in general.related_project_ids or [] if i in names],
                    [(r.requirement_type, r.value, r.evidence) for r in o.requirements])
            row.dates = [
                DateRow(d.date_type, d.value, d.is_official, L.CONFIDENCE[d.confidence], d.source_url,
                        d.evidence, d.verified_at, d.superseded_at is not None)
                for d in sorted(o.dates, key=lambda d: (d.date_type.value, d.recorded_at))
            ]
        return row

    def opportunities(self, categories: list[OpportunityCategory] | None = None) -> list[OpportunityRow]:
        with self.db.session() as s:
            q = (select(Opportunity)
                 .options(selectinload(Opportunity.dates), selectinload(Opportunity.sources),
                          selectinload(Opportunity.matches))
                 .order_by(Opportunity.first_seen_at.desc()))
            if categories:
                q = q.where(Opportunity.category.in_(categories))
            return [self._to_row(o) for o in s.scalars(q)]

    def for_you(self, *, include_inactive: bool = False, category=None, min_score: float = 0,
                limit: int = 60) -> list[OpportunityRow]:
        """Kişisel eşleşmeler, puana göre sıralı. Varsayılan: kapanmış ve engelli ilanlar hariç."""
        from app.database.models import OpportunityMatch

        with self.db.session() as s:
            q = (select(Opportunity).join(OpportunityMatch, (OpportunityMatch.opportunity_id == Opportunity.id)
                                          & OpportunityMatch.project_id.is_(None))
                 .options(selectinload(Opportunity.dates), selectinload(Opportunity.sources),
                          selectinload(Opportunity.matches), selectinload(Opportunity.requirements))
                 .where(OpportunityMatch.score >= min_score)
                 .order_by(OpportunityMatch.score.desc()))
            if category is not None:
                q = q.where(Opportunity.category.in_(category if isinstance(category, (list, tuple)) else [category]))
            if not include_inactive:
                q = q.where(Opportunity.status.notin_([OpportunityStatus.CLOSED, OpportunityStatus.CANCELLED]))
            rows = []
            for o in s.scalars(q):
                row = self._to_row(o, detail=True)
                if not include_inactive and row.has_blockers:
                    continue
                rows.append(row)
                if len(rows) >= limit:
                    break
            return rows

    def opportunity_detail(self, opportunity_id: int) -> OpportunityRow | None:
        with self.db.session() as s:
            o = s.get(Opportunity, opportunity_id)
            return self._to_row(o, detail=True) if o else None

    # ------------------------------------------------------------------ #
    def dashboard(self) -> DashboardData:
        today = self.today()
        tz = ZoneInfo(self.timezone())
        start_of_day = datetime.combine(today, datetime.min.time(), tz).astimezone(timezone.utc)
        with self.db.session() as s:
            opp_repo = OpportunityRepository(s)
            src_repo = SourceRepository(s)
            all_opps = opp_repo.list()
            for o in all_opps:
                _ = o.matches  # yükle
            rows = [self._to_row(o) for o in all_opps]
            upcoming = [self._to_row(o) for o, _ in opp_repo.upcoming_deadlines(today, within_days=30)]
            app_counts = dict(s.execute(select(Application.status, func.count()).group_by(Application.status)).all())
            sources = [x for x in src_repo.list() if x.key != "manual"]
            last_scan = s.scalar(select(func.max(ScanRun.finished_at)))
            data = DashboardData(
                today=today,
                new_today=sum(1 for r in rows if r.first_seen_at >= start_of_day),
                active_opportunities=sum(1 for r in rows if r.status in ACTIVE_STATUSES),
                upcoming_deadlines=upcoming[:6],
                recent=rows[:6],
                open_applications=sum(app_counts.get(st, 0) for st in OPEN_APPLICATION_STATUSES),
                submitted_applications=app_counts.get(ApplicationStatus.SUBMITTED, 0),
                done_applications=sum(app_counts.get(st, 0) for st in DONE_APPLICATION_STATUSES),
                sources_total=len(sources),
                sources_active=sum(1 for x in sources if x.is_active),
                sources_verified=sum(1 for x in sources if x.integration_verified),
                sources_unhealthy=[self._source_row(x) for x in src_repo.unhealthy()],
                last_scan_at=last_scan.replace(tzinfo=timezone.utc) if last_scan and last_scan.tzinfo is None else last_scan,
                demo_count=sum(1 for r in rows if r.is_demo),
            )
        data.top_matches = self.for_you(limit=5)
        data.upcoming_deadlines_all = upcoming
        return data

    def count_new_since(self, day: date) -> int:
        """Yerel `day` gününün başından beri ilk kez görülen (demo olmayan) ilan sayısı."""
        tz = ZoneInfo(self.timezone())
        since = datetime.combine(day, datetime.min.time(), tz).astimezone(timezone.utc)
        with self.db.session() as s:
            return s.scalar(select(func.count()).select_from(Opportunity).where(
                Opportunity.first_seen_at >= since, Opportunity.is_demo.is_(False))) or 0

    # ------------------------------------------------------------------ #
    @staticmethod
    def _source_row(x: Source) -> SourceRow:
        from app.ui import labels as L

        return SourceRow(x.id, x.key, x.name, x.url, x.purpose, L.ACCESS[x.access_method], L.TRUST[x.trust_level],
                         x.is_active, x.integration_verified, x.scan_interval_hours, x.last_success_at,
                         x.last_error, x.consecutive_failures, x.terms_note)

    def sources(self) -> list[SourceRow]:
        with self.db.session() as s:
            return [self._source_row(x) for x in SourceRepository(s).list()]

    def applications(self) -> list[ApplicationRow]:
        with self.db.session() as s:
            q = (select(Application)
                 .options(selectinload(Application.tasks),
                          selectinload(Application.opportunity).selectinload(Opportunity.dates))
                 .order_by(Application.updated_at.desc()))
            return [ApplicationRow(a.id, a.opportunity_id, a.opportunity.title, a.status, a.opportunity.deadline,
                                   sum(1 for t in a.tasks if t.is_done), len(a.tasks), a.updated_at)
                    for a in s.scalars(q)]

    def profile(self) -> dict | None:
        from app.ui import labels as L

        with self.db.session() as s:
            u = UserRepository(s).primary()
            if u is None:
                return None
            return {
                "full_name": u.full_name,
                "university": u.university, "faculty": u.faculty, "department": u.department,
                "grade": u.grade, "education_level": u.education_level, "city": u.city, "country": u.country, "career_goals": u.career_goals,
                "skills": [(sk.name, L.SKILL_LEVEL[sk.level]) for sk in u.skills],
                "interests": [i.name for i in u.interests],
                "projects": [{
                    "name": p.name, "description": p.description, "domains": p.domains or [],
                    "technologies": p.technologies or [], "stage": p.stage, "github_url": p.github_url,
                    "demo_url": p.demo_url, "advisor": p.advisor, "target_sector": p.target_sector,
                } for p in u.projects],
            }

    def recent_cutoff(self, days: int = 7) -> datetime:
        return datetime.now(timezone.utc) - timedelta(days=days)


# --------------------------------------------------------------------------- #
# Takvim
# --------------------------------------------------------------------------- #


@dataclass
class CalendarEvent:
    day: date
    kind: str            # deadline | deadline_unverified | start | event | task
    title: str
    opportunity_id: int | None
    tracked: bool
    url: str | None = None
    detail: str | None = None


def calendar_events(db: Database, start: date, end: date, tracked_only: bool = False) -> list[CalendarEvent]:
    """[start, end] aralığındaki son başvuru/başlangıç/etkinlik tarihleri ve görevler.

    Kapanmış/iptal edilmiş fırsatların tarihleri gösterilmez (takip edilenler hariç);
    yalnızca geçerli (yerini başkasına bırakmamış) tarihler kullanılır.
    """
    from app.database.models import Application, OpportunityDate, Task

    out: list[CalendarEvent] = []
    with db.session() as s:
        tracked_ids = set(s.scalars(select(Application.opportunity_id)))
        q = (select(OpportunityDate, Opportunity).join(Opportunity)
             .where(OpportunityDate.superseded_at.is_(None), OpportunityDate.value >= start,
                    OpportunityDate.value <= end))
        for d, o in s.execute(q):
            tracked = o.id in tracked_ids
            if tracked_only and not tracked:
                continue
            if o.status in (OpportunityStatus.CLOSED, OpportunityStatus.CANCELLED) and not tracked:
                continue
            if d.date_type == DateType.APPLICATION_DEADLINE:
                kind = "deadline" if d.is_official else "deadline_unverified"
                label = "Son başvuru"
            elif d.date_type == DateType.APPLICATION_START:
                # Başlamış fırsatların başlangıç tarihi takvimi kalabalıklaştırır; yalnızca henüz açılmamışlar.
                if o.status != OpportunityStatus.UPCOMING and not tracked:
                    continue
                kind, label = "start", "Başvuru başlangıcı"
            elif d.date_type in (DateType.EVENT_START, DateType.EVENT_END, DateType.PROGRAM_START):
                kind, label = "event", "Etkinlik"
            else:
                continue
            out.append(CalendarEvent(d.value, kind, f"{label}: {o.title}", o.id, tracked,
                                     o.official_url or d.source_url,
                                     None if d.is_official else "Resmî kaynaktan doğrulanmadı"))
        tq = (select(Task, Application, Opportunity).join(Application, Task.application_id == Application.id)
              .join(Opportunity, Application.opportunity_id == Opportunity.id)
              .where(Task.is_done.is_(False), Task.due_date >= start, Task.due_date <= end))
        for t, a, o in s.execute(tq):
            out.append(CalendarEvent(t.due_date, "task", f"Görev: {t.title}", o.id, True, None, o.title))
    order = {"deadline": 0, "deadline_unverified": 1, "task": 2, "start": 3, "event": 4}
    out.sort(key=lambda e: (e.day, order[e.kind], e.title))
    return out
