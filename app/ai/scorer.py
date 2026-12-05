"""Açıklanabilir uygunluk puanlaması (bölüm 6.2).

Her ölçüt 0–1 arası alt puan, Türkçe gerekçe ve eksik listesi üretir; toplam
puan ağırlıklı toplamdır (ağırlıklar ayarlardan gelir, toplam 100). Zorunlu
şart ihlalleri ("engeller") puandan ayrı raporlanır ve toplam puanı sınırlar:
yüksek puanlı ama başvurulamayan bir ilan "çok uygun" gösterilmez.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from app.ai.lexicon import concept, department_concepts, find_concepts
from app.ai.requirements import AUDIENCE_LABELS, EligibilityAnalysis
from app.database.models import OpportunityCategory as C
from app.database.models import OpportunityStatus as S
from app.database.models import ParticipationMode, SkillLevel
from app.processors.classifier import classify
from app.processors.normalizer import normalize_text

DEFAULT_WEIGHTS = {"department": 20, "skills": 25, "projects": 20, "academic": 15,
                   "career_goals": 10, "location": 5, "timing": 5}
CRITERIA_LABELS = {"department": "Bölüm uygunluğu", "skills": "Teknik yetkinlik", "projects": "Proje portföyü",
                   "academic": "Akademik şartlar", "career_goals": "Kariyer hedefleri",
                   "location": "Konum ve katılım", "timing": "Zaman uygunluğu"}
BLOCKER_CAP = 25.0
PROJECT_RELATED_THRESHOLD = 0.35

# Teknik (bilişim) alan kavramları. Kullanıcının bölümü bu alanlardan birine giriyorsa, bölümüyle
# doğrudan eşleşmeyen diğer teknik alanlar "yakın alan" sayılır. Bölümün kendisi her zaman
# kullanıcının profilinden okunur; hiçbir bölüm varsayılmaz.
_TECH_CORE = {"ai", "ml", "dl", "cv", "nlp", "llm", "rag", "data", "python", "software", "ai_safety"}
_TECH_NEAR = {"robotics", "iot", "cloud", "database", "mobile", "web", "cyber", "chip", "arvr", "quantum",
              "blockchain"}
_TECH_ALL = _TECH_CORE | _TECH_NEAR
_LEVEL_WEIGHT = {SkillLevel.ADVANCED: 1.0, SkillLevel.INTERMEDIATE: 0.8, SkillLevel.BEGINNER: 0.5}
# Alt kavram → üst kavram (makine öğrenmesi bilen yapay zekâ da biliyordur).
IMPLIES = {"ml": {"ai"}, "dl": {"ml", "ai"}, "cv": {"ai"}, "nlp": {"ai"}, "llm": {"nlp", "ai"},
           "rag": {"llm", "nlp", "ai"}, "ai_safety": {"ai"}, "data": set(), "python": {"software"},
           "mobile": {"software"}, "web": {"software"}, "database": {"software"}}
# Hemen her ilanda geçen genel alanlar: tek başına proje eşleşmesi sayılmaz.
GENERIC = {"research", "entre", "education", "social", "software"}
ABROAD_ONSITE_CAP = 60.0
_FIELD_AGNOSTIC_CATS = {C.RESEARCH_GRANT, C.SCHOLARSHIP, C.RESEARCH}


def expand_concepts(keys) -> set[str]:
    out = set(keys)
    for k in list(out):
        out |= IMPLIES.get(k, set())
    return out


_ALL_AUDIENCES = {"undergrad", "graduate", "phd", "postdoc", "academic", "company", "teacher", "highschool", "public"}
# Öğrenim seviyesi → (kendi hedef kitlesi, sorun olmayan diğer kitleler). Seviye yoksa lisans varsayılır.
# "Üniversite öğrencileri" kalıbı undergrad'a düşer; lisansüstü öğrenciler de genellikle kapsandığı için tolere edilir.
_LEVEL_AUDIENCE = {
    "highschool": ("highschool", set()),
    "associate": ("undergrad", set()),
    "undergrad": ("undergrad", set()),
    "graduate": ("graduate", {"undergrad"}),
    "phd": ("phd", {"graduate", "undergrad"}),
}
_LEVEL_LABEL = {"highschool": "lise öğrencisi", "associate": "önlisans öğrencisi", "undergrad": "lisans öğrencisi",
                "graduate": "yüksek lisans öğrencisi", "phd": "doktora öğrencisi"}
_OPEN_TO = {"highschool": "Lise öğrencilerine açık.", "undergrad": "Lisans öğrencilerine açık.",
            "graduate": "Yüksek lisans öğrencilerine açık.", "phd": "Doktora öğrencilerine açık."}
# Geriye dönük ad: lisans öğrencisi için uygun olmayan kitleler.
_INELIGIBLE_FOR_UNDERGRAD = _ALL_AUDIENCES - {"undergrad"}


# --------------------------------------------------------------------------- #
# Girdi görünümleri (veritabanından bağımsız)
# --------------------------------------------------------------------------- #


@dataclass
class ProjectView:
    id: int
    name: str
    text: str
    concepts: dict[str, str]


@dataclass
class ProfileView:
    department: str | None
    grade: int | None
    country: str | None
    city: str | None
    citizenship: str | None
    scope_preference: str
    career_goals: str | None
    skills: list[tuple[str, SkillLevel]]
    interests: list[tuple[str, float]]
    projects: list[ProjectView]
    education_level: str | None = None
    # türetilmiş alanlar
    department_concepts: set[str] = field(default_factory=set)
    skill_concepts: dict[str, tuple[str, float]] = field(default_factory=dict)  # kavram → (beceri adı, seviye ağırlığı)
    interest_concepts: dict[str, float] = field(default_factory=dict)
    interest_categories: dict[C, float] = field(default_factory=dict)
    goal_concepts: set[str] = field(default_factory=set)

    def __post_init__(self) -> None:
        self.department_concepts = expand_concepts(department_concepts(self.department))
        for name, level in self.skills:
            for key in expand_concepts(find_concepts(name)):
                w = _LEVEL_WEIGHT.get(level, 0.8)
                if key not in self.skill_concepts or self.skill_concepts[key][1] < w:
                    self.skill_concepts[key] = (name, w)
        for name, weight in self.interests:
            for key in expand_concepts(find_concepts(name)):
                self.interest_concepts[key] = max(weight, self.interest_concepts.get(key, 0))
            cat, _ = classify(name)
            if cat != C.OTHER:
                self.interest_categories[cat] = max(weight, self.interest_categories.get(cat, 0))
        for key in self.department_concepts:
            self.skill_concepts.setdefault(key, (f"{self.department} bölümü", 0.6))
        self.goal_concepts = set(find_concepts(self.career_goals))


@dataclass
class OpportunityView:
    id: int
    title: str
    description: str | None
    organization: str | None
    category: C
    subcategory: str | None
    status: S
    deadline: date | None
    participation: ParticipationMode
    city: str | None
    country: str | None
    accepts_students: bool | None
    requires_company: bool | None

    @property
    def text(self) -> str:
        return " ".join(x for x in (self.title, self.subcategory, self.organization, self.description) if x)


# --------------------------------------------------------------------------- #
# Sonuç
# --------------------------------------------------------------------------- #


@dataclass
class CriterionResult:
    score: float  # 0–1
    reasons: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)


@dataclass
class MatchResult:
    total: float
    breakdown: dict[str, float]           # ölçüt → ağırlıklı puan
    reasons: list[str]
    gaps: list[str]
    blockers: list[str]
    related_projects: list[tuple[int, str, float, list[str]]]  # (id, ad, puan 0-100, ortak kavramlar)
    recommendation: str
    opportunity_concepts: list[str]


def _labels(keys) -> str:
    names = [concept(k).label for k in keys]
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " ve " + names[-1]


def _lower_first(s: str) -> str:
    return s[:1].lower() + s[1:] if s else s


# --------------------------------------------------------------------------- #
# Ölçütler
# --------------------------------------------------------------------------- #


def score_department(p: ProfileView, opp_c: set[str], opp: OpportunityView | None = None,
                     el: EligibilityAnalysis | None = None) -> CriterionResult:
    if not (p.department or "").strip():
        return CriterionResult(0.5, gaps=["Profilinde bölüm yok; bölüm uygunluğu değerlendirilemedi."])
    dept = p.department_concepts - GENERIC
    core = opp_c & dept
    if core:
        return CriterionResult(1.0, [f"Bölümünle doğrudan ilişkili ({_labels(sorted(core)[:3])})."])
    near = (opp_c & _TECH_ALL) - GENERIC if dept & _TECH_ALL else set()
    if near:
        return CriterionResult(0.6, [f"Bölümüne yakın bir teknik alan ({_labels(sorted(near)[:2])})."])
    specific = opp_c - GENERIC
    if (opp is not None and el is not None and opp.category in _FIELD_AGNOSTIC_CATS and not specific
            and (el.title_audiences & {"undergrad", "student"}
                 or (el.text_audiences & {"undergrad", "student"}
                     and not el.text_audiences & _INELIGIBLE_FOR_UNDERGRAD))):
        return CriterionResult(0.7, ["Belirli bir alanla sınırlı olmayan öğrenci programı; bölümün kapsamda."])
    if specific:
        return CriterionResult(0.25, gaps=["İlanın alanı bölümünle doğrudan ilişkili görünmüyor."])
    return CriterionResult(0.35, gaps=["İlanın hangi alana yönelik olduğu metinden anlaşılamadı."])


def score_skills(p: ProfileView, opp_c: set[str]) -> CriterionResult:
    wanted = {k for k in opp_c if concept(k).group == "skill"}
    if not wanted:
        return CriterionResult(0.3, gaps=["İlanda belirli bir teknik beceri belirtilmemiş."])
    have = {k: p.skill_concepts[k] for k in wanted if k in p.skill_concepts}
    if not have:
        return CriterionResult(0.1, gaps=[f"İlanın istediği alanlarda ({_labels(sorted(wanted)[:3])}) "
                                          "profilinde beceri yok."])
    strength = sum(w * (0.4 if k in GENERIC else 1.0) for k, (_, w) in have.items())
    score = min(1.0, strength / min(2.0, len(wanted)))
    specific = {k: v for k, v in have.items() if k not in GENERIC} or have
    skills = sorted({name for name, _ in specific.values()})
    reasons = [f"{', '.join(skills[:4])} deneyimin ilanla örtüşüyor."]
    missing = wanted - set(have)
    gaps = [f"Profilinde olmayan alanlar: {_labels(sorted(missing)[:3])}."] if missing else []
    return CriterionResult(score, reasons, gaps)


def score_projects(p: ProfileView, opp_c: set[str], tfidf: dict[int, float]) -> tuple[CriterionResult, list]:
    related = []
    opp_specific = opp_c - GENERIC
    for pr in p.projects:
        pc = expand_concepts(pr.concepts)
        common = pc & opp_c
        specific_common = common - GENERIC
        weight = len(specific_common) + 0.4 * len(common - specific_common)
        concept_part = min(1.0, weight / max(1, min(3, len(opp_specific) or 1))) if opp_c else 0.0
        s = 0.75 * concept_part + 0.25 * min(1.0, tfidf.get(pr.id, 0.0) * 2.5)
        if not specific_common:
            s = min(s, PROJECT_RELATED_THRESHOLD - 0.05)  # yalnızca genel kavram: "ilgili" sayılmaz
        if s > 0:
            related.append((pr.id, pr.name, round(s * 100, 1), sorted(common)))
    related.sort(key=lambda x: -x[2])
    good = [r for r in related if r[2] >= PROJECT_RELATED_THRESHOLD * 100][:3]
    if not good:
        gaps = ["Portföyünde bu ilanla güçlü şekilde örtüşen proje yok."]
        if any(not pr.concepts for pr in p.projects):
            gaps.append("Bazı projelerinin açıklama/teknoloji bilgisi boş; doldurmak eşleştirmeyi iyileştirir.")
        best = related[0][2] / 100 if related else 0.0
        return CriterionResult(best, gaps=gaps), []
    reasons = [f"{name} projen ilanla örtüşüyor ({_labels([c for c in common if c not in GENERIC][:3])})."
               for _, name, _, common in good[:2]]
    return CriterionResult(good[0][2] / 100, reasons), good


def score_academic(p: ProfileView, opp: OpportunityView, el: EligibilityAnalysis) -> tuple[CriterionResult, list[str]]:
    blockers: list[str] = []
    level = p.education_level if p.education_level in _LEVEL_AUDIENCE else "undergrad"
    own, tolerated = _LEVEL_AUDIENCE[level]
    ineligible = _ALL_AUDIENCES - {own} - tolerated
    title_bad = el.title_audiences & ineligible
    title_ok = el.title_audiences & ({own} | tolerated)
    only_bad = el.only_audiences & ineligible
    if (title_bad and not title_ok) or (only_bad and not el.only_audiences & ({own, "student"} | tolerated)):
        groups = ", ".join(AUDIENCE_LABELS[g] for g in sorted(title_bad or only_bad))
        blockers.append(f"İlan {groups} için görünüyor; {_LEVEL_LABEL[level]} olarak başvuramayabilirsin.")
    if opp.accepts_students is False:
        blockers.append("Kaynağa göre öğrenciler başvuramıyor.")
    if el.citizenship_other:
        blockers.append("Belirli ülke vatandaşlığı/ikameti isteniyor; Türkiye'den başvuru mümkün olmayabilir.")
    if el.citizenship_tr and p.citizenship and "t" not in normalize_text(p.citizenship)[:2]:
        blockers.append("T.C. vatandaşlığı şartı var.")
    if blockers:
        return CriterionResult(0.0, gaps=["Başvuru şartlarını resmî ilandan doğrula."]), blockers

    gaps, reasons = [], []
    score = 0.5
    others_in_text = el.text_audiences & ineligible
    if el.title_audiences & {own}:
        score, reasons = 1.0, [_OPEN_TO[own]]
    elif el.text_audiences & {own} and not others_in_text:
        score, reasons = 1.0, [_OPEN_TO[own]]
    elif (el.title_audiences | el.text_audiences) & tolerated and not others_in_text:
        score, reasons = 0.75, ["Üniversite öğrencilerine açık görünüyor."]
    elif (el.title_audiences | el.text_audiences) & ({own, "student"} | tolerated) and others_in_text:
        score = 0.5
        groups = ", ".join(AUDIENCE_LABELS[g] for g in sorted(others_in_text))
        gaps.append(f"Metinde öğrencilerle birlikte {groups} da geçiyor; başvuru sahibinin kim olduğunu doğrula.")
    elif el.title_audiences & {"student"} or el.text_audiences & {"student"}:
        score, reasons = 0.85, ["Öğrencilere yönelik."]
    elif others_in_text:
        score = 0.2
        groups = ", ".join(AUDIENCE_LABELS[g] for g in sorted(others_in_text))
        gaps.append(f"Metin {groups} için yazılmış görünüyor; öğrenci olarak başvurabileceğini doğrula.")
    elif opp.category == C.COMPETITION and opp.subcategory in ("Hackathon", "Datathon", "Ideathon"):
        score, reasons = 0.8, ["Hackathon türü etkinlikler genellikle öğrencilere açıktır."]
    else:
        gaps.append("Akademik şartlar (sınıf, bölüm) ilan metninde net değil; doğrulanmalı.")
    if level in ("graduate", "phd"):
        pass  # sınıf şartları lisans ve öncesi için anlamlı
    elif el.last_year_only and (p.grade or 0) < 4:
        score = min(score, 0.3)
        gaps.append("Son sınıf öğrencilerine yönelik görünüyor.")
    elif el.grade_min and p.grade and p.grade < el.grade_min:
        score = min(score, 0.3)
        gaps.append(f"En az {el.grade_min}. sınıf şartı var.")
    return CriterionResult(score, reasons, gaps), []


def score_career(p: ProfileView, opp: OpportunityView, opp_c: set[str]) -> CriterionResult:
    cat_w = p.interest_categories.get(opp.category, 0.0)
    if opp.category == C.RESEARCH_GRANT and C.ENTREPRENEURSHIP in p.interest_categories:
        cat_w = max(cat_w, 0.7)
    common = {k: w for k, w in p.interest_concepts.items() if k in opp_c}
    goal_common = p.goal_concepts & opp_c
    concept_part = min(1.0, (sum(common.values()) + 0.5 * len(goal_common)) / 2.0)
    score = min(1.0, 0.5 * min(1.0, cat_w) + 0.5 * concept_part)
    reasons = []
    if cat_w:
        reasons.append("İlgi alanlarındaki fırsat türlerinden.")
    if common:
        reasons.append(f"İlgi alanlarınla örtüşüyor ({_labels(sorted(common)[:3])}).")
    gaps = [] if score >= 0.3 else ["İlgi alanların ve hedeflerinle zayıf örtüşme."]
    return CriterionResult(score, reasons, gaps)


def score_location(p: ProfileView, opp: OpportunityView) -> CriterionResult:
    if opp.participation == ParticipationMode.ONLINE:
        return CriterionResult(1.0, ["Çevrim içi katılım."])
    country = normalize_text(opp.country)
    city = normalize_text(opp.city)
    my_city = normalize_text(p.city)
    in_tr = country in ("turkiye", "turkey") or any(c in city for c in ("turkiye", "turkey", "istanbul", "ankara",
                                                                         "izmir", "konya"))
    if my_city and my_city in city:
        return CriterionResult(1.0, [f"{p.city}'da."])
    if in_tr or (not city and not country and normalize_text(opp.organization) in ("tubitak",)):
        return CriterionResult(0.85 if city and opp.participation == ParticipationMode.ONSITE else 1.0,
                               ["Türkiye'de."])
    if not city and not country:
        return CriterionResult(0.5, gaps=["Katılım yeri/biçimi belirtilmemiş."])
    pref = {"national_only": 0.0, "national_first": 0.4, "international": 0.8}.get(p.scope_preference, 0.4)
    return CriterionResult(pref, gaps=[f"Fiziksel katılım yurt dışında ({opp.city or opp.country})."])


def score_timing(opp: OpportunityView, today: date) -> CriterionResult:
    if opp.status in (S.CLOSED, S.CANCELLED):
        return CriterionResult(0.0, gaps=["Başvuru dönemi kapanmış."])
    if opp.deadline:
        days = (opp.deadline - today).days
        if days < 0:
            return CriterionResult(0.0, gaps=["Son başvuru tarihi geçmiş."])
        if days == 0:
            return CriterionResult(0.3, gaps=["Son başvuru günü bugün."])
        if days < 3:
            return CriterionResult(0.5, gaps=[f"Son başvuruya {days} gün kaldı."])
        if days < 7:
            return CriterionResult(0.8, [f"Hazırlık için {days} gün var."])
        return CriterionResult(1.0, [f"Hazırlık için yeterli süre var ({days} gün)."])
    if opp.status == S.UPCOMING:
        return CriterionResult(0.8, ["Başvurular yakında açılacak; önceden hazırlanabilirsin."])
    return CriterionResult(0.5, gaps=["Son başvuru tarihi doğrulanmadı."])


# --------------------------------------------------------------------------- #


def recommend(opp: OpportunityView, blockers: list[str], related: list, el: EligibilityAnalysis,
              today: date) -> str:
    if blockers:
        return "Şartlar uygun görünmüyor; ilgileniyorsan resmî ilandaki başvuru koşullarını kontrol et."
    if opp.status in (S.CLOSED, S.CANCELLED):
        return "Bu dönem kapandı; bir sonraki dönem için takibe alabilirsin."
    tips = []
    if opp.deadline and 0 <= (opp.deadline - today).days <= 7:
        tips.append("Son tarih yakın; başvuru adımlarını bugün planla.")
    if related:
        tips.append(f"Başvuru öncesinde {related[0][1]} projesinin sunumunu ve özetini bu ilana göre güncelle.")
    if el.team_required:
        tips.append("Takım şartı var; takım arkadaşlarını belirle.")
    if not opp.deadline:
        tips.append("Son başvuru tarihini resmî sayfadan doğrula.")
    return " ".join(tips[:2]) or "İlan detaylarını incele ve başvuru şartlarını doğrula."


def score(p: ProfileView, opp: OpportunityView, el: EligibilityAnalysis, today: date,
          weights: dict[str, float] | None = None, tfidf: dict[int, float] | None = None) -> MatchResult:
    w = {**DEFAULT_WEIGHTS, **(weights or {})}
    opp_c = expand_concepts(find_concepts(opp.text))
    dept = score_department(p, opp_c, opp, el)
    skills = score_skills(p, opp_c)
    proj, related = score_projects(p, opp_c, tfidf or {})
    acad, blockers = score_academic(p, opp, el)
    career = score_career(p, opp, opp_c)
    loc = score_location(p, opp)
    timing = score_timing(opp, today)
    parts = {"department": dept, "skills": skills, "projects": proj, "academic": acad,
             "career_goals": career, "location": loc, "timing": timing}
    breakdown = {k: round(r.score * w[k], 1) for k, r in parts.items()}
    total = sum(breakdown.values())
    caps = []
    if blockers:
        total = min(total, BLOCKER_CAP)
    elif loc.score < 0.5 and opp.participation == ParticipationMode.ONSITE and total > ABROAD_ONSITE_CAP:
        total = ABROAD_ONSITE_CAP
        caps.append(f"Yurt dışında fiziksel katılım gerektirdiği için puan {ABROAD_ONSITE_CAP:.0f} ile sınırlandı.")
    reasons = [r for k in ("department", "skills", "projects", "academic", "career_goals", "location", "timing")
               for r in parts[k].reasons]
    gaps = caps + [g for r in parts.values() for g in r.gaps]
    if el.team_required:
        gaps.append("Takım şartı doğrulanmalı.")
    gaps = list(dict.fromkeys(gaps))
    return MatchResult(
        total=round(total, 1), breakdown=breakdown, reasons=reasons, gaps=gaps, blockers=blockers,
        related_projects=related, recommendation=recommend(opp, blockers, related, el, today),
        opportunity_concepts=sorted(opp_c),
    )
