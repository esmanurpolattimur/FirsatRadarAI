"""Kaynak adaptörlerinin ortak tabanı.

Her adaptör bağımsızdır ve çıktısını ortak `OpportunityData` modeline verir.
Bir ilandaki hata bütün taramayı durdurmaz; `CollectResult.errors` listesine
eklenir ve tarama `partial` olarak kaydedilir.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date

from app.collectors.http_client import PoliteHttpClient
from app.database.dto import DateEvidence, OpportunityData
from app.database.models import DateType
from app.processors.date_extractor import ChosenDate, choose, classify_dates


@dataclass
class CollectResult:
    items: list[OpportunityData] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


class BaseCollector(ABC):
    #: sources.key ile aynı olmalıdır
    key: str = ""
    #: Arayüzde gösterilecek kısa açıklama
    description: str = ""

    def __init__(self, client: PoliteHttpClient, *, max_items: int | None = None) -> None:
        self.client = client
        self.max_items = max_items

    @abstractmethod
    def collect(self) -> CollectResult:
        """Kaynağı tarar. Ağ/erişim hatasında CollectorError fırlatabilir."""

    # ------------------------------------------------------------------ #
    @staticmethod
    def dates_from_text(text: str, source_url: str, *, is_official: bool) -> tuple[list[DateEvidence], list[str]]:
        """Metinden son başvuru ve başlangıç tarihlerini kanıtlarıyla çıkarır.

        Aynı türde birden fazla farklı tarih varsa (ör. çok dönemli çağrı takvimi
        tablosu) hiçbiri seçilmez: yanlış tarih göstermek, tarih göstermemekten
        daha zararlıdır. Bu durumda kullanıcıya gösterilecek bir not döner.
        """
        cands = classify_dates(text)
        out: list[DateEvidence] = []
        notes: list[str] = []
        labels = {DateType.APPLICATION_DEADLINE: "son başvuru", DateType.APPLICATION_START: "başvuru başlangıç"}
        for dt in (DateType.APPLICATION_DEADLINE, DateType.APPLICATION_START):
            chosen: ChosenDate | None = choose(cands, dt)
            if chosen is None:
                continue
            if chosen.ambiguous:
                values = sorted({c.value for c in cands if c.date_type == dt})
                notes.append(f"Duyuruda birden fazla {labels[dt]} tarihi geçiyor ("
                             + ", ".join(v.strftime("%d.%m.%Y") for v in values)
                             + "); tarih otomatik belirlenmedi, resmî sayfadan kontrol edin.")
                continue
            out.append(DateEvidence(dt, chosen.value, is_official, chosen.confidence, source_url, chosen.evidence))
        return out, notes

    @staticmethod
    def period_from(*texts: str | None, fallback: date | None = None) -> str | None:
        """Başlık/metindeki yıl (2000-2099). Yoksa son başvuru yılı veya None."""
        import re

        for t in texts:
            if t:
                m = re.search(r"\b(20\d\d)\b", t)
                if m:
                    return m.group(1)
        return str(fallback.year) if fallback else None
