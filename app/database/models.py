"""SQLAlchemy veri modeli.

Tasarım notları
- Bütün zaman damgaları UTC olarak saklanır, saat dilimli (aware) döner.
  Gösterimde kullanıcı saat dilimine (varsayılan Europe/Istanbul) çevrilir.
- Bir fırsatın tarihleri (`opportunity_dates`) ayrı tabloda tutulur: her tarih
  için tür, kaynak, doğrulama zamanı ve güven seviyesi saklanır. Tarih
  değiştiğinde eski satır silinmez, `superseded_at` ile kapatılır; böylece
  değişiklik geçmişi korunur.
- Resmî bilgi ile tahmin ayrımı: tahminler `predictions` tablosundadır ve
  `opportunities.status = predicted` olan kayıtlar asla resmî tarih taşımaz
  (bkz. repository katmanındaki kontroller).
- Kapanan ilanlar silinmez; durum `closed` olur.
"""

from __future__ import annotations

import enum
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """SQLite saat dilimi saklamaz; UTC'ye çevirip yazar, aware olarak okur."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Saat dilimi olmayan datetime kaydedilemez (naive datetime).")
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc)


class Base(DeclarativeBase):
    type_annotation_map = {datetime: UTCDateTime()}


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


# --------------------------------------------------------------------------- #
# Sabit değer kümeleri
# --------------------------------------------------------------------------- #


def _enum(cls: type[enum.Enum]) -> Enum:
    # Değerleri (ör. "closing_soon") sakla, isimleri değil.
    return Enum(cls, values_callable=lambda e: [m.value for m in e], native_enum=False,
                length=32, validate_strings=True)


class SkillLevel(str, enum.Enum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class OpportunityCategory(str, enum.Enum):
    COMPETITION = "competition"          # hackathon, ideathon, datathon, yarışma
    INTERNSHIP = "internship"            # staj ve kariyer
    ENTREPRENEURSHIP = "entrepreneurship"  # kuluçka, hızlandırma, hibe, yatırım
    RESEARCH_GRANT = "research_grant"    # TÜBİTAK, KOSGEB vb. destek çağrıları
    EDUCATION = "education"              # bootcamp, akademi, sertifika
    SCHOLARSHIP = "scholarship"          # burs
    RESEARCH = "research"                # araştırma stajı/programı
    EVENT = "event"
    OTHER = "other"


class OpportunityStatus(str, enum.Enum):
    ANNOUNCED = "announced"
    UPCOMING = "upcoming"
    OPEN = "open"
    CLOSING_SOON = "closing_soon"
    CLOSED = "closed"
    POSTPONED = "postponed"
    CANCELLED = "cancelled"
    UNKNOWN = "unknown"
    PREDICTED = "predicted"


class ParticipationMode(str, enum.Enum):
    ONLINE = "online"
    ONSITE = "onsite"
    HYBRID = "hybrid"
    UNKNOWN = "unknown"


class SupportType(str, enum.Enum):
    """Hibe, yatırım, ödül ve eğitim desteği ayrı kategorilerdir."""

    GRANT = "grant"
    INVESTMENT = "investment"
    PRIZE = "prize"
    TRAINING = "training"
    SALARY = "salary"
    MIXED = "mixed"
    NONE = "none"
    UNKNOWN = "unknown"


class DateType(str, enum.Enum):
    APPLICATION_START = "application_start"
    APPLICATION_DEADLINE = "application_deadline"
    EVENT_START = "event_start"
    EVENT_END = "event_end"
    RESULT_ANNOUNCEMENT = "result_announcement"
    PROGRAM_START = "program_start"
    OTHER = "other"


class Confidence(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class VerificationStatus(str, enum.Enum):
    VERIFIED_OFFICIAL = "verified_official"  # resmî kaynaktan doğrulandı
    SECONDARY_SOURCE = "secondary_source"    # üçüncü taraf kaynakta görüldü
    UNVERIFIED = "unverified"
    SUSPICIOUS = "suspicious"                # tutarsız/şüpheli, kullanıcıya işaretlenir
    DEMO = "demo"                            # örnek veri, gerçek ilan değildir


class AccessMethod(str, enum.Enum):
    API = "api"
    RSS = "rss"
    OFFICIAL_PAGE = "official_page"
    SCRAPING = "scraping"
    EMAIL = "email"
    MANUAL = "manual"


class TrustLevel(str, enum.Enum):
    OFFICIAL = "official"
    TRUSTED = "trusted"
    COMMUNITY = "community"
    UNKNOWN = "unknown"


class ScanStatus(str, enum.Enum):
    RUNNING = "running"
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"
    SKIPPED = "skipped"


class ApplicationStatus(str, enum.Enum):
    DISCOVERED = "discovered"        # Keşfedildi
    REVIEWING = "reviewing"          # İnceleniyor
    ELIGIBLE = "eligible"            # Başvuruya uygun
    PREPARING = "preparing"          # Hazırlanıyor
    SUBMITTED = "submitted"          # Başvuru yapıldı (yalnızca kullanıcı onayıyla)
    ACCEPTED = "accepted"            # Kabul edildi
    REJECTED = "rejected"            # Reddedildi
    COMPLETED = "completed"          # Tamamlandı
    WITHDRAWN = "withdrawn"          # Vazgeçildi


class NotificationPriority(str, enum.Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class NotificationType(str, enum.Enum):
    NEW_OPPORTUNITY = "new_opportunity"
    HIGH_MATCH = "high_match"
    APPLICATION_OPENED = "application_opened"
    PREPARATION = "preparation"
    DEADLINE_7D = "deadline_7d"
    DEADLINE_3D = "deadline_3d"
    DEADLINE_1D = "deadline_1d"
    DEADLINE_TODAY = "deadline_today"
    APPLICATION_FOLLOWUP = "application_followup"
    SOURCE_ERROR = "source_error"
    WEEKLY_REPORT = "weekly_report"


# --------------------------------------------------------------------------- #
# Kullanıcı profili
# --------------------------------------------------------------------------- #


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(200))
    university: Mapped[str | None] = mapped_column(String(200))
    faculty: Mapped[str | None] = mapped_column(String(200))
    department: Mapped[str | None] = mapped_column(String(200))
    grade: Mapped[int | None] = mapped_column(Integer)  # sınıf
    education_level: Mapped[str | None] = mapped_column(String(30))  # lise / önlisans / lisans / yl / doktora
    country: Mapped[str | None] = mapped_column(String(100))
    city: Mapped[str | None] = mapped_column(String(100))
    english_level: Mapped[str | None] = mapped_column(String(50))
    citizenship: Mapped[str | None] = mapped_column(String(100))
    scope_preference: Mapped[str] = mapped_column(String(50), default="national_first")
    career_goals: Mapped[str | None] = mapped_column(Text)
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Istanbul")

    skills: Mapped[list[Skill]] = relationship(back_populates="user", cascade="all, delete-orphan")
    interests: Mapped[list[Interest]] = relationship(back_populates="user", cascade="all, delete-orphan")
    projects: Mapped[list[Project]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Skill(TimestampMixin, Base):
    __tablename__ = "skills"
    __table_args__ = (UniqueConstraint("user_id", "name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(100))
    level: Mapped[SkillLevel] = mapped_column(_enum(SkillLevel), default=SkillLevel.INTERMEDIATE)
    evidence_url: Mapped[str | None] = mapped_column(String(500))

    user: Mapped[User] = relationship(back_populates="skills")


class Interest(TimestampMixin, Base):
    __tablename__ = "interests"
    __table_args__ = (UniqueConstraint("user_id", "name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(150))
    weight: Mapped[float] = mapped_column(Float, default=1.0)

    user: Mapped[User] = relationship(back_populates="interests")


class Project(TimestampMixin, Base):
    __tablename__ = "projects"
    __table_args__ = (UniqueConstraint("user_id", "name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    problem: Mapped[str | None] = mapped_column(Text)
    solution: Mapped[str | None] = mapped_column(Text)
    technologies: Mapped[list[str]] = mapped_column(JSON, default=list)
    domains: Mapped[list[str]] = mapped_column(JSON, default=list)  # ilgili alanlar
    stage: Mapped[str | None] = mapped_column(String(100))
    team_members: Mapped[list[str]] = mapped_column(JSON, default=list)
    advisor: Mapped[str | None] = mapped_column(String(200))
    github_url: Mapped[str | None] = mapped_column(String(500))
    demo_url: Mapped[str | None] = mapped_column(String(500))
    presentation_path: Mapped[str | None] = mapped_column(String(500))
    target_sector: Mapped[str | None] = mapped_column(String(200))
    commercialization_stage: Mapped[str | None] = mapped_column(String(200))
    ip_status: Mapped[str | None] = mapped_column(String(200))  # patent / fikrî mülkiyet

    user: Mapped[User] = relationship(back_populates="projects")


# --------------------------------------------------------------------------- #
# Kaynaklar ve taramalar
# --------------------------------------------------------------------------- #


class Source(TimestampMixin, Base):
    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(100), unique=True)  # adaptör anahtarı, ör. "tubitak"
    name: Mapped[str] = mapped_column(String(200))
    url: Mapped[str] = mapped_column(String(500))
    purpose: Mapped[str | None] = mapped_column(String(300))
    categories: Mapped[list[str]] = mapped_column(JSON, default=list)
    access_method: Mapped[AccessMethod] = mapped_column(_enum(AccessMethod), default=AccessMethod.OFFICIAL_PAGE)
    trust_level: Mapped[TrustLevel] = mapped_column(_enum(TrustLevel), default=TrustLevel.UNKNOWN)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Henüz adaptörü yazılmamış/doğrulanmamış kaynaklar burada False kalır.
    integration_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    scan_interval_hours: Mapped[int] = mapped_column(Integer, default=24)
    terms_note: Mapped[str | None] = mapped_column(Text)  # kullanım koşulları notu
    last_success_at: Mapped[datetime | None] = mapped_column()
    last_error_at: Mapped[datetime | None] = mapped_column()
    last_error: Mapped[str | None] = mapped_column(Text)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0)

    scan_runs: Mapped[list[ScanRun]] = relationship(back_populates="source", cascade="all, delete-orphan")


class ScanRun(Base):
    __tablename__ = "scan_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"), index=True)
    started_at: Mapped[datetime] = mapped_column(default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column()
    status: Mapped[ScanStatus] = mapped_column(_enum(ScanStatus), default=ScanStatus.RUNNING)
    items_found: Mapped[int] = mapped_column(Integer, default=0)
    items_new: Mapped[int] = mapped_column(Integer, default=0)
    items_updated: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text)

    source: Mapped[Source] = relationship(back_populates="scan_runs")


# --------------------------------------------------------------------------- #
# Fırsatlar
# --------------------------------------------------------------------------- #


class Opportunity(TimestampMixin, Base):
    __tablename__ = "opportunities"
    __table_args__ = (
        # Aynı ilanın aynı dönemi bir kez tutulur. Dönem ayrı tutulduğu için
        # farklı yıllardaki aynı isimli etkinlikler birleşmez.
        UniqueConstraint("dedup_key", name="uq_opportunity_dedup_key"),
        Index("ix_opportunity_status_category", "status", "category"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(500))
    normalized_title: Mapped[str] = mapped_column(String(500), index=True)
    organization: Mapped[str | None] = mapped_column(String(300))
    category: Mapped[OpportunityCategory] = mapped_column(_enum(OpportunityCategory), default=OpportunityCategory.OTHER)
    subcategory: Mapped[str | None] = mapped_column(String(100))  # hackathon, datathon, staj türü...
    description: Mapped[str | None] = mapped_column(Text)
    # Dönem etiketi, ör. "2026", "2026-bahar". Bilinmiyorsa None.
    period: Mapped[str | None] = mapped_column(String(50))
    dedup_key: Mapped[str] = mapped_column(String(64))

    status: Mapped[OpportunityStatus] = mapped_column(_enum(OpportunityStatus), default=OpportunityStatus.UNKNOWN)
    verification: Mapped[VerificationStatus] = mapped_column(_enum(VerificationStatus), default=VerificationStatus.UNVERIFIED)
    verification_note: Mapped[str | None] = mapped_column(Text)

    city: Mapped[str | None] = mapped_column(String(100))
    country: Mapped[str | None] = mapped_column(String(100))
    participation_mode: Mapped[ParticipationMode] = mapped_column(_enum(ParticipationMode), default=ParticipationMode.UNKNOWN)
    team_required: Mapped[bool | None] = mapped_column(Boolean)  # None = bilinmiyor
    team_size_min: Mapped[int | None] = mapped_column(Integer)
    team_size_max: Mapped[int | None] = mapped_column(Integer)

    support_type: Mapped[SupportType] = mapped_column(_enum(SupportType), default=SupportType.UNKNOWN)
    support_amount: Mapped[float | None] = mapped_column(Float)
    support_currency: Mapped[str | None] = mapped_column(String(10))
    reward_description: Mapped[str | None] = mapped_column(Text)
    requires_company: Mapped[bool | None] = mapped_column(Boolean)
    accepts_students: Mapped[bool | None] = mapped_column(Boolean)
    startup_stage: Mapped[str | None] = mapped_column(String(100))
    program_duration: Mapped[str | None] = mapped_column(String(100))

    application_url: Mapped[str | None] = mapped_column(String(1000))
    official_url: Mapped[str | None] = mapped_column(String(1000))

    first_seen_at: Mapped[datetime] = mapped_column(default=utcnow)
    last_checked_at: Mapped[datetime] = mapped_column(default=utcnow)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    sources: Mapped[list[OpportunitySource]] = relationship(back_populates="opportunity", cascade="all, delete-orphan")
    dates: Mapped[list[OpportunityDate]] = relationship(back_populates="opportunity", cascade="all, delete-orphan")
    requirements: Mapped[list[OpportunityRequirement]] = relationship(back_populates="opportunity", cascade="all, delete-orphan")
    matches: Mapped[list[OpportunityMatch]] = relationship(back_populates="opportunity", cascade="all, delete-orphan")
    applications: Mapped[list[Application]] = relationship(back_populates="opportunity")

    def current_date(self, date_type: DateType) -> OpportunityDate | None:
        """Belirtilen türdeki geçerli (yerini başkasına bırakmamış) tarih."""
        current = [d for d in self.dates if d.date_type == date_type and d.superseded_at is None]
        return max(current, key=lambda d: d.recorded_at) if current else None

    def current_date_obj(self, date_type: DateType = DateType.APPLICATION_DEADLINE) -> OpportunityDate | None:
        return self.current_date(date_type)

    @property
    def deadline(self) -> date | None:
        d = self.current_date(DateType.APPLICATION_DEADLINE)
        return d.value if d else None


class OpportunitySource(Base):
    """Fırsat-kaynak ilişkisi. Birleştirmede bütün kaynak bağlantıları korunur."""

    __tablename__ = "opportunity_sources"
    __table_args__ = (UniqueConstraint("opportunity_id", "url"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id", ondelete="CASCADE"), index=True)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("sources.id", ondelete="SET NULL"))
    url: Mapped[str] = mapped_column(String(1000))
    external_id: Mapped[str | None] = mapped_column(String(300))
    is_official: Mapped[bool] = mapped_column(Boolean, default=False)
    raw_title: Mapped[str | None] = mapped_column(String(500))
    content_hash: Mapped[str | None] = mapped_column(String(64))
    first_seen_at: Mapped[datetime] = mapped_column(default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(default=utcnow)

    opportunity: Mapped[Opportunity] = relationship(back_populates="sources")
    source: Mapped[Source | None] = relationship()


class OpportunityDate(Base):
    """Bir fırsata ait tarih + kanıtı. Değişikliklerde eski satır saklanır."""

    __tablename__ = "opportunity_dates"
    __table_args__ = (Index("ix_opportunity_dates_lookup", "opportunity_id", "date_type", "superseded_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id", ondelete="CASCADE"))
    date_type: Mapped[DateType] = mapped_column(_enum(DateType))
    value: Mapped[date] = mapped_column(Date)
    # Saat biliniyorsa (ör. 23:59 TSİ), UTC olarak.
    value_datetime: Mapped[datetime | None] = mapped_column()
    source_url: Mapped[str | None] = mapped_column(String(1000))
    evidence: Mapped[str | None] = mapped_column(Text)  # kaynak metinden alıntı
    is_official: Mapped[bool] = mapped_column(Boolean, default=False)
    confidence: Mapped[Confidence] = mapped_column(_enum(Confidence), default=Confidence.LOW)
    verified_at: Mapped[datetime | None] = mapped_column()
    recorded_at: Mapped[datetime] = mapped_column(default=utcnow)
    superseded_at: Mapped[datetime | None] = mapped_column()

    opportunity: Mapped[Opportunity] = relationship(back_populates="dates")


class OpportunityRequirement(Base):
    __tablename__ = "opportunity_requirements"

    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id", ondelete="CASCADE"), index=True)
    # department, grade, graduation, skill, english, citizenship, location,
    # work_mode, duration, mandatory_internship, age, team, other
    requirement_type: Mapped[str] = mapped_column(String(50))
    value: Mapped[str] = mapped_column(Text)
    is_mandatory: Mapped[bool | None] = mapped_column(Boolean)
    evidence: Mapped[str | None] = mapped_column(Text)
    extracted_by: Mapped[str] = mapped_column(String(50), default="rule")  # rule / llm / manual

    opportunity: Mapped[Opportunity] = relationship(back_populates="requirements")


class OpportunityMatch(TimestampMixin, Base):
    __tablename__ = "opportunity_matches"
    __table_args__ = (UniqueConstraint("opportunity_id", "user_id", "project_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # None ise kullanıcı geneli eşleşme; doluysa proje bazlı eşleşme.
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    score: Mapped[float] = mapped_column(Float)
    score_breakdown: Mapped[dict] = mapped_column(JSON, default=dict)
    reasons: Mapped[list[str]] = mapped_column(JSON, default=list)
    gaps: Mapped[list[str]] = mapped_column(JSON, default=list)
    # Zorunlu şart ihlalleri puandan bağımsız gösterilir.
    hard_blockers: Mapped[list[str]] = mapped_column(JSON, default=list)
    recommendation: Mapped[str | None] = mapped_column(Text)
    related_project_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    method: Mapped[str] = mapped_column(String(50), default="rule")
    model_version: Mapped[str | None] = mapped_column(String(50))

    opportunity: Mapped[Opportunity] = relationship(back_populates="matches")


# --------------------------------------------------------------------------- #
# Geçmiş dönemler ve tahminler
# --------------------------------------------------------------------------- #


class HistoricalEvent(Base):
    __tablename__ = "historical_events"
    __table_args__ = (UniqueConstraint("program_key", "period"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    program_key: Mapped[str] = mapped_column(String(200), index=True)  # ör. "tubitak-2209-a"
    program_name: Mapped[str] = mapped_column(String(300))
    period: Mapped[str] = mapped_column(String(50))
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id", ondelete="SET NULL"))
    application_start: Mapped[date | None] = mapped_column(Date)
    application_deadline: Mapped[date | None] = mapped_column(Date)
    event_date: Mapped[date | None] = mapped_column(Date)
    was_cancelled: Mapped[bool] = mapped_column(Boolean, default=False)
    was_postponed: Mapped[bool] = mapped_column(Boolean, default=False)
    source_url: Mapped[str | None] = mapped_column(String(1000))
    recorded_at: Mapped[datetime] = mapped_column(default=utcnow)


class Prediction(TimestampMixin, Base):
    """Geçmiş dönemlere dayalı tahmin. Resmî tarih DEĞİLDİR."""

    __tablename__ = "predictions"

    id: Mapped[int] = mapped_column(primary_key=True)
    program_key: Mapped[str] = mapped_column(String(200), index=True)
    program_name: Mapped[str] = mapped_column(String(300))
    target_period: Mapped[str | None] = mapped_column(String(50))
    predicted_start: Mapped[date] = mapped_column(Date)
    predicted_end: Mapped[date] = mapped_column(Date)
    date_type: Mapped[DateType] = mapped_column(_enum(DateType), default=DateType.APPLICATION_START)
    confidence: Mapped[Confidence] = mapped_column(_enum(Confidence))
    history_count: Mapped[int] = mapped_column(Integer)
    history_sources: Mapped[list[str]] = mapped_column(JSON, default=list)
    preparation_tasks: Mapped[list[str]] = mapped_column(JSON, default=list)
    disclaimer: Mapped[str] = mapped_column(
        Text, default="Tahmin: Geçmiş dönemlere dayalıdır. Resmî başvuru tarihi değildir."
    )
    last_verified_at: Mapped[datetime | None] = mapped_column()
    # Gerçekleşen tarih öğrenilince doğruluk ölçümü için doldurulur.
    actual_date: Mapped[date | None] = mapped_column(Date)
    error_days: Mapped[int | None] = mapped_column(Integer)
    resolved_opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id", ondelete="SET NULL"))


# --------------------------------------------------------------------------- #
# Başvurular, görevler, hatırlatmalar, bildirimler
# --------------------------------------------------------------------------- #


class Application(TimestampMixin, Base):
    __tablename__ = "applications"
    __table_args__ = (UniqueConstraint("user_id", "opportunity_id", "project_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"))
    status: Mapped[ApplicationStatus] = mapped_column(_enum(ApplicationStatus), default=ApplicationStatus.DISCOVERED)
    # "Başvuru yapıldı" yalnızca kullanıcı onayıyla işaretlenir.
    submitted_confirmed_by_user: Mapped[bool] = mapped_column(Boolean, default=False)
    submitted_at: Mapped[datetime | None] = mapped_column()
    notes: Mapped[str | None] = mapped_column(Text)
    status_history: Mapped[list[dict]] = mapped_column(JSON, default=list)

    opportunity: Mapped[Opportunity] = relationship(back_populates="applications")
    tasks: Mapped[list[Task]] = relationship(back_populates="application", cascade="all, delete-orphan",
                                             order_by="Task.position")


class Task(TimestampMixin, Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    prediction_id: Mapped[int | None] = mapped_column(ForeignKey("predictions.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    due_date: Mapped[date | None] = mapped_column(Date)
    is_done: Mapped[bool] = mapped_column(Boolean, default=False)
    done_at: Mapped[datetime | None] = mapped_column()
    position: Mapped[int] = mapped_column(Integer, default=0)

    application: Mapped[Application | None] = relationship(back_populates="tasks")


class Reminder(TimestampMixin, Base):
    __tablename__ = "reminders"
    __table_args__ = (
        # Aynı fırsat için aynı türde hatırlatma bir kez planlanır.
        UniqueConstraint("opportunity_id", "reminder_type", "remind_at", name="uq_reminder_once"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id", ondelete="CASCADE"), index=True)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    prediction_id: Mapped[int | None] = mapped_column(ForeignKey("predictions.id", ondelete="CASCADE"))
    reminder_type: Mapped[NotificationType] = mapped_column(_enum(NotificationType))
    remind_at: Mapped[datetime] = mapped_column(index=True)
    is_sent: Mapped[bool] = mapped_column(Boolean, default=False)
    sent_at: Mapped[datetime | None] = mapped_column()
    is_cancelled: Mapped[bool] = mapped_column(Boolean, default=False)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        # Aynı ilan için aynı bildirim tekrar gönderilmez.
        UniqueConstraint("dedup_key", name="uq_notification_dedup"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    notification_type: Mapped[NotificationType] = mapped_column(_enum(NotificationType))
    priority: Mapped[NotificationPriority] = mapped_column(_enum(NotificationPriority), default=NotificationPriority.LOW)
    title: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text)
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id", ondelete="SET NULL"), index=True)
    reminder_id: Mapped[int | None] = mapped_column(ForeignKey("reminders.id", ondelete="SET NULL"))
    dedup_key: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    delivered_at: Mapped[datetime | None] = mapped_column()
    delivery_error: Mapped[str | None] = mapped_column(Text)
    read_at: Mapped[datetime | None] = mapped_column()
    suppressed_reason: Mapped[str | None] = mapped_column(String(200))  # sessiz saat, günlük sınır...


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[object] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class SchemaVersion(Base):
    __tablename__ = "schema_version"

    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(Integer)
    applied_at: Mapped[datetime] = mapped_column(default=utcnow)
