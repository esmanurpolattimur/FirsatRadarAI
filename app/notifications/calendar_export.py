"""Son başvuru tarihini takvim dosyası (.ics, RFC 5545) olarak üretir.

Windows'ta dosya açıldığında varsayılan takvim uygulaması (Outlook, Takvim)
etkinliği eklemeyi önerir. Tahmini tarihler takvime eklenmez.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import config


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> str:
    """75 sekizliyi aşan satırları RFC 5545'e göre katlar."""
    out, cur = [], ""
    for ch in line:
        if len((cur + ch).encode("utf-8")) > 74:
            out.append(cur)
            cur = " " + ch
        else:
            cur += ch
    out.append(cur)
    return "\r\n".join(out)


def _event_lines(uid: str, summary: str, day: date, url: str | None, description: str | None,
                 alarm: str | None) -> list[str]:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    desc = (description or "") + (f"\nResmî ilan: {url}" if url else "") + \
        "\nFırsatRadar AI tarafından oluşturuldu. Tarihi resmî kaynaktan doğrulayın."
    lines = ["BEGIN:VEVENT", f"UID:{uid}@{config.APP_ID.lower()}", f"DTSTAMP:{stamp}",
             f"DTSTART;VALUE=DATE:{day:%Y%m%d}", f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}",
             f"SUMMARY:{_escape(summary)}", f"DESCRIPTION:{_escape(desc.strip())}"]
    if url:
        lines.append(f"URL:{url}")
    if alarm:
        lines += ["BEGIN:VALARM", "ACTION:DISPLAY", "TRIGGER:-P1D", f"DESCRIPTION:{_escape(alarm)}", "END:VALARM"]
    lines.append("END:VEVENT")
    return lines


def _wrap(events: list[str]) -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:-//{config.APP_ID}//TR", "CALSCALE:GREGORIAN",
             *events, "END:VCALENDAR"]
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"


def build_ics(uid: str, title: str, deadline: date, url: str | None, description: str | None = None) -> str:
    return _wrap(_event_lines(uid, "Son başvuru: " + title, deadline, url, description, "Yarın son gün: " + title))


def build_calendar(events: list[tuple[str, str, date, str | None, str | None]]) -> str:
    """Birden çok etkinlik: (uid, başlık, tarih, url, açıklama). Her etkinlik 1 gün önce hatırlatır."""
    lines: list[str] = []
    for uid, summary, day, url, desc in events:
        lines += _event_lines(uid, summary, day, url, desc, "Yarın: " + summary)
    return _wrap(lines)


def write_ics(opportunity_id: int, title: str, deadline: date, url: str | None,
              description: str | None = None, directory: Path | None = None) -> Path:
    directory = directory or (config.EXPORTS_DIR / "calendar")
    directory.mkdir(parents=True, exist_ok=True)
    from app.processors.normalizer import normalize_text

    slug = re.sub(r"[^a-z0-9]+", "-", normalize_text(title))[:40].strip("-") or "firsat"
    path = directory / f"{opportunity_id}-{slug}.ics"
    path.write_text(build_ics(f"opp-{opportunity_id}-{deadline:%Y%m%d}", title, deadline, url, description),
                    encoding="utf-8", newline="")
    return path
