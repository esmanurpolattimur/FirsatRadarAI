"""Kullanıcı profili, beceriler ve ilgi alanları yönetimi."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.event_bus import bus
from app.core.logger import get_logger
from app.database.connection import Database
from app.database.models import Interest, OpportunityMatch, Skill, SkillLevel, User
from app.database.repository import SettingsRepository, UserRepository
from app.processors.normalizer import normalize_text
from app.portfolio.validation import ValidationError, clean_str, clean_url, require_str, same_name

log = get_logger("profile")

# Öğrenim seviyesi: puanlayıcı ilanın hedef kitlesini buna göre değerlendirir.
EDUCATION_LEVELS = {
    "highschool": "Lise",
    "associate": "Önlisans",
    "undergrad": "Lisans",
    "graduate": "Yüksek lisans",
    "phd": "Doktora",
}

SCOPE_CHOICES = {
    "national_first": "Türkiye öncelikli, uygun uluslararası fırsatlar da",
    "national_only": "Yalnızca Türkiye",
    "international": "Ulusal ve uluslararası eşit",
}


@dataclass
class ProfileData:
    full_name: str | None = None
    email: str | None = None
    university: str | None = None
    faculty: str | None = None
    department: str | None = None
    grade: int | None = None
    education_level: str | None = None
    country: str | None = None
    city: str | None = None
    english_level: str | None = None
    citizenship: str | None = None
    scope_preference: str = "national_first"
    career_goals: str | None = None


@dataclass
class SkillData:
    id: int | None
    name: str
    level: SkillLevel = SkillLevel.INTERMEDIATE
    evidence_url: str | None = None
    updated_at: datetime | None = None


@dataclass
class InterestData:
    id: int | None
    name: str
    weight: float = 1.0


@dataclass
class FullProfile:
    profile: ProfileData
    skills: list[SkillData] = field(default_factory=list)
    interests: list[InterestData] = field(default_factory=list)


_PROFILE_FIELDS = tuple(ProfileData.__dataclass_fields__)


class ProfileStatus(str, Enum):
    EMPTY = "empty"                    # henüz profil girilmedi (yeni kurulum)
    LEGACY_EXAMPLE = "legacy_example"  # eski sürümlerin herkese yüklediği örnek profil
    READY = "ready"


# Kullanıcı "profil hazır / bu profil benim" dediğinde ayarlara yazılır; bir daha sorulmaz.
SETUP_DONE_KEY = "profile.setup_done"

# 1.1.0 ve öncesi, ilk açılışta geliştiricinin kendi profilini (üniversite, bölüm, 7 proje) herkesin
# veritabanına yazıyordu. O profili kişisel bilgileri koda koymadan tanımak için yalnızca özetini tutarız.
_LEGACY_FINGERPRINT = "32872a68a5732f67cb17f398df10cf74a799fc81a9474d9d27950a61947969e2"


def profile_fingerprint(u: User) -> str:
    key = "|".join([normalize_text(u.university), normalize_text(u.department)]
                   + sorted(normalize_text(p.name) for p in u.projects))
    return hashlib.sha256(key.encode()).hexdigest()


def is_profile_empty(u: User | None) -> bool:
    """Eşleştirmede kullanılacak hiçbir bilgi yoksa profil boştur."""
    return u is None or not (u.department or u.career_goals or u.skills or u.interests or u.projects)


class ProfileManager:
    """Tek kullanıcılı (V1) profil işlemleri. Değişiklikte `profile.changed` yayınlar."""

    def __init__(self, db: Database) -> None:
        self.db = db

    # ------------------------------------------------------------------ #
    def _user(self, s: Session) -> User:
        user = UserRepository(s).primary()
        if user is None:
            user = User()
            s.add(user)
            s.flush()
        return user

    def load(self) -> FullProfile:
        with self.db.session() as s:
            u = self._user(s)
            return FullProfile(
                profile=ProfileData(**{f: getattr(u, f) for f in _PROFILE_FIELDS}),
                skills=[SkillData(sk.id, sk.name, sk.level, sk.evidence_url, sk.updated_at)
                        for sk in sorted(u.skills, key=lambda x: normalize_text(x.name))],
                interests=[InterestData(i.id, i.name, i.weight)
                           for i in sorted(u.interests, key=lambda x: normalize_text(x.name))],
            )

    # ------------------------------------------------------------------ #
    # İlk kurulum durumu
    # ------------------------------------------------------------------ #
    def status(self) -> ProfileStatus:
        with self.db.session() as s:
            u = UserRepository(s).primary()
            if is_profile_empty(u):
                return ProfileStatus.EMPTY
            if not SettingsRepository(s).get(SETUP_DONE_KEY) and profile_fingerprint(u) == _LEGACY_FINGERPRINT:
                return ProfileStatus.LEGACY_EXAMPLE
            return ProfileStatus.READY

    def mark_setup_done(self) -> None:
        with self.db.session() as s:
            SettingsRepository(s).set(SETUP_DONE_KEY, True)

    def reset(self) -> None:
        """Profili boşaltır: kişisel alanlar, beceriler, ilgi alanları, projeler ve bunlara dayanan
        uygunluk puanları silinir. İlanlar, kaynaklar, başvurular ve ayarlar korunur."""
        with self.db.session() as s:
            u = self._user(s)
            defaults = ProfileData()
            for f in _PROFILE_FIELDS:
                setattr(u, f, getattr(defaults, f))
            u.skills.clear()
            u.interests.clear()
            u.projects.clear()
            s.flush()
            s.execute(delete(OpportunityMatch).where(OpportunityMatch.user_id == u.id))
            SettingsRepository(s).set(SETUP_DONE_KEY, False)
        log.info("Profil sıfırlandı.")
        bus.publish("profile.changed")

    # ------------------------------------------------------------------ #
    @staticmethod
    def validate_profile(p: ProfileData) -> ProfileData:
        grade = p.grade
        if grade is not None and not (0 <= grade <= 8):
            raise ValidationError("grade", "Sınıf 0 (hazırlık) ile 8 arasında olmalıdır.")
        email = clean_str(p.email, max_len=200, field="email")
        if email and ("@" not in email or "." not in email.split("@")[-1]):
            raise ValidationError("email", "Geçerli bir e-posta adresi girin.")
        if p.education_level and p.education_level not in EDUCATION_LEVELS:
            raise ValidationError("education_level", "Geçersiz öğrenim seviyesi.")
        if p.scope_preference not in SCOPE_CHOICES:
            raise ValidationError("scope_preference", "Geçersiz kapsam tercihi.")
        return ProfileData(
            full_name=clean_str(p.full_name, max_len=200, field="full_name"),
            email=email,
            university=clean_str(p.university, max_len=200, field="university"),
            faculty=clean_str(p.faculty, max_len=200, field="faculty"),
            department=require_str(p.department, "department", "Bölüm", 200),
            grade=grade,
            education_level=p.education_level or None,
            country=clean_str(p.country, max_len=100, field="country"),
            city=clean_str(p.city, max_len=100, field="city"),
            english_level=clean_str(p.english_level, max_len=50, field="english_level"),
            citizenship=clean_str(p.citizenship, max_len=100, field="citizenship"),
            scope_preference=p.scope_preference,
            career_goals=clean_str(p.career_goals, max_len=4000, field="career_goals"),
        )

    def save_profile(self, p: ProfileData) -> None:
        clean = self.validate_profile(p)
        with self.db.session() as s:
            u = self._user(s)
            for f in _PROFILE_FIELDS:
                setattr(u, f, getattr(clean, f))
            SettingsRepository(s).set(SETUP_DONE_KEY, True)  # kullanıcı kendi profilini kaydetti
        log.info("Profil güncellendi.")
        bus.publish("profile.changed")

    # ------------------------------------------------------------------ #
    def save_skill(self, data: SkillData) -> int:
        name = require_str(data.name, "name", "Beceri adı", 100)
        evidence = clean_url(data.evidence_url, "evidence_url")
        with self.db.session() as s:
            u = self._user(s)
            dup = next((x for x in u.skills if same_name(x.name, name) and x.id != data.id), None)
            if dup is not None:
                raise ValidationError("name", f"“{name}” zaten beceri listesinde.")
            if data.id is None:
                skill = Skill(name=name, level=data.level, evidence_url=evidence)
                u.skills.append(skill)
            else:
                skill = s.get(Skill, data.id)
                if skill is None or skill.user_id != u.id:
                    raise ValidationError("id", "Beceri bulunamadı.")
                skill.name, skill.level, skill.evidence_url = name, data.level, evidence
            s.flush()
            sid = skill.id
        bus.publish("profile.changed")
        return sid

    def delete_skill(self, skill_id: int) -> None:
        with self.db.session() as s:
            skill = s.get(Skill, skill_id)
            if skill is not None:
                s.delete(skill)
        bus.publish("profile.changed")

    # ------------------------------------------------------------------ #
    def add_interest(self, name: str, weight: float = 1.0) -> int:
        clean = require_str(name, "name", "İlgi alanı", 150)
        if not 0 < weight <= 3:
            raise ValidationError("weight", "Önem katsayısı 0 ile 3 arasında olmalıdır.")
        with self.db.session() as s:
            u = self._user(s)
            if any(same_name(i.name, clean) for i in u.interests):
                raise ValidationError("name", f"“{clean}” zaten ilgi alanlarında.")
            interest = Interest(name=clean, weight=weight)
            u.interests.append(interest)
            s.flush()
            iid = interest.id
        bus.publish("profile.changed")
        return iid

    def delete_interest(self, interest_id: int) -> None:
        with self.db.session() as s:
            obj = s.get(Interest, interest_id)
            if obj is not None:
                s.delete(obj)
        bus.publish("profile.changed")
