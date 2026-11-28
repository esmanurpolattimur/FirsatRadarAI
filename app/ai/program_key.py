"""Duyuru başlığından program kimliği çıkarımı (tahmin için dönemleri gruplamak).

TÜBİTAK programlarının kodları (2209-A, 2211, 1007…) yıllar boyunca sabittir;
kod varsa kimlik koddan, yoksa yıl ve duyuru ekleri atılmış başlıktan üretilir.
"N. Dönem" bilgisi kimliğe dahildir: yılda birden çok dönemi olan programların
dönemleri ayrı ayrı tahmin edilir.
"""

from __future__ import annotations

import re

from app.processors.normalizer import core_title, normalize_text

_CODE = re.compile(r"^(?:bideb\s+|tubitak\s+|tubitak\s+bideb\s+)?(\d{4})\s*(?:[-/ ]?\s*([a-e])\b)?")
_DONEM = re.compile(r"\b(\d)\s*(?:nci|inci|uncu|ncu)?\s*donem")
_YEAR = re.compile(r"\b20\d\d\b(?:\s*[-/]\s*20\d\d)?(?:\s*(?:yili|yil|yilina|yilinda|donemi))?")

# Açılış niteliğindeki duyurular (çağrı/başvuru başladı). Diğerleri geçmişe yazılmaz.
OPENING = ("acildi", "yayinlandi", "basladi", "basvuruya acildi", "basvurulara acildi", "ilan edildi")
NOT_OPENING = ("sonuc", "uzatildi", "kapandi", "tamamlandi", "iptal", "ertelendi", "degisiklik", "duzeltme",
               "toren", "bilgilendirme", "webinar", "sonuclandi", "kazanan")


def is_opening_announcement(title: str) -> bool:
    t = normalize_text(title)
    return any(w in t for w in OPENING) and not any(w in t for w in NOT_OPENING)


def program_key(title: str, organization: str | None = "TÜBİTAK") -> str | None:
    """Başlıktan kararlı program anahtarı. Anlamlı bir anahtar çıkmazsa None."""
    t = normalize_text(title)
    org = normalize_text(organization).replace(" ", "-") or "genel"
    donem = _DONEM.search(t)
    suffix = f"-donem{donem.group(1)}" if donem else ""
    m = _CODE.match(t)
    if m and not (2000 <= int(m.group(1)) <= 2099):  # "2026 Yılı …" bir yıl, program kodu değil
        code = m.group(1) + (f"-{m.group(2)}" if m.group(2) else "")
        return f"{org}-{code}{suffix}"
    core = _YEAR.sub(" ", core_title(title))
    core = _DONEM.sub(" ", core)
    core = re.sub(r"\b(?:cagri|cagrisi|cagrilari|basvuru|basvurulari|yili|programi|programlari)\b", " ", core)
    core = re.sub(r"\s+", " ", core).strip()
    if len(core) < 8:
        return None
    return f"{org}-" + "-".join(core.split()[:8]) + suffix


def period_of(title: str, published_year: int) -> str:
    """Duyurunun ait olduğu dönem: başlıktaki yıl (yoksa yayın yılı)."""
    m = re.search(r"\b(20\d\d)\b", title)
    return m.group(1) if m else str(published_year)
