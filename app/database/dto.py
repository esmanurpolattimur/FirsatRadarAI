"""Katmanlar arası veri aktarım nesneleri.

Bütün kaynak adaptörleri çıktılarını `OpportunityData` olarak verir; veritabanı
katmanı yalnızca bu yapıyı bilir.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

from app.database.models import (
    Confidence,
    DateType,
    OpportunityCategory,
    OpportunityStatus,
    ParticipationMode,
    SupportType,
)


@dataclass
class DateEvidence:
    date_type: DateType
    value: date
    is_official: bool
    confidence: Confidence = Confidence.LOW
    source_url: str | None = None
    evidence: str | None = None  # kaynak metinden alıntı
    value_datetime: datetime | None = None


@dataclass
class RequirementData:
    requirement_type: str
    value: str
    is_mandatory: bool | None = None
    evidence: str | None = None
    extracted_by: str = "rule"


@dataclass
class OpportunityData:
    title: str
    source_url: str  # Her fırsatın kaynak bağlantısı zorunludur.
    organization: str | None = None
    category: OpportunityCategory = OpportunityCategory.OTHER
    subcategory: str | None = None
    description: str | None = None
    period: str | None = None
    status: OpportunityStatus = OpportunityStatus.UNKNOWN
    is_official_source: bool = False
    external_id: str | None = None

    city: str | None = None
    country: str | None = None
    participation_mode: ParticipationMode = ParticipationMode.UNKNOWN
    team_required: bool | None = None
    team_size_min: int | None = None
    team_size_max: int | None = None

    support_type: SupportType = SupportType.UNKNOWN
    support_amount: float | None = None
    support_currency: str | None = None
    reward_description: str | None = None
    requires_company: bool | None = None
    accepts_students: bool | None = None
    startup_stage: str | None = None
    program_duration: str | None = None

    application_url: str | None = None
    official_url: str | None = None
    is_demo: bool = False

    dates: list[DateEvidence] = field(default_factory=list)
    requirements: list[RequirementData] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.title or not self.title.strip():
            raise ValueError("Fırsat başlığı boş olamaz.")
        if not self.source_url or not self.source_url.strip():
            raise ValueError("Her fırsatın bir kaynak bağlantısı olmalıdır.")
        if self.status == OpportunityStatus.PREDICTED:
            raise ValueError("Tahminler fırsat olarak değil, predictions tablosuna kaydedilir.")
