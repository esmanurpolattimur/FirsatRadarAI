"""Eşleştirme motoru: profil + portföy ile fırsatları karşılaştırır, sonuçları
`opportunity_matches` ve çıkarılan şartları `opportunity_requirements`
tablosuna yazar.

Yöntem (ilk sürüm, bölüm 6.4): kural tabanlı uygunluk kontrolü + iki dilli
kavram eşleştirme + TF-IDF kosinüs benzerliği. Ağır yerel model gerekmez.
"""

from __future__ import annotations

import threading
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy import delete, select
from sqlalchemy.orm import selectinload

from app.ai.lexicon import find_concepts
from app.ai.requirements import analyze
from app.ai.scorer import MatchResult, OpportunityView, ProfileView, ProjectView, score
from app.core.event_bus import bus
from app.core.logger import get_logger
from app.database.connection import Database
from app.database.models import (
    Opportunity, OpportunityMatch, OpportunityRequirement, OpportunityStatus, Project, utcnow,
)
from app.database.repository import SettingsRepository, UserRepository
from app.processors.normalizer import normalize_text

log = get_logger("matcher")

METHOD = "rule+concepts+tfidf"
MODEL_VERSION = "1.0"


def _project_text(p: Project) -> str:
    parts = [p.name, p.description, p.problem, p.solution, p.target_sector,
             " ".join(p.technologies or []), " ".join(p.domains or [])]
    return " ".join(x for x in parts if x)


def _expand(text: str) -> str:
    """Metne kavram belirteçleri ekler: TF-IDF diller arası köprü kurabilsin."""
    return normalize_text(text) + " " + " ".join(f"kavram{k}" for k in find_concepts(text))


def build_profile(s) -> ProfileView | None:
    """Profil boşsa None: kimseye ait olmayan “genel” puanlar üretilmez."""
    from app.portfolio.profile_manager import is_profile_empty

    u = UserRepository(s).primary()
    if is_profile_empty(u):
        return None
    projects = [ProjectView(p.id, p.name, _project_text(p), find_concepts(_project_text(p))) for p in u.projects]
    return ProfileView(
        department=u.department, grade=u.grade, country=u.country, city=u.city, citizenship=u.citizenship,
        scope_preference=u.scope_preference or "national_first", career_goals=u.career_goals,
        skills=[(sk.name, sk.level) for sk in u.skills], interests=[(i.name, i.weight) for i in u.interests],
        projects=projects, education_level=u.education_level,
    )


def _view(o: Opportunity) -> OpportunityView:
    return OpportunityView(
        id=o.id, title=o.title, description=o.description, organization=o.organization, category=o.category,
        subcategory=o.subcategory, status=o.status, deadline=o.deadline, participation=o.participation_mode,
        city=o.city, country=o.country, accepts_students=o.accepts_students, requires_company=o.requires_company,
    )


class MatchingEngine:
    def __init__(self, db: Database, today: date | None = None) -> None:
        self.db = db
        self._today = today
        self._lock = threading.Lock()

    def today(self, s) -> date:
        if self._today:
            return self._today
        tz = SettingsRepository(s).get("timezone") or "Europe/Istanbul"
        return datetime.now(ZoneInfo(tz)).date()

    # ------------------------------------------------------------------ #
    def match(self, opportunity_ids: list[int] | None = None) -> int:
        """Belirtilen (yoksa bütün) fırsatları puanlar. Puanlanan fırsat sayısını döner."""
        with self._lock, self.db.session() as s:
            profile = build_profile(s)
            if profile is None:
                user = UserRepository(s).primary()
                if user is not None:  # profil boşaltıldıysa eski kişisel puanlar kalmasın
                    s.execute(delete(OpportunityMatch).where(OpportunityMatch.user_id == user.id))
                return 0
            weights = SettingsRepository(s).get("matching.weights") or {}
            today = self.today(s)
            q = select(Opportunity).options(selectinload(Opportunity.dates), selectinload(Opportunity.matches),
                                            selectinload(Opportunity.requirements))
            if opportunity_ids is not None:
                if not opportunity_ids:
                    return 0
                q = q.where(Opportunity.id.in_(opportunity_ids))
            opps = list(s.scalars(q))
            if not opps:
                return 0
            sims = self._tfidf(s, opps, profile)
            user_id = UserRepository(s).primary().id
            for o in opps:
                view = _view(o)
                el = analyze(o.title, o.description)
                result = score(profile, view, el, today, weights, sims.get(o.id, {}))
                self._store_requirements(o, el.requirements)
                self._store(s, o, user_id, result)
            log.info("%d fırsat puanlandı.", len(opps))
            count = len(opps)
        bus.publish("matches.updated", opportunity_ids=[o.id for o in opps] if opportunity_ids else None)
        return count

    @staticmethod
    def _tfidf(s, opps: list[Opportunity], profile: ProfileView) -> dict[int, dict[int, float]]:
        """Fırsat × proje TF-IDF kosinüs benzerliği. Sözlük bütün fırsat metinleri üzerinden kurulur."""
        projects = [p for p in profile.projects if p.text.strip()]
        if not projects:
            return {}
        corpus_opps = s.execute(select(Opportunity.title, Opportunity.description)).all()
        corpus = [_expand(f"{t} {d or ''}") for t, d in corpus_opps] + [_expand(p.text) for p in projects]
        vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=1, max_features=50000)
        vec.fit(corpus)
        o_mat = vec.transform([_expand(_view(o).text) for o in opps])
        p_mat = vec.transform([_expand(p.text) for p in projects])
        sim = cosine_similarity(o_mat, p_mat)
        return {o.id: {p.id: float(sim[i, j]) for j, p in enumerate(projects)} for i, o in enumerate(opps)}

    @staticmethod
    def _store_requirements(o: Opportunity, reqs) -> None:
        # Yalnızca kural tabanlı çıkarılanlar yenilenir; elle veya LLM ile eklenenler korunur.
        o.requirements[:] = [r for r in o.requirements if r.extracted_by != "rule"]
        for r in reqs:
            o.requirements.append(OpportunityRequirement(requirement_type=r.requirement_type, value=r.value,
                                                         is_mandatory=r.is_mandatory, evidence=r.evidence,
                                                         extracted_by="rule"))

    @staticmethod
    def _store(s, o: Opportunity, user_id: int, r: MatchResult) -> None:
        existing = {m.project_id: m for m in o.matches if m.user_id == user_id}
        general = existing.pop(None, None) or OpportunityMatch(opportunity=o, user_id=user_id, project_id=None)
        general.score = r.total
        general.score_breakdown = r.breakdown
        general.reasons = r.reasons
        general.gaps = r.gaps
        general.hard_blockers = r.blockers
        general.recommendation = r.recommendation
        general.related_project_ids = [pid for pid, *_ in r.related_projects]
        general.method, general.model_version = METHOD, MODEL_VERSION
        general.updated_at = utcnow()
        s.add(general)
        # Proje bazlı eşleşmeler (bölüm 9): ilgili projelerin her biri için ayrı satır.
        keep = set()
        for pid, name, pscore, common in r.related_projects:
            m = existing.get(pid) or OpportunityMatch(opportunity=o, user_id=user_id, project_id=pid)
            m.score = pscore
            m.score_breakdown = {}
            m.reasons = [f"Ortak alanlar: {', '.join(common)}"] if common else []
            m.gaps, m.hard_blockers = [], list(r.blockers)
            m.recommendation = None
            m.related_project_ids = [pid]
            m.method, m.model_version = METHOD, MODEL_VERSION
            s.add(m)
            keep.add(pid)
        stale = [pid for pid in existing if pid not in keep]
        if stale:
            s.execute(delete(OpportunityMatch).where(OpportunityMatch.opportunity_id == o.id,
                                                     OpportunityMatch.project_id.in_(stale)))


class MatchingService:
    """Olay yolunu dinler: yeni/güncellenen fırsatları ve profil değişikliklerini yeniden puanlar."""

    def __init__(self, engine: MatchingEngine) -> None:
        self.engine = engine
        self._handlers = {
            "opportunity.created": self._on_opportunity,
            "opportunity.updated": self._on_opportunity,
            "profile.changed": self._on_profile,
            "portfolio.changed": self._on_profile,
        }
        self._pending: set[int] = set()
        self._full = False
        self._timer: threading.Timer | None = None
        self._tlock = threading.Lock()

    def attach(self) -> None:
        for e, h in self._handlers.items():
            bus.subscribe(e, h)

    def detach(self) -> None:
        for e, h in self._handlers.items():
            bus.unsubscribe(e, h)

    def _on_opportunity(self, opportunity_id: int, **_) -> None:
        # Tarama sırasında olaylar tek tek gelir; kısa gecikmeyle toplu puanla.
        with self._tlock:
            self._pending.add(opportunity_id)
            self._schedule(self._flush, 1.0)

    def _on_profile(self, **_) -> None:
        with self._tlock:
            self._full = True
            self._schedule(self._flush, 2.0)

    def _schedule(self, fn, delay: float) -> None:
        if self._timer is not None:
            self._timer.cancel()
        self._timer = threading.Timer(delay, fn)
        self._timer.daemon = True
        self._timer.start()

    def _flush(self) -> None:
        with self._tlock:
            ids, self._pending = list(self._pending), set()
            full, self._full = self._full, False
        if full:
            self._safe(self.engine.match)
            if ids:
                # Toplu puanlama sırasında gelen yeni ilanlar "çok uygun" bildirimi için ayrıca duyurulur.
                bus.publish("matches.updated", opportunity_ids=ids)
        elif ids:
            self._safe(lambda: self.engine.match(ids))

    @staticmethod
    def _safe(fn) -> None:
        try:
            fn()
        except Exception:  # noqa: BLE001
            log.exception("Eşleştirme hatası")

    def flush_now(self) -> None:
        """Testler ve komut satırı için: bekleyen işi hemen çalıştırır."""
        if self._timer is not None:
            self._timer.cancel()
        self._flush()


def active_statuses() -> tuple[OpportunityStatus, ...]:
    return (OpportunityStatus.OPEN, OpportunityStatus.CLOSING_SOON, OpportunityStatus.UPCOMING,
            OpportunityStatus.ANNOUNCED, OpportunityStatus.UNKNOWN)
