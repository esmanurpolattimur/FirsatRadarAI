"""Testler için kurgusal örnek profil. Kimseye ait değildir; uygulama bunu hiçbir zaman yüklemez."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.database.models import Interest, Project, Skill, SkillLevel
from app.database.repository import UserRepository

PROFILE = {
    "university": "Anadolu Örnek Üniversitesi",
    "faculty": "Mühendislik Fakültesi",
    "department": "Yapay Zekâ Mühendisliği",
    "grade": 3,
    "country": "Türkiye",
    "city": "Eskişehir",
    "scope_preference": "national_first",
    "career_goals": "Yapay zekâ ve makine öğrenmesi alanında Ar-Ge, staj, yarışma ve girişimcilik fırsatları.",
}

SKILLS = [
    "Python", "Makine öğrenmesi", "Derin öğrenme", "Bilgisayarlı görü", "Görüntü işleme",
    "Doğal dil işleme", "Büyük dil modelleri", "RAG sistemleri", "LangChain", "LangGraph",
    "Scikit-learn", "PyTorch", "OpenCV", "YOLO", "Flutter", "SQL ve veritabanları", "Git ve GitHub",
]

INTERESTS = [
    "Yapay zekâ yarışmaları", "Hackathon ve ideathon", "Datathon", "Teknoloji yarışmaları",
    "Staj ve genç yetenek programları", "Girişimcilik", "Kuluçka ve hızlandırma programları",
    "TÜBİTAK projeleri", "Ar-Ge programları", "Savunma teknolojileri", "Robotik ve otonom sistemler",
    "Sürdürülebilirlik", "Akıllı şehirler", "Akademik araştırma", "Burs ve eğitim programları",
    "Uluslararası öğrenci programları",
]

PROJECTS = [
    {"name": "Akıllı Kampüs", "domains": ["Sürdürülebilirlik", "Akıllı şehir", "Lojistik", "Girişimcilik"]},
    {"name": "GörüNet", "domains": ["Bilgisayarlı görü", "VLM", "Araştırma"]},
    {"name": "Ders Asistanı", "domains": ["LLM", "RAG", "NLP"]},
    {"name": "Otonom Rover", "domains": ["Robotik", "Otonom sistemler", "Görüntü işleme"]},
    {"name": "Yaprak Hastalığı Tespiti", "domains": ["Tarım teknolojileri", "Bilgisayarlı görü"]},
    {"name": "GüvenLLM", "domains": ["LLM güvenliği", "Yapay zekâ güvenilirliği"]},
    {"name": "Risk Kalkanı", "domains": ["Güvenilir yapay zekâ", "Risk yönetimi"]},
]


def load_sample_profile(session: Session) -> None:
    user = UserRepository(session).primary()
    for k, v in PROFILE.items():
        setattr(user, k, v)
    user.skills = [Skill(name=n, level=SkillLevel.INTERMEDIATE) for n in SKILLS]
    user.interests = [Interest(name=n) for n in INTERESTS]
    user.projects = [Project(**p) for p in PROJECTS]
    session.flush()
