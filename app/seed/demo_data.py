"""Arayüzü denemek için DEMO kayıtlar.

Bunlar gerçek ilan DEĞİLDİR. Hepsi `is_demo=True` ile işaretlenir, başlıkları
"[DEMO]" ile görünür ve bağlantıları ayrılmış `.invalid` alan adını kullanır.
Yalnızca `python main.py demo` komutuyla eklenir; `python main.py demo --remove`
ile silinir.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.database.dto import DateEvidence, OpportunityData
from app.database.models import (
    Confidence, DateType, Opportunity, OpportunityCategory as C, OpportunityStatus as S,
    ParticipationMode, SupportType,
)
from app.database.repository import OpportunityRepository

DEMO_URL = "https://demo.invalid/"


def _items(today: date) -> list[OpportunityData]:
    def dl(days: int, official: bool = True) -> list[DateEvidence]:
        return [DateEvidence(DateType.APPLICATION_DEADLINE, today + timedelta(days=days), official,
                             Confidence.HIGH if official else Confidence.LOW, DEMO_URL,
                             "Örnek kanıt metni (demo).")]

    return [
        OpportunityData(title="Örnek Yapay Zekâ Hackathonu", organization="Demo Kurum A", category=C.COMPETITION,
                        subcategory="Hackathon", status=S.OPEN, source_url=DEMO_URL + "1", is_official_source=True,
                        participation_mode=ParticipationMode.HYBRID, city="Konya", country="Türkiye",
                        support_type=SupportType.PRIZE, description="Arayüz denemesi için örnek kayıt.",
                        dates=dl(3), is_demo=True),
        OpportunityData(title="Örnek Makine Öğrenmesi Staj Programı", organization="Demo Şirket B",
                        category=C.INTERNSHIP, subcategory="Uzun dönem staj", status=S.OPEN,
                        source_url=DEMO_URL + "2", participation_mode=ParticipationMode.ONSITE,
                        dates=dl(12, official=False), is_demo=True),
        OpportunityData(title="Örnek Girişimcilik Hızlandırma Programı", organization="Demo Vakıf C",
                        category=C.ENTREPRENEURSHIP, status=S.OPEN, source_url=DEMO_URL + "3",
                        is_official_source=True, support_type=SupportType.GRANT, dates=dl(25), is_demo=True),
        OpportunityData(title="Örnek Yaz Okulu", organization="Demo Üniversite D", category=C.EDUCATION,
                        status=S.ANNOUNCED, source_url=DEMO_URL + "4", is_demo=True),
    ]


def load_demo(session: Session, today: date) -> int:
    repo = OpportunityRepository(session)
    return sum(1 for item in _items(today) if repo.upsert(item).created)


def remove_demo(session: Session) -> int:
    ids = list(session.scalars(select(Opportunity.id).where(Opportunity.is_demo.is_(True))))
    if ids:
        session.execute(delete(Opportunity).where(Opportunity.id.in_(ids)))
    return len(ids)
