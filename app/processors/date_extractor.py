"""Türkçe ve İngilizce metinden tarih çıkarımı.

Çıkarılan her tarih, kaynak metindeki kanıt parçasıyla birlikte döner.
Tarihin türü (son başvuru, başlangıç, etkinlik) yalnızca çevresindeki anahtar
kelimelerden belirlenir; emin olunamayan tarih `OTHER` kalır ve son başvuru
tarihi olarak kullanılmaz. Birden fazla farklı son tarih bulunursa güven
seviyesi düşürülür.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from app.database.models import Confidence, DateType

_TR_MONTHS = {
    "ocak": 1, "oca": 1, "şubat": 2, "şub": 2, "subat": 2, "mart": 3, "mar": 3, "nisan": 4, "nis": 4,
    "mayıs": 5, "mayis": 5, "may": 5, "haziran": 6, "haz": 6, "temmuz": 7, "tem": 7, "ağustos": 8,
    "ağu": 8, "agustos": 8, "eylül": 9, "eyl": 9, "eylul": 9, "ekim": 10, "eki": 10, "kasım": 11,
    "kas": 11, "kasim": 11, "aralık": 12, "ara": 12, "aralik": 12,
}
_EN_MONTHS = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "april": 4, "apr": 4, "june": 6,
    "jun": 6, "july": 7, "jul": 7, "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12,
}
_MONTHS = {**_EN_MONTHS, **_TR_MONTHS}
# İngilizce "Ay Gün, Yıl" yolunda kabul edilen adlar ("mar" ve "may" Türkçe ile ortaktır).
_EN_NAMES = set(_EN_MONTHS) | {"mar", "may"}
_MONTH_RE = "|".join(sorted((re.escape(m) for m in _MONTHS), key=len, reverse=True))

# 13 Ocak 2027 · 13-15 Ocak 2027 · 13 Ocak - 2 Şubat 2027
_DMY_TEXT = re.compile(
    rf"(?<![\w.])(?P<d1>\d{{1,2}})(?:\s*(?P<m1>{_MONTH_RE})\.?)?\s*[-–]\s*(?P<d2>\d{{1,2}})\s+(?P<m2>{_MONTH_RE})\.?,?\s+(?P<y>\d{{4}})"
    rf"|(?<![\w.])(?P<d>\d{{1,2}})\s+(?P<m>{_MONTH_RE})\.?,?\s+(?P<yy>\d{{4}})",
    re.IGNORECASE,
)
# Oct 30, 2026 · Oct 30 - Dec 04, 2026 · Dec 01 - 03, 2026
_MDY_TEXT = re.compile(
    rf"\b(?P<m>{_MONTH_RE})\.?\s+(?P<d>\d{{1,2}})(?:,?\s+(?P<y>\d{{4}}))?\b", re.IGNORECASE)
_NUMERIC = re.compile(r"(?<![\d.])(?P<d>\d{1,2})[./](?P<m>\d{1,2})[./](?P<y>\d{4})(?![\d])")
_ISO = re.compile(r"(?<!\d)(?P<y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})(?!\d)")

# Tek başına son başvuru anlamı taşıyan ifadeler (tarihten hemen önce, aynı ifadede).
_DEADLINE_BEFORE = ("son başvuru", "son basvuru", "son tarih", "başvuru bitiş", "basvuru bitis",
                    "başvuruların kapanış", "basvurularin kapanis", "çağrı kapanış", "cagri kapanis",
                    "deadline", "applications close", "submissions due", "submission deadline", "apply by")
# "… tarihine kadar" yalnızca öncesinde başvuru sözü geçiyorsa son başvurudur
# ("projeler … tarihine kadar tamamlanmalıdır" bir son başvuru tarihi değildir).
_DEADLINE_AFTER = ("kadar", "son gün")
_APPLICATION_WORDS = ("başvuru", "basvuru", "application", "apply", "submission", "kayıt", "kayit", "registration")
_START_BEFORE = ("başvurular başl", "başvuru başl", "açılış", "acilis", "başlangıç", "baslangic", "opens",
                 "open on", "starts", "start date", "registration opens")
_START_AFTER = ("itibaren", "başlay", "başlıyor", "başlamıştır", "açıl")
_EVENT_WORDS = ("etkinlik", "festival", "tarihlerinde", "yarışma günü", "final", "event", "hackathon günü",
                "düzenlenecek", "gerçekleştirilecek")


@dataclass(frozen=True)
class DateCandidate:
    value: date
    date_type: DateType
    evidence: str
    start: int


def _mk(y: int, m: int, d: int) -> date | None:
    try:
        if 2000 <= y <= 2100:
            return date(y, m, d)
    except ValueError:
        return None
    return None


def _month(name: str | None) -> int | None:
    return _MONTHS.get(name.lower().rstrip(".")) if name else None


def find_dates(text: str) -> list[tuple[date, int, int]]:
    """Metindeki bütün tarihleri (değer, başlangıç, bitiş konumu) döner."""
    found: list[tuple[date, int, int]] = []
    taken: list[tuple[int, int]] = []

    def add(d: date | None, s: int, e: int) -> None:
        if d and not any(s < te and e > ts for ts, te in taken):
            found.append((d, s, e))

    for m in _DMY_TEXT.finditer(text):
        if m.group("d1"):
            y = int(m.group("y"))
            m2 = _month(m.group("m2"))
            m1 = _month(m.group("m1")) or m2
            add(_mk(y, m1, int(m.group("d1"))), m.start(), m.start("d2"))
            add(_mk(y, m2, int(m.group("d2"))), m.start("d2"), m.end())
        else:
            add(_mk(int(m.group("yy")), _month(m.group("m")), int(m.group("d"))), m.start(), m.end())
        taken.append((m.start(), m.end()))

    # İngilizce "Oct 30 - Dec 04, 2026": yıl yalnızca sonda olabilir.
    eng = [m for m in _MDY_TEXT.finditer(text) if m.group("m").lower().rstrip(".") in _EN_NAMES
           and not any(m.start() < te and m.end() > ts for ts, te in taken)]
    for i, m in enumerate(eng):
        y = m.group("y")
        if y is None:
            nxt = next((n for n in eng[i + 1:i + 2] if n.group("y") and n.start() - m.end() < 6), None)
            if nxt is None:
                continue
            y = nxt.group("y")
        add(_mk(int(y), _month(m.group("m")), int(m.group("d"))), m.start(), m.end())
    # "Dec 01 - 03, 2026" biçimindeki ikinci gün
    for m in re.finditer(rf"\b(?P<m>{_MONTH_RE})\.?\s+(?P<d1>\d{{1,2}})\s*[-–]\s*(?P<d2>\d{{1,2}}),\s*(?P<y>\d{{4}})",
                         text, re.I):
        if m.group("m").lower().rstrip(".") in _EN_NAMES:
            y, mo = int(m.group("y")), _month(m.group("m"))
            add(_mk(y, mo, int(m.group("d1"))), m.start(), m.end("d1"))
            add(_mk(y, mo, int(m.group("d2"))), m.start("d2"), m.end())

    for rx in (_NUMERIC, _ISO):
        for m in rx.finditer(text):
            add(_mk(int(m.group("y")), int(m.group("m")), int(m.group("d"))), m.start(), m.end())
    found.sort(key=lambda x: x[1])
    return found


def _sentence_window(text: str, start: int, end: int, prev_end: int = 0, next_start: int | None = None,
                     before: int = 90, after: int = 45) -> tuple[str, str]:
    """Tarihin çevresi. Pencere önceki/sonraki tarihte ve cümle sınırında kesilir: bir anahtar
    kelime yalnızca kendisine en yakın tarihe uygulanır."""
    b = text[max(prev_end, start - before):start]
    a = text[end:min(end + after, next_start if next_start is not None else len(text))]
    cut = b.rfind(". ")
    if cut != -1:
        b = b[cut + 2:]
    cut = a.find(". ")
    if cut != -1:
        a = a[:cut]
    return b.lower(), a.lower()


def classify_dates(text: str) -> list[DateCandidate]:
    out = []
    found = find_dates(text)
    for i, (value, s, e) in enumerate(found):
        prev_end = found[i - 1][2] if i else 0
        next_start = found[i + 1][1] if i + 1 < len(found) else None
        if next_start is not None and next_start - e <= 4:
            next_start = found[i + 2][1] if i + 2 < len(found) else None  # "20-22 Mart": aralığın iki ucu
        before, after = _sentence_window(text, s, e, prev_end, next_start)
        near_before = before[-45:]
        wide_before = text[max(prev_end, s - 140):s].lower()
        cut = wide_before.rfind(". ")
        if cut != -1:
            wide_before = wide_before[cut + 2:]  # yalnızca aynı cümle
        if any(k in before for k in _DEADLINE_BEFORE) or (
                any(k in after[:45] for k in _DEADLINE_AFTER) and any(w in wide_before for w in _APPLICATION_WORDS)):
            kind = DateType.APPLICATION_DEADLINE
        elif any(k in after[:30] for k in _START_AFTER) or any(k in near_before for k in _START_BEFORE):
            kind = DateType.APPLICATION_START
        elif any(k in before or k in after for k in _EVENT_WORDS):
            kind = DateType.EVENT_START
        else:
            kind = DateType.OTHER
        ev_start = max(0, s - 90)
        evidence = re.sub(r"\s+", " ", text[ev_start:min(len(text), e + 45)]).strip()
        out.append(DateCandidate(value, kind, evidence, s))
    return out


@dataclass(frozen=True)
class ChosenDate:
    value: date
    confidence: Confidence
    evidence: str
    ambiguous: bool


def choose(cands: list[DateCandidate], date_type: DateType) -> ChosenDate | None:
    """Belirli türdeki tarihi seçer. Birden çok farklı değer → en erkeni, düşük güven."""
    matching = [c for c in cands if c.date_type == date_type]
    if not matching:
        return None
    distinct = sorted({c.value for c in matching})
    first = next(c for c in matching if c.value == distinct[0])
    if len(distinct) == 1:
        return ChosenDate(first.value, Confidence.MEDIUM, first.evidence, False)
    note = f" [Metinde {len(distinct)} farklı tarih var: " + ", ".join(d.strftime("%d.%m.%Y") for d in distinct) + "]"
    return ChosenDate(first.value, Confidence.LOW, first.evidence + note, True)
