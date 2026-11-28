"""TÜBİTAK duyuruları (resmî kaynak).

Duyuru listesinden çağrı/başvuru/burs/yarışma içeren duyurular seçilir, her
birinin detay sayfasından tarih ve açıklama çıkarılır. Sonuç, istatistik,
etkinlik haberi gibi başvuru içermeyen duyurular atlanır.
"""

from __future__ import annotations

from urllib.parse import urljoin

from bs4 import BeautifulSoup

from app.collectors.base_collector import BaseCollector, CollectResult
from app.collectors.http_client import CollectorError
from app.database.dto import OpportunityData
from app.database.models import DateType, OpportunityCategory, OpportunityStatus
from app.processors.classifier import classify
from app.processors.cleaner import html_to_text, normalize_whitespace, truncate
from app.processors.normalizer import normalize_text

BASE = "https://tubitak.gov.tr"
LIST_URL = f"{BASE}/tr/duyuru"

_INCLUDE = ("cagri", "basvuru", "burs", "yarisma", "destek", "program", "odul", "hibe", "acildi", "yayinlandi")
_EXCLUDE = ("sonuc", "kazanan", "toren", "istatistik", "vefat", "anma", "taziye", "ziyaret", "imzalandi",
            "bilgilendirme toplantisi", "webinar", "etkinligi gerceklestirildi", "tamamlandi")


def is_relevant(title: str) -> bool:
    t = normalize_text(title)
    return any(w in t for w in _INCLUDE) and not any(w in t for w in _EXCLUDE)


def parse_list(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    out, seen = [], set()
    for row in soup.select(".views-row"):
        link = row.select_one(".views-field-title a[href]")
        if not link:
            continue
        url = urljoin(BASE, link["href"])
        if url in seen:
            continue
        seen.add(url)
        t = row.select_one("time[datetime]")
        summary = row.select_one(".views-field-field-ozet")
        out.append({
            "title": normalize_whitespace(link.get_text(" ", strip=True)),
            "url": url,
            "published": t["datetime"][:10] if t else None,
            "summary": normalize_whitespace(summary.get_text(" ", strip=True)) if summary else "",
        })
    return out


class TubitakCollector(BaseCollector):
    key = "tubitak"
    description = "TÜBİTAK duyuruları: çağrılar, burslar, yarışmalar"
    pages = 2

    def collect(self) -> CollectResult:
        result = CollectResult()
        entries: list[dict] = []
        for page in range(self.pages):
            html = self.client.get(LIST_URL, params={"page": page} if page else None).text
            batch = parse_list(html)
            if not batch:
                if page == 0:
                    raise CollectorError("TÜBİTAK duyuru listesi okunamadı (sayfa yapısı değişmiş olabilir).")
                break
            entries.extend(batch)

        for e in entries:
            if not is_relevant(e["title"]):
                continue
            try:
                detail = self.client.get(e["url"]).text
                result.items.append(self.build(e, detail))
            except CollectorError as err:
                result.errors.append(f"{e['title'][:60]}: {err}")
            except Exception as err:  # noqa: BLE001
                result.errors.append(f"{e['title'][:60]}: işlenemedi ({err})")
            if self.max_items and len(result.items) >= self.max_items:
                break
        return result

    def build(self, entry: dict, detail_html: str) -> OpportunityData:
        text = html_to_text(detail_html)
        # Başlık ve yayın tarihi gövde metninde tekrarlanır; tarih çıkarımında gürültü olmasın diye
        # yalnızca gövdeyi kullan.
        dates, notes = self.dates_from_text(text, entry["url"], is_official=True)
        category, sub = classify(entry["title"], entry["summary"])
        if category == OpportunityCategory.OTHER:
            category, sub = OpportunityCategory.RESEARCH_GRANT, "Destek çağrısı"
        deadline = next((d.value for d in dates if d.date_type == DateType.APPLICATION_DEADLINE), None)
        status = OpportunityStatus.OPEN if deadline else OpportunityStatus.ANNOUNCED
        title_n = normalize_text(entry["title"])
        if "uzatildi" in title_n:
            sub = "Süre uzatma"
        return OpportunityData(
            title=entry["title"],
            source_url=entry["url"],
            official_url=entry["url"],
            organization="TÜBİTAK",
            category=category,
            subcategory=sub,
            description=truncate(" ".join(notes) + (" " if notes else "") + entry["summary"]
                                 + (" — " + text if text else ""), 1500),
            period=self.period_from(entry["title"], fallback=deadline) or (entry["published"] or "")[:4] or None,
            status=status,
            is_official_source=True,
            country="Türkiye",
            dates=dates,
        )
