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


def build_ics(uid: str, title: str, deadline: date, url: str | None, description: str | None = None) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    desc = (description or "") + (f"\nResmî ilan: {url}" if url else "") + \
        "\nFırsatRadar AI tarafından oluşturuldu. Tarihi resmî kaynaktan doğrulayın."
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:-//{config.APP_ID}//TR", "CALSCALE:GREGORIAN",
        "BEGIN:VEVENT", f"UID:{uid}@{config.APP_ID.lower()}", f"DTSTAMP:{stamp}",
        f"DTSTART;VALUE=DATE:{deadline:%Y%m%d}", f"DTEND;VALUE=DATE:{deadline + timedelta(days=1):%Y%m%d}",
        f"SUMMARY:{_escape('Son başvuru: ' + title)}", f"DESCRIPTION:{_escape(desc.strip())}",
    ]
    if url:
        lines.append(f"URL:{url}")
    lines += ["BEGIN:VALARM", "ACTION:DISPLAY", "TRIGGER:-P1D", f"DESCRIPTION:{_escape('Yarın son gün: ' + title)}",
              "END:VALARM", "END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"


def write_ics(opportunity_id: int, title: str, deadline: date, url: str | None,
              description: str | None = None, directory: Path | None = None) -> Path:
    directory = directory or (config.EXPORTS_DIR / "calendar")
    directory.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower())[:40].strip("-") or "firsat"
    path = directory / f"{opportunity_id}-{slug}.ics"
    path.write_text(build_ics(f"opp-{opportunity_id}-{deadline:%Y%m%d}", title, deadline, url, description),
                    encoding="utf-8", newline="")
    return path
