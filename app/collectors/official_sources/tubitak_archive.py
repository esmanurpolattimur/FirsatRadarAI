"""TÜBİTAK duyuru arşivi → geçmiş dönem kayıtları (bölüm 7.1).

Liste sayfalarındaki "… Çağrısı Açıldı / Yayınlandı / Başladı" duyurularının
yayın tarihi, o dönemin resmî açılış tarihi olarak kaydedilir. Detay sayfasına
girilmez (yıllar geriye 100+ sayfa: yalnızca liste istekleri).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from app.ai.program_key import is_opening_announcement, period_of, program_key
from app.collectors.http_client import PoliteHttpClient
from app.collectors.official_sources.tubitak import LIST_URL, parse_list


@dataclass
class HistoryRecord:
    program_key: str
    program_name: str
    period: str
    application_start: date
    source_url: str


@dataclass
class ArchiveResult:
    records: list[HistoryRecord]
    pages: int
    oldest: date | None
    errors: list[str]


def records_from_entries(entries: list[dict]) -> list[HistoryRecord]:
    out = []
    for e in entries:
        if not e.get("published") or not is_opening_announcement(e["title"]):
            continue
        published = date.fromisoformat(e["published"])
        key = program_key(e["title"], "TÜBİTAK")
        if key is None:
            continue
        out.append(HistoryRecord(key, e["title"], period_of(e["title"], published.year), published, e["url"]))
    return out


def collect_archive(client: PoliteHttpClient, *, since: date, max_pages: int = 200,
                    known_urls: set[str] | None = None) -> ArchiveResult:
    """Arşivi yeniden eskiye tarar; `since` tarihinden eskiye inince veya bilinen
    kayıtlara ulaşınca (artımlı güncelleme) durur."""
    records: list[HistoryRecord] = []
    errors: list[str] = []
    oldest = None
    pages = 0
    known_urls = known_urls or set()
    for page in range(max_pages):
        try:
            entries = parse_list(client.get(LIST_URL, params={"page": page} if page else None).text)
        except Exception as e:  # noqa: BLE001 - kısmi arşiv yine de kullanılabilir
            errors.append(f"Sayfa {page}: {e}")
            break
        pages += 1  # yalnızca başarıyla okunan sayfalar sayılır
        if not entries:
            break
        batch = records_from_entries(entries)
        records.extend(r for r in batch if r.source_url not in known_urls)
        dates = [date.fromisoformat(e["published"]) for e in entries if e.get("published")]
        if dates:
            oldest = min(dates)
        # Artımlı mod: bu sayfadaki açılış duyurularının hepsi zaten biliniyorsa daha eskisine inmeye gerek yok.
        if known_urls and batch and all(r.source_url in known_urls for r in batch):
            break
        if oldest and oldest < since:
            break
    return ArchiveResult(records, pages, oldest, errors)
