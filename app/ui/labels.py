"""Veri değerlerinin Türkçe etiketleri ve renkleri."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.database.models import (
    AccessMethod, ApplicationStatus, Confidence, DateType, OpportunityCategory,
    OpportunityStatus, ParticipationMode, SkillLevel, SupportType, TrustLevel, VerificationStatus,
)
from app.ui import theme as t

CATEGORY = {
    OpportunityCategory.COMPETITION: "Yarışma / Hackathon",
    OpportunityCategory.INTERNSHIP: "Staj / Kariyer",
    OpportunityCategory.ENTREPRENEURSHIP: "Girişimcilik",
    OpportunityCategory.RESEARCH_GRANT: "Proje desteği",
    OpportunityCategory.EDUCATION: "Eğitim / Akademi",
    OpportunityCategory.SCHOLARSHIP: "Burs",
    OpportunityCategory.RESEARCH: "Araştırma",
    OpportunityCategory.EVENT: "Etkinlik",
    OpportunityCategory.OTHER: "Diğer",
}

STATUS = {
    OpportunityStatus.ANNOUNCED: ("Duyuruldu", t.BLUE),
    OpportunityStatus.UPCOMING: ("Yakında açılacak", t.BLUE),
    OpportunityStatus.OPEN: ("Açık", t.GREEN),
    OpportunityStatus.CLOSING_SOON: ("Kapanmak üzere", t.AMBER),
    OpportunityStatus.CLOSED: ("Kapandı", t.GRAY),
    OpportunityStatus.POSTPONED: ("Ertelendi", t.AMBER),
    OpportunityStatus.CANCELLED: ("İptal", t.RED),
    OpportunityStatus.UNKNOWN: ("Bilinmiyor", t.GRAY),
    OpportunityStatus.PREDICTED: ("Tahmin", t.PURPLE),
}

VERIFICATION = {
    VerificationStatus.VERIFIED_OFFICIAL: ("Resmî kaynak", t.GREEN),
    VerificationStatus.SECONDARY_SOURCE: ("İkincil kaynak", t.BLUE),
    VerificationStatus.UNVERIFIED: ("Doğrulanmadı", t.GRAY),
    VerificationStatus.SUSPICIOUS: ("Şüpheli", t.RED),
    VerificationStatus.DEMO: ("DEMO", t.AMBER),
}

APPLICATION = {
    ApplicationStatus.DISCOVERED: "Keşfedildi",
    ApplicationStatus.REVIEWING: "İnceleniyor",
    ApplicationStatus.ELIGIBLE: "Başvuruya uygun",
    ApplicationStatus.PREPARING: "Hazırlanıyor",
    ApplicationStatus.SUBMITTED: "Başvuru yapıldı",
    ApplicationStatus.ACCEPTED: "Kabul edildi",
    ApplicationStatus.REJECTED: "Reddedildi",
    ApplicationStatus.COMPLETED: "Tamamlandı",
    ApplicationStatus.WITHDRAWN: "Vazgeçildi",
}

DATE_TYPE = {
    DateType.APPLICATION_START: "Başvuru başlangıcı",
    DateType.APPLICATION_DEADLINE: "Son başvuru",
    DateType.EVENT_START: "Etkinlik başlangıcı",
    DateType.EVENT_END: "Etkinlik bitişi",
    DateType.RESULT_ANNOUNCEMENT: "Sonuç duyurusu",
    DateType.PROGRAM_START: "Program başlangıcı",
    DateType.OTHER: "Diğer",
}

CONFIDENCE = {Confidence.LOW: "Düşük", Confidence.MEDIUM: "Orta", Confidence.HIGH: "Yüksek"}
SKILL_LEVEL = {SkillLevel.BEGINNER: "Başlangıç", SkillLevel.INTERMEDIATE: "Orta", SkillLevel.ADVANCED: "İleri"}
PARTICIPATION = {ParticipationMode.ONLINE: "Çevrim içi", ParticipationMode.ONSITE: "Fiziksel",
                 ParticipationMode.HYBRID: "Hibrit", ParticipationMode.UNKNOWN: "Bilinmiyor"}
SUPPORT = {SupportType.GRANT: "Hibe", SupportType.INVESTMENT: "Yatırım", SupportType.PRIZE: "Ödül",
           SupportType.TRAINING: "Eğitim", SupportType.SALARY: "Ücret", SupportType.MIXED: "Karma",
           SupportType.NONE: "Yok", SupportType.UNKNOWN: "Bilinmiyor"}
ACCESS = {AccessMethod.API: "API", AccessMethod.RSS: "RSS", AccessMethod.OFFICIAL_PAGE: "Resmî sayfa",
          AccessMethod.SCRAPING: "Web tarama", AccessMethod.EMAIL: "E-posta", AccessMethod.MANUAL: "Manuel"}
TRUST = {TrustLevel.OFFICIAL: "Resmî", TrustLevel.TRUSTED: "Güvenilir", TrustLevel.COMMUNITY: "Topluluk",
         TrustLevel.UNKNOWN: "Bilinmiyor"}

_MONTHS = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]


def fmt_date(d: date | None) -> str:
    return f"{d.day} {_MONTHS[d.month - 1]} {d.year}" if d else "—"


def fmt_datetime(dt: datetime | None, tz: str = "Europe/Istanbul") -> str:
    if dt is None:
        return "—"
    local = dt.astimezone(ZoneInfo(tz))
    return f"{fmt_date(local.date())} {local:%H:%M}"


def days_left_text(d: date | None, today: date) -> str:
    if d is None:
        return "Tarih bilinmiyor"
    n = (d - today).days
    if n < 0:
        return "Süresi doldu"
    if n == 0:
        return "Son gün bugün"
    return f"{n} gün kaldı"
