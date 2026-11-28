"""Kural tabanlı ilan sınıflandırma (ilk sürüm, bölüm 6.4).

Başlık, açıklamadan daha güçlü sinyaldir. Hiçbir kural eşleşmezse `OTHER`
döner; kategori uydurulmaz.
"""

from __future__ import annotations

from app.database.models import OpportunityCategory as C
from app.processors.normalizer import normalize_text

# (kategori, alt kategori, anahtar kelimeler) — sıra önceliği belirler.
RULES: list[tuple[C, str, tuple[str, ...]]] = [
    (C.COMPETITION, "Datathon", ("datathon",)),
    (C.COMPETITION, "Ideathon", ("ideathon", "ideaton", "fikir maratonu")),
    (C.COMPETITION, "Hackathon", ("hackathon", "hackaton", "hack ")),
    (C.COMPETITION, "Yarışma", ("yarisma", "competition", "challenge", "contest", "olimpiyat")),
    (C.INTERNSHIP, "Staj", ("staj", "intern", "stajyer")),
    (C.INTERNSHIP, "Genç yetenek", ("genc yetenek", "young talent", "graduate program", "yeni mezun",
                                    "management trainee", "part time ogrenci")),
    (C.SCHOLARSHIP, "Burs", ("burs", "scholarship", "fellowship")),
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


def classify(title: str, description: str | None = None) -> tuple[C, str | None]:
    t = f" {normalize_text(title)} "
    for category, sub, words in RULES:
        if any(f" {w}" in t for w in words):
            return category, sub
    d = f" {normalize_text(description)} "
    for category, sub, words in RULES:
        if any(f" {w}" in d for w in words):
            return category, sub
    return C.OTHER, None
