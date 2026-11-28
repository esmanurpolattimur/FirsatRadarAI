"""Metin ve kimlik normalizasyonu (tekrarlı ilan tespiti için temel)."""

from __future__ import annotations

import hashlib
from difflib import SequenceMatcher
import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# Türkçe karakterlerin ASCII karşılıkları; "ı" ve "İ" unicodedata ile doğru çözülmez.
_TR_MAP = str.maketrans({"ı": "i", "İ": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g",
                         "ü": "u", "Ü": "u", "ö": "o", "Ö": "o", "ç": "c", "Ç": "c",
                         "â": "a", "Â": "a", "î": "i", "Î": "i", "û": "u", "Û": "u"})

_TRACKING_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
                    "fbclid", "gclid", "ref", "trk", "trackingid"}


def normalize_text(text: str | None) -> str:
    if not text:
        return ""
    t = text.translate(_TR_MAP).lower()
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def normalize_url(url: str | None) -> str:
    """Takip parametrelerini, sondaki '/' ve parçayı (#) atar; şema/host küçük harf."""
    if not url:
        return ""
    parts = urlsplit(url.strip())
    query = urlencode(sorted((k, v) for k, v in parse_qsl(parts.query)
                             if k.lower() not in _TRACKING_PARAMS))
    host = parts.netloc.lower().removeprefix("www.")
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower() or "https", host, path, query, ""))


def dedup_key(title: str, organization: str | None, period: str | None) -> str:
    """Başlık + kurum + dönem. Dönem dahil olduğu için farklı yıllar birleşmez."""
    basis = "|".join((normalize_text(title), normalize_text(organization), normalize_text(period)))
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()


def content_hash(text: str | None) -> str:
    return hashlib.sha256(normalize_text(text).encode("utf-8")).hexdigest()


def title_similarity(a: str | None, b: str | None) -> float:
    """0-1 arası benzerlik (normalize edilmiş başlıklar üzerinde)."""
    na, nb = normalize_text(a), normalize_text(b)
    if not na or not nb:
        return 0.0
    return SequenceMatcher(None, na, nb).ratio()


# Duyuru başlıklarındaki "olay" ifadeleri: aynı programın farklı duyurularını ayırt etmez.
_ANNOUNCEMENT_SUFFIXES = (
    "cagrisi acildi", "cagrilari acildi", "cagrisi yayinlandi", "cagrilari yayinlandi", "cagrisi",
    "cagrilari", "basvurulari basladi", "basvurulari acildi", "basvurulari", "basvuruya acildi",
    "basvuru suresi uzatildi", "basvurularinin suresi uzatildi", "cagrilarinin suresi uzatildi",
    "cagrisinin suresi uzatildi", "cagrilarinin basvuru suresi uzatildi", "suresi uzatildi", "uzatildi",
    "acildi", "yayinlandi", "basladi", "duyurusu", "hakkinda duyuru",
)


def core_title(title: str | None) -> str:
    """Duyuru eki atılmış başlık: '2209-A ... Çağrısı Açıldı' ile '... Süresi Uzatıldı' aynı çekirdeği verir."""
    t = normalize_text(title)
    changed = True
    while changed:
        changed = False
        for suf in sorted(_ANNOUNCEMENT_SUFFIXES, key=len, reverse=True):
            if t.endswith(" " + suf) or t == suf:
                t = t[: -len(suf)].strip()
                changed = True
    return t
