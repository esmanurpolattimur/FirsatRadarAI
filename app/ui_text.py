"""Qt'ye bağımlı olmayan Türkçe tarih biçimlendirme (arayüz ve komut satırı ortak kullanır)."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

_MONTHS = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]


def fmt_date(d: date | None) -> str:
    return f"{d.day} {_MONTHS[d.month - 1]} {d.year}" if d else "—"


def fmt_datetime(dt: datetime | None, tz: str = "Europe/Istanbul") -> str:
    if dt is None:
        return "—"
    local = dt.astimezone(ZoneInfo(tz))
    return f"{fmt_date(local.date())} {local:%H:%M}"
