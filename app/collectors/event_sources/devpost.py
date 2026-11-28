"""Devpost hackathon listesi (herkese açık JSON servisi).

Devpost, hackathonların resmî başvuru/gönderim platformu olduğu için buradaki
gönderim tarihleri platform verisi olarak resmî kabul edilir.
"""

from __future__ import annotations

import re

from app.collectors.base_collector import BaseCollector, CollectResult
from app.database.dto import DateEvidence, OpportunityData
from app.database.models import (
    Confidence, DateType, OpportunityCategory, OpportunityStatus, ParticipationMode, SupportType,
)
from app.processors.cleaner import strip_tags
from app.processors.date_extractor import find_dates

API = "https://devpost.com/api/hackathons"
_STATUS = {"open": OpportunityStatus.OPEN, "upcoming": OpportunityStatus.UPCOMING,
           "ended": OpportunityStatus.CLOSED}


class DevpostCollector(BaseCollector):
    key = "devpost"
    description = "Devpost açık ve yaklaşan hackathonlar (JSON servisi)"
    max_pages = 20

    def collect(self) -> CollectResult:
        result = CollectResult()
        page = 1
        while page <= self.max_pages:
            data = self.client.get(API, params={"status[]": ["open", "upcoming"], "page": page},
                                   accept="application/json").json()
            hackathons = data.get("hackathons") or []
            for h in hackathons:
                try:
                    item = self.parse(h)
                    if item:
                        result.items.append(item)
                except Exception as e:  # noqa: BLE001 - tek ilan hatası taramayı durdurmaz
                    result.errors.append(f"Devpost ilanı işlenemedi ({h.get('id')}): {e}")
                if self.max_items and len(result.items) >= self.max_items:
                    return result
            meta = data.get("meta") or {}
            if not hackathons or page * int(meta.get("per_page") or 9) >= int(meta.get("total_count") or 0):
                break
            page += 1
        return result

    @staticmethod
    def parse(h: dict) -> OpportunityData | None:
        title = (h.get("title") or "").strip()
        url = h.get("url")
        if not title or not url:
            return None
        if h.get("invite_only"):
            return None  # davetle katılım: genel kullanıcıya açık değil
        period_text = h.get("submission_period_dates") or ""
        found = [d for d, _, _ in find_dates(period_text)]
        dates = []
        evidence = f"Devpost gönderim dönemi: {period_text}"
        if len(found) >= 2:
            dates.append(DateEvidence(DateType.APPLICATION_START, found[0], True, Confidence.HIGH, url, evidence))
            dates.append(DateEvidence(DateType.APPLICATION_DEADLINE, found[-1], True, Confidence.HIGH, url, evidence))
        elif len(found) == 1:
            dates.append(DateEvidence(DateType.APPLICATION_DEADLINE, found[0], True, Confidence.MEDIUM, url, evidence))

        loc = (h.get("displayed_location") or {}).get("location") or ""
        online = loc.strip().lower() == "online"
        themes = [t.get("name") for t in h.get("themes") or [] if t.get("name")]
        prize_text = strip_tags(h.get("prize_amount"))
        amount = None
        m = re.search(r"([\d.,]+)", prize_text.replace(",", ""))
        if m:
            try:
                amount = float(m.group(1))
            except ValueError:
                amount = None
        currency = next((code for sym, code in (("$", "USD"), ("€", "EUR"), ("£", "GBP"), ("₹", "INR"),
                                                 ("₺", "TRY"), ("¥", "JPY")) if sym in prize_text), None)

        # Not: kayıtlı katılımcı sayısı her taramada değiştiği için saklanmaz; aksi halde
        # her tarama ilanı "güncellendi" sayar ve gereksiz bildirim üretir.
        description = "Temalar: " + ", ".join(themes) if themes else None

        return OpportunityData(
            title=title,
            source_url=url,
            official_url=url,
            application_url=h.get("start_a_submission_url") or url,
            organization=h.get("organization_name") or None,
            category=OpportunityCategory.COMPETITION,
            subcategory="Hackathon",
            description=description,
            period=str(found[-1].year) if found else None,
            status=_STATUS.get(h.get("open_state") or "", OpportunityStatus.UNKNOWN),
            is_official_source=True,
            external_id=f"devpost:{h.get('id')}",
            participation_mode=ParticipationMode.ONLINE if online else (
                ParticipationMode.ONSITE if loc else ParticipationMode.UNKNOWN),
            city=None if online or not loc else loc,
            support_type=SupportType.PRIZE if amount else SupportType.UNKNOWN,
            support_amount=amount or None,
            support_currency=currency if amount else None,
            reward_description=prize_text or None,
            dates=dates,
        )
