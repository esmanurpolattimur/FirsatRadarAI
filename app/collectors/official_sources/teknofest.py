"""TEKNOFEST teknoloji yarışmaları listesi (resmî kaynak).

Liste sayfası her yarışmanın başvuru durumunu verir. Başvuru tarihleri
sayfada metin olarak yer almadığı için (takvim görsel olarak yayınlanıyor)
tarih uydurulmaz; tarih alanları boş kalır ve durum kaynaktaki etikete göre
belirlenir.
"""

from __future__ import annotations

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from app.collectors.base_collector import BaseCollector, CollectResult
from app.collectors.http_client import CollectorError
from app.database.dto import OpportunityData
from app.database.models import OpportunityCategory, OpportunityStatus, SupportType
from app.processors.cleaner import normalize_whitespace
from app.processors.normalizer import normalize_text

BASE = "https://www.teknofest.org"
LIST_URL = f"{BASE}/tr/yarismalar/"


def map_status(label: str) -> OpportunityStatus:
    t = normalize_text(label)
    if "tamamlandi" in t or "kapandi" in t or "sona erdi" in t:
        return OpportunityStatus.CLOSED
    if "devam" in t or "acik" in t or "basladi" in t:
        return OpportunityStatus.OPEN
    if "yakinda" in t or "acilacak" in t:
        return OpportunityStatus.UPCOMING
    return OpportunityStatus.UNKNOWN


def parse_list(html: str) -> tuple[list[dict], str | None]:
    soup = BeautifulSoup(html, "html.parser")
    season = None
    for a in soup.find_all("a", href=True):
        m = re.search(r"TF-(20\d\d)", a["href"])
        if m:
            season = m.group(1)
            break
    out, seen = [], set()
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if not re.fullmatch(r"/tr/yarismalar/[a-z0-9-]+/", href) or "takvim" in href:
            continue
        name = a.select_one("span.competition")
        if not name:
            continue
        url = urljoin(BASE, href)
        if url in seen:
            continue
        seen.add(url)
        label = a.select_one("button p")
        out.append({"title": normalize_whitespace(name.get_text(" ", strip=True)), "url": url,
                    "status_label": normalize_whitespace(label.get_text(" ", strip=True)) if label else ""})
    return out, season


class TeknofestCollector(BaseCollector):
    key = "teknofest"
    description = "TEKNOFEST teknoloji yarışmaları ve başvuru durumları"

    def collect(self) -> CollectResult:
        html = self.client.get(LIST_URL).text
        entries, season = parse_list(html)
        if not entries:
            raise CollectorError("TEKNOFEST yarışma listesi okunamadı (sayfa yapısı değişmiş olabilir).")
        result = CollectResult()
        if season is None:
            result.errors.append("Yarışma sezonu (yıl) sayfada bulunamadı; dönem bilgisi boş bırakıldı.")
        for e in entries:
            result.items.append(self.build(e, season))
            if self.max_items and len(result.items) >= self.max_items:
                break
        return result

    @staticmethod
    def build(e: dict, season: str | None) -> OpportunityData:
        status = map_status(e["status_label"])
        title = e["title"]
        return OpportunityData(
            title=title,
            source_url=e["url"],
            official_url=e["url"],
            organization="TEKNOFEST (T3 Vakfı / Sanayi ve Teknoloji Bakanlığı)",
            category=OpportunityCategory.COMPETITION,
            subcategory="Teknoloji yarışması",
            description=f"Kaynaktaki başvuru durumu: {e['status_label'] or 'belirtilmemiş'}."
                        + (f" Sezon: TEKNOFEST {season}." if season else ""),
            period=season,
            status=status,
            is_official_source=True,
            country="Türkiye",
            support_type=SupportType.PRIZE,
        )
