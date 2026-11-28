"""İlan metninden başvuru şartlarının kural tabanlı çıkarımı (bölüm 6.1).

Her şart, metindeki kanıt parçasıyla saklanır. Kesin olmayan bir şart
kullanıcıya "doğrulanmalı" diye gösterilir; uygunluk kesin söylenmez.
Engel (hard blocker) yalnızca güçlü sinyallerde üretilir: başlıkta açıkça
başka bir hedef kitle yazması veya "yalnızca ... başvurabilir" gibi ifadeler.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.database.dto import RequirementData
from app.processors.normalizer import normalize_text

# Hedef kitle → kalıplar (normalleştirilmiş metin)
AUDIENCES: dict[str, tuple[str, ...]] = {
    # Özel gruplar önce aranır ve bulunan ifade metinden çıkarılır; böylece "yüksek lisans bursu"
    # içindeki "lisans burs" veya "doktora öğrencileri" içindeki "öğrenci" yanlış eşleşmez.
    "postdoc": ("doktora sonrasi", "postdoc", "post doctoral", "postdoctoral"),
    "phd": ("doktora ogrencileri", "doktora ogrencisi", "doktora burs", "doktora programi", "sanayi doktora",
            "yurt ici doktora", "phd", "doctoral"),
    "graduate": ("yuksek lisans", "lisansustu", "master", "graduate students", "msc"),
    "academic": ("ogretim uyesi", "ogretim uyeleri", "akademisyen", "lider arastirmaci", "genc liderler",
                 "faculty members", "principal investigator", "proje yurutucusu"),
    "company": ("kobi", "sirketler", "sirketlerin", "firmalar", "firmalarin", "isletmeler", "sanayi kurulus",
                "smes", "sme", "companies", "ar ge merkez", "tasarim merkez", "kurulus bazli"),
    "teacher": ("ogretmenler", "ogretmen", "teachers"),
    "highschool": ("lise ogrencileri", "lise ogrenci", "ortaokul", "ilkokul", "high school"),
    "public": ("kamu kurumlari", "kamu kurum", "belediyeler"),
    "undergrad": ("lisans ogrencileri", "lisans ogrenci", "lisans burs", "onlisans", "on lisans",
                  "universite ogrencileri", "universite ogrenci", "undergraduate", "university students",
                  "college students", "lisans duzeyinde", "lisans!"),
    "student": ("ogrenciler", "ogrenci", "students", "student", "genc", "gencler", "young"),
}
AUDIENCE_LABELS = {
    "undergrad": "lisans/önlisans öğrencileri", "graduate": "yüksek lisans öğrencileri",
    "phd": "doktora öğrencileri", "postdoc": "doktora sonrası araştırmacılar", "academic": "akademisyenler",
    "company": "şirketler/KOBİ'ler", "teacher": "öğretmenler", "highschool": "lise ve altı öğrenciler",
    "public": "kamu kurumları", "student": "öğrenciler (genel)",
}

_ONLY = re.compile(r"(?:yalnizca|sadece|only)\s+([a-z ]{3,60}?)\s+(?:basvurabilir|basvuru yapabilir|eligible|can apply)")
_GRADE = re.compile(r"(en fazla\s+|en cok\s+)?((?:[1-6]\s*(?:nci|inci|uncu|ncu)?\s*(?:ve|veya|ile|ya da|-)?\s*)+)sinif")
_LAST_YEAR = re.compile(r"son sinif|final year|senior students")
_TEAM_SIZE = re.compile(r"(?:en az\s*(\d)\s*kisi|(\d)\s*(?:ile|-)\s*(\d)\s*kisi|team(?:s)? of (?:up to )?(\d)|(\d)\s*kisilik)")
_TEAM = re.compile(r"\btakim(?:lar|la|lari)?\b|\bteam(?:s)?\b|\bekip\b")
_INDIVIDUAL = re.compile(r"bireysel|individual|solo")
_CITIZEN_TR = re.compile(r"t ?c vatandas|turk vatandas|turkiye cumhuriyeti vatandas")
_CITIZEN_OTHER = re.compile(r"(?:eu|us|u s|uk|european union|united states|canadian|indian) (?:citizens|residents)"
                            r"|must be (?:a )?(?:resident|citizen)s? of|legal residents of|open to residents of")
_AGE = re.compile(r"(\d{2})\s*yas(?:ini|indan|in)?\s*(?:asmamis|altinda|ve alti|ve altindaki)|under (?:the age of )?(\d{2})"
                  r"|(\d{2})\s*(?:-|ile)\s*(\d{2})\s*yas")
_ENGLISH = re.compile(r"ingilizce|english proficiency|toefl|ielts|yds|yokdil|fluent in english|english language")


def _evidence(raw: str, needle: str, width: int = 70) -> str:
    """Normalleştirilmiş eşleşmenin ham metindeki yaklaşık karşılığı (kanıt parçası)."""
    norm = normalize_text(raw)
    i = norm.find(needle)
    if i < 0:
        return needle
    # normalize_text uzunluğu yaklaşık korur; kanıt için oransal konum yeterli
    ratio = len(raw) / max(1, len(norm))
    start = max(0, int(i * ratio) - width)
    end = min(len(raw), int((i + len(needle)) * ratio) + width)
    return re.sub(r"\s+", " ", raw[start:end]).strip()


@dataclass
class EligibilityAnalysis:
    requirements: list[RequirementData] = field(default_factory=list)
    title_audiences: set[str] = field(default_factory=set)
    text_audiences: set[str] = field(default_factory=set)
    only_audiences: set[str] = field(default_factory=set)
    team_required: bool | None = None
    team_size: tuple[int | None, int | None] | None = None
    grade_min: int | None = None
    last_year_only: bool = False
    citizenship_tr: bool = False
    citizenship_other: bool = False
    english: bool = False


def _pattern(p: str) -> re.Pattern:
    """Kelime başından eşleşir (Türkçe ekler serbest); '!' ile biten kalıp tam kelime ister."""
    if p.endswith("!"):
        return re.compile(rf"(?<![a-z0-9]){re.escape(p[:-1])}(?![a-z0-9])")
    return re.compile(rf"(?<![a-z0-9]){re.escape(p)}")


def _audiences(norm: str) -> set[str]:
    found = set()
    text = norm
    for key, pats in AUDIENCES.items():  # sıra önemli: özelden genele
        for p in sorted(pats, key=len, reverse=True):
            rx = _pattern(p)
            if rx.search(text):
                found.add(key)
                text = rx.sub(" ", text)
    return found


def analyze(title: str, description: str | None) -> EligibilityAnalysis:
    raw = f"{title}. {description or ''}"
    t_norm = normalize_text(title)
    norm = normalize_text(raw)
    a = EligibilityAnalysis()
    a.title_audiences = _audiences(t_norm)
    a.text_audiences = _audiences(normalize_text(description))
    for m in _ONLY.finditer(norm):
        a.only_audiences |= _audiences(m.group(1))

    for key in sorted(a.title_audiences | a.text_audiences | a.only_audiences):
        needle = next((p.rstrip("!") for p in AUDIENCES[key] if _pattern(p).search(norm)), AUDIENCES[key][0])
        a.requirements.append(RequirementData("audience", AUDIENCE_LABELS[key],
                                              is_mandatory=key in a.only_audiences or None,
                                              evidence=_evidence(raw, needle)))

    if m := _LAST_YEAR.search(norm):
        a.last_year_only = True
        a.requirements.append(RequirementData("grade", "Son sınıf öğrencileri", None, _evidence(raw, m.group(0))))
    elif (m := _GRADE.search(norm)) and not m.group(1):
        # "2., 3. ve 4. sınıf" → en küçük sınıf; "en fazla 4. sınıf" bir alt sınır değildir.
        grades = [int(g) for g in re.findall(r"[1-6]", m.group(2))]
        a.grade_min = min(grades)
        if a.grade_min > 1:
            a.requirements.append(RequirementData("grade", f"En az {a.grade_min}. sınıf", None,
                                                  _evidence(raw, m.group(0))))
        else:
            a.grade_min = None

    if _INDIVIDUAL.search(norm) and not _TEAM.search(norm):
        a.team_required = False
    elif m := _TEAM_SIZE.search(norm):
        nums = [int(x) for x in m.groups() if x]
        a.team_required = True
        a.team_size = (min(nums), max(nums)) if len(nums) > 1 else (nums[0], None)
        a.requirements.append(RequirementData("team", "Takım: " + "–".join(str(n) for n in sorted(set(nums))) + " kişi",
                                              None, _evidence(raw, m.group(0))))
    elif m := _TEAM.search(norm):
        a.team_required = True
        a.requirements.append(RequirementData("team", "Takım halinde katılım", None, _evidence(raw, m.group(0))))

    if m := _CITIZEN_TR.search(norm):
        a.citizenship_tr = True
        a.requirements.append(RequirementData("citizenship", "T.C. vatandaşlığı", True, _evidence(raw, m.group(0))))
    if m := _CITIZEN_OTHER.search(norm):
        a.citizenship_other = True
        a.requirements.append(RequirementData("citizenship", "Belirli ülke vatandaşlığı/ikameti", True,
                                              _evidence(raw, m.group(0))))
    if m := _AGE.search(norm):
        a.requirements.append(RequirementData("age", "Yaş sınırı", None, _evidence(raw, m.group(0))))
    if m := _ENGLISH.search(norm):
        a.english = True
        a.requirements.append(RequirementData("english", "İngilizce yeterliliği", None, _evidence(raw, m.group(0))))
    return a
