"""Kural tabanlı ilan sınıflandırma (ilk sürüm, bölüm 6.4).

Başlık, açıklamadan daha güçlü sinyaldir. Hiçbir kural eşleşmezse `OTHER`
döner; kategori uydurulmaz.
"""

from __future__ import annotations

import re

from app.database.models import OpportunityCategory as C
from app.processors.normalizer import normalize_text

# (kategori, alt kategori, anahtar kelimeler) — sıra önceliği belirler.
RULES: list[tuple[C, str, tuple[str, ...]]] = [
    (C.COMPETITION, "Datathon", ("datathon",)),
    (C.COMPETITION, "Ideathon", ("ideathon", "ideaton", "fikir maratonu")),
    (C.COMPETITION, "Hackathon", ("hackathon", "hackaton", "hack!", "hacks!")),
    (C.COMPETITION, "Yarışma", ("yarisma", "competition", "challenge", "contest", "olimpiyat")),
    (C.INTERNSHIP, "Staj", ("staj", "intern!", "interns!", "internship", "stajyer")),
    (C.INTERNSHIP, "Genç yetenek", ("genc yetenek", "young talent", "graduate program", "yeni mezun",
                                    "management trainee", "part time ogrenci")),
    (C.SCHOLARSHIP, "Burs", ("burs!", "bursu!", "burslar", "bursiyer", "scholarship", "fellowship")),
    (C.ENTREPRENEURSHIP, "Hızlandırma", ("hizlandirma", "accelerator", "kulucka", "incubat", "girisim",
                                         "startup", "baslangic sermaye", "yatirim", "bigg", "girisimci")),
    (C.RESEARCH_GRANT, "Destek çağrısı", ("cagri", "cagrisi", "destek programi", "destekleme programi", "ar ge",
                                          "proje teklif", "call for proposals", "horizon", "ufuk avrupa",
                                          "hibe", "grant")),
    (C.EDUCATION, "Eğitim", ("bootcamp", "egitim", "akademi", "academy", "kurs", "course", "sertifika",
                             "yaz okulu", "summer school", "workshop", "atolye")),
    (C.RESEARCH, "Araştırma", ("arastirma", "research", "postdoc", "doktora", "phd")),
    (C.EVENT, "Etkinlik", ("konferans", "conference", "zirve", "summit", "festival", "meetup", "webinar")),
]


def _rx(word: str) -> re.Pattern:
    """Kelime başından eşleşir (Türkçe ekler serbest). '!' ile biten kök tam kelime ister:
    "intern!" ≠ "international/internet", "burs!" ≠ "Bursa"."""
    if word.endswith("!"):
        return re.compile(rf"(?<![a-z0-9]){re.escape(word[:-1])}(?![a-z0-9])")
    return re.compile(rf"(?<![a-z0-9]){re.escape(word)}")


_COMPILED = [(c, sub, [_rx(w) for w in words]) for c, sub, words in RULES]


def classify(title: str, description: str | None = None) -> tuple[C, str | None]:
    for text in (normalize_text(title), normalize_text(description)):
        for category, sub, patterns in _COMPILED:
            if any(p.search(text) for p in patterns):
                return category, sub
    return C.OTHER, None
