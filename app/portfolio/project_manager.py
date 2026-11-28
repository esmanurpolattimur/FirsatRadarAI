"""Proje portföyü yönetimi (bölüm 2.4 ve 9)."""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from datetime import datetime

from app.core.event_bus import bus
from app.core.logger import get_logger
from app.database.connection import Database
from app.database.models import Project
from app.database.repository import UserRepository
from app.processors.normalizer import normalize_text
from app.portfolio.validation import (
    ValidationError,
    clean_list,
    clean_str,
    clean_url,
    require_str,
    same_name,
)

log = get_logger("portfolio")

STAGE_CHOICES = ["Fikir", "Araştırma", "Prototip", "MVP", "Pilot / test", "Ürün", "Ticarileşti"]
COMMERCIALIZATION_CHOICES = ["Değerlendirilmedi", "Düşük", "Orta", "Yüksek"]
IP_CHOICES = ["Yok", "Değerlendiriliyor", "Patent başvurusu yapıldı", "Patent alındı",
              "Faydalı model", "Açık kaynak", "Ticari sır"]


@dataclass
class ProjectData:
    id: int | None = None
    name: str = ""
    description: str | None = None
    problem: str | None = None
    solution: str | None = None
    technologies: list[str] = field(default_factory=list)
    domains: list[str] = field(default_factory=list)
    stage: str | None = None
    team_members: list[str] = field(default_factory=list)
    advisor: str | None = None
    github_url: str | None = None
    demo_url: str | None = None
    presentation_path: str | None = None
    target_sector: str | None = None
    commercialization_stage: str | None = None
    ip_status: str | None = None
    updated_at: datetime | None = None

    def missing_fields(self) -> list[str]:
        """Eşleştirme kalitesini düşüren boş alanlar (kullanıcıya hatırlatma için)."""
        checks = [("description", "açıklama"), ("problem", "problem"), ("solution", "çözüm"),
                  ("technologies", "teknolojiler"), ("domains", "ilgili alanlar"), ("stage", "aşama"),
                  ("target_sector", "hedef sektör")]
        return [label for attr, label in checks if not getattr(self, attr)]


_EDITABLE = [f.name for f in fields(ProjectData) if f.name not in ("id", "updated_at")]


def _to_data(p: Project) -> ProjectData:
    return ProjectData(id=p.id, updated_at=p.updated_at,
                       **{k: (list(getattr(p, k) or []) if k in ("technologies", "domains", "team_members")
                              else getattr(p, k)) for k in _EDITABLE})


class ProjectManager:
    def __init__(self, db: Database) -> None:
        self.db = db

    def list(self) -> list[ProjectData]:
        with self.db.session() as s:
            user = UserRepository(s).primary()
            if user is None:
                return []
            return [_to_data(p) for p in sorted(user.projects, key=lambda p: normalize_text(p.name))]

    def get(self, project_id: int) -> ProjectData | None:
        with self.db.session() as s:
            p = s.get(Project, project_id)
            return _to_data(p) if p else None

    @staticmethod
    def validate(d: ProjectData) -> ProjectData:
        return ProjectData(
            id=d.id,
            name=require_str(d.name, "name", "Proje adı", 200),
            description=clean_str(d.description, max_len=4000, field="description"),
            problem=clean_str(d.problem, max_len=4000, field="problem"),
            solution=clean_str(d.solution, max_len=4000, field="solution"),
            technologies=clean_list(d.technologies),
            domains=clean_list(d.domains),
            stage=clean_str(d.stage, max_len=100, field="stage"),
            team_members=clean_list(d.team_members),
            advisor=clean_str(d.advisor, max_len=200, field="advisor"),
            github_url=clean_url(d.github_url, "github_url"),
            demo_url=clean_url(d.demo_url, "demo_url"),
            presentation_path=clean_str(d.presentation_path, max_len=500, field="presentation_path"),
            target_sector=clean_str(d.target_sector, max_len=200, field="target_sector"),
            commercialization_stage=clean_str(d.commercialization_stage, max_len=200, field="commercialization_stage"),
            ip_status=clean_str(d.ip_status, max_len=200, field="ip_status"),
        )

    def save(self, d: ProjectData) -> int:
        clean = self.validate(d)
        with self.db.session() as s:
            user = UserRepository(s).primary()
            if user is None:
                raise ValidationError("user", "Önce profil oluşturulmalıdır.")
            dup = next((p for p in user.projects
                        if same_name(p.name, clean.name) and p.id != clean.id), None)
            if dup is not None:
                raise ValidationError("name", f"“{clean.name}” adında bir proje zaten var.")
            if clean.id is None:
                project = Project()
                user.projects.append(project)
            else:
                project = s.get(Project, clean.id)
                if project is None or project.user_id != user.id:
                    raise ValidationError("id", "Proje bulunamadı.")
            for k in _EDITABLE:
                setattr(project, k, getattr(clean, k))
            s.flush()
            pid = project.id
        log.info("Proje kaydedildi: %s", clean.name)
        bus.publish("portfolio.changed", project_id=pid)
        return pid

    def delete(self, project_id: int) -> None:
        with self.db.session() as s:
            p = s.get(Project, project_id)
            if p is not None:
                s.delete(p)
        bus.publish("portfolio.changed", project_id=project_id)
