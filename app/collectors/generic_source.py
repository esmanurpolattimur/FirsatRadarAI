"""Kullanıcının elle eklediği bağlantılar.

Sayfa başlığı, açıklaması ve metindeki tarihler çıkarılır. Bağlantı, kayıtlı
resmî bir kaynağın alan adındaysa tarihler resmî sayılır; değilse
"doğrulanmadı" olarak kaydedilir.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from app.collectors.base_collector import BaseCollector, CollectResult
from app.collectors.http_client import CollectorError, PoliteHttpClient
from app.database.dto import OpportunityData
from app.database.models import DateType, OpportunityStatus
from app.processors.classifier import classify
from app.processors.cleaner import html_to_text, normalize_whitespace, truncate


def _host(url: str) -> str:
    return urlsplit(url).netloc.lower().removeprefix("www.")


class ManualLinkCollector(BaseCollector):
    key = "manual"
    description = "Kullanıcının eklediği bağlantı"

    def __init__(self, client: PoliteHttpClient, url: str, official_hosts: set[str] | None = None) -> None:
        super().__init__(client)
        self.url = url.strip()
        self.official_hosts = {h.removeprefix("www.") for h in (official_hosts or set())}

    def collect(self) -> CollectResult:
        if urlsplit(self.url).scheme not in ("http", "https"):
            raise CollectorError("Bağlantı http:// veya https:// ile başlamalıdır.")
        resp = self.client.get(self.url)
        if "html" not in resp.content_type.lower() and "<html" not in resp.text[:500].lower():
            raise CollectorError("Bu bağlantı bir web sayfası değil (ör. PDF). Şimdilik yalnızca web sayfaları okunabiliyor.")
        return CollectResult(items=[self.build(resp.url, resp.text)])

    def build(self, final_url: str, html: str) -> OpportunityData:
        soup = BeautifulSoup(html, "html.parser")

        def meta(*names: str) -> str | None:
            for n in names:
                tag = soup.find("meta", attrs={"property": n}) or soup.find("meta", attrs={"name": n})
                if tag and tag.get("content"):
                    return normalize_whitespace(tag["content"])
            return None

        h1 = soup.find("h1")
        title = meta("og:title") or (normalize_whitespace(h1.get_text(" ", strip=True)) if h1 else None) \
            or (normalize_whitespace(soup.title.string) if soup.title and soup.title.string else None)
        if not title:
            raise CollectorError("Sayfada başlık bulunamadı.")
        text = html_to_text(html)
        description = meta("og:description", "description") or truncate(text, 600)
        official = _host(final_url) in self.official_hosts
        dates, notes = self.dates_from_text(text, final_url, is_official=official)
        category, sub = classify(title, description)
        deadline = next((d.value for d in dates if d.date_type == DateType.APPLICATION_DEADLINE), None)
        site = meta("og:site_name")
        return OpportunityData(
            title=title[:300],
            source_url=final_url,
            official_url=final_url if official else None,
            organization=site,
            category=category,
            subcategory=sub,
            description=truncate(" ".join(notes) + (" " if notes else "") + (description or ""), 1500),
            period=self.period_from(title, fallback=deadline),
            status=OpportunityStatus.OPEN if deadline else OpportunityStatus.UNKNOWN,
            is_official_source=official,
            dates=dates,
        )
