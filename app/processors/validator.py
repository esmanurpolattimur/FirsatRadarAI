"""Toplanan ilanların tutarlılık kontrolü (bölüm 5, adım 7-8).

Mantıksız tarihler (ör. 3 yıldan uzak) kayıttan çıkarılır ve uyarı üretilir;
tarih uydurulmaz veya düzeltilmeye çalışılmaz.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from app.database.dto import OpportunityData
from app.database.models import DateType, OpportunityCategory
from app.processors.classifier import classify
from app.processors.cleaner import normalize_whitespace, truncate

MAX_FUTURE_DAYS = 3 * 365
MAX_PAST_DAYS = 3 * 365


@dataclass
class ValidationReport:
    ok: bool
    warnings: list[str] = field(default_factory=list)
    suspicious: str | None = None


def validate(item: OpportunityData, today: date) -> ValidationReport:
    report = ValidationReport(ok=True)
    item.title = normalize_whitespace(item.title)
    if len(item.title) < 4:
        return ValidationReport(ok=False, warnings=[f"Başlık çok kısa: {item.title!r}"])
    item.description = truncate(normalize_whitespace(item.description or ""), 2000)

    if item.category == OpportunityCategory.OTHER:
        item.category, sub = classify(item.title, item.description)
        item.subcategory = item.subcategory or sub

    kept = []
    for d in item.dates:
        delta = (d.value - today).days
        if delta > MAX_FUTURE_DAYS or delta < -MAX_PAST_DAYS:
            report.warnings.append(f"Mantıksız tarih atlandı ({d.date_type.value}: {d.value}).")
            continue
        kept.append(d)
    item.dates = kept

    start = next((d.value for d in kept if d.date_type == DateType.APPLICATION_START), None)
    end = next((d.value for d in kept if d.date_type == DateType.APPLICATION_DEADLINE), None)
    if start and end and start > end:
        report.suspicious = f"Başvuru başlangıcı ({start}) son tarihten ({end}) sonra görünüyor."
        report.warnings.append(report.suspicious)
    return report
