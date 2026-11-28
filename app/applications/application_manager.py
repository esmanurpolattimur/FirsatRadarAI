"""Başvuru ve görev yönetimi (bölüm 10).

Kurallar
- "Başvuru yapıldı" yalnızca kullanıcının açık onayıyla işaretlenir; sistem
  başvuru gönderdiğini varsaymaz ve dış sistemlere başvuru göndermez.
- Durum geçmişi saklanır. Kapanan fırsatların başvuruları silinmez.
- Değişikliklerde `applications.changed` yayınlanır (hatırlatmalar yeniden planlanır).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.applications.task_manager import tasks_for
from app.core.event_bus import bus
from app.database.connection import Database
from app.database.models import Application, ApplicationStatus as A, Opportunity, Project, Task
from app.database.repository import (
    ApplicationRepository, SettingsRepository, SubmissionNotConfirmedError, UserRepository,
)
from app.portfolio.validation import ValidationError, require_str

ACTIVE = (A.DISCOVERED, A.REVIEWING, A.ELIGIBLE, A.PREPARING)
WAITING = (A.SUBMITTED,)
FINISHED = (A.ACCEPTED, A.REJECTED, A.COMPLETED, A.WITHDRAWN)


@dataclass
class TaskView:
    id: int
    title: str
    due_date: date | None
    is_done: bool
    position: int


@dataclass
class ApplicationView:
    id: int
    opportunity_id: int
    opportunity_title: str
    organization: str | None
    category: object
    project_id: int | None
    project_name: str | None
    status: A
    deadline: date | None
    deadline_official: bool
    opportunity_status: object
    official_url: str | None
    submitted_at: datetime | None
    notes: str | None
    history: list[dict]
    tasks: list[TaskView] = field(default_factory=list)
    match_score: float | None = None

    @property
    def progress(self) -> tuple[int, int]:
        return sum(t.is_done for t in self.tasks), len(self.tasks)


class ApplicationManager:
    def __init__(self, db: Database, today=None) -> None:
        self.db = db
        self._today = today

    def today(self) -> date:
        if self._today:
            return self._today()
        with self.db.session() as s:
            tz = SettingsRepository(s).get("timezone") or "Europe/Istanbul"
        return datetime.now(ZoneInfo(tz)).date()

    @staticmethod
    def _changed(app_id: int | None = None) -> None:
        bus.publish("applications.changed", application_id=app_id)

    # ------------------------------------------------------------------ #
    def track(self, opportunity_id: int, project_id: int | None = None, with_tasks: bool = True) -> int:
        """Fırsatı başvuru takibine alır (varsa mevcut kaydı döner) ve şablon görevleri ekler."""
        today = self.today()
        with self.db.session() as s:
            user = UserRepository(s).primary()
            opp = s.get(Opportunity, opportunity_id)
            if opp is None:
                raise ValidationError("opportunity_id", "Fırsat bulunamadı.")
            repo = ApplicationRepository(s)
            app = repo.get_or_create(user, opp, project_id)
            if with_tasks and not app.tasks:
                for i, (title, due) in enumerate(tasks_for(opp.category, opp.deadline, today)):
                    app.tasks.append(Task(title=title, due_date=due, position=i))
            app_id = app.id
        self._changed(app_id)
        return app_id

    def find_for_opportunity(self, opportunity_id: int) -> int | None:
        with self.db.session() as s:
            return s.scalar(select(Application.id).where(Application.opportunity_id == opportunity_id)
                            .order_by(Application.id).limit(1))

    def set_status(self, app_id: int, status: A, *, user_confirmed: bool = False, note: str | None = None) -> None:
        status = A(status)  # arayüz bileşenleri değeri düz metne çevirebilir
        with self.db.session() as s:
            app = s.get(Application, app_id)
            if app is None:
                raise ValidationError("id", "Başvuru bulunamadı.")
            ApplicationRepository(s).set_status(app, status, user_confirmed=user_confirmed, note=note)
        self._changed(app_id)

    def set_notes(self, app_id: int, notes: str | None) -> None:
        with self.db.session() as s:
            app = s.get(Application, app_id)
            app.notes = (notes or "").strip() or None
        self._changed(app_id)

    def set_project(self, app_id: int, project_id: int | None) -> None:
        with self.db.session() as s:
            app = s.get(Application, app_id)
            if project_id is not None and s.get(Project, project_id) is None:
                raise ValidationError("project_id", "Proje bulunamadı.")
            app.project_id = project_id
        self._changed(app_id)

    def delete(self, app_id: int) -> None:
        """Takipten tamamen çıkarır (görevleriyle). Vazgeçmek için durum `WITHDRAWN` tercih edilir."""
        with self.db.session() as s:
            app = s.get(Application, app_id)
            if app is not None:
                s.delete(app)
        self._changed(app_id)

    # ------------------------------------------------------------------ #
    def add_task(self, app_id: int, title: str, due_date: date | None = None) -> int:
        title = require_str(title, "title", "Görev", 300)
        with self.db.session() as s:
            app = s.get(Application, app_id)
            pos = max((t.position for t in app.tasks), default=-1) + 1
            task = Task(title=title, due_date=due_date, position=pos)
            app.tasks.append(task)
            s.flush()
            tid = task.id
        self._changed(app_id)
        return tid

    def update_task(self, task_id: int, *, title: str | None = None, due_date: date | None | str = "keep",
                    done: bool | None = None) -> None:
        with self.db.session() as s:
            task = s.get(Task, task_id)
            if task is None:
                raise ValidationError("id", "Görev bulunamadı.")
            if title is not None:
                task.title = require_str(title, "title", "Görev", 300)
            if due_date != "keep":
                task.due_date = due_date
            if done is not None:
                ApplicationRepository.toggle_task(task, done)
            app_id = task.application_id
        self._changed(app_id)

    def delete_task(self, task_id: int) -> None:
        with self.db.session() as s:
            task = s.get(Task, task_id)
            app_id = task.application_id if task else None
            if task is not None:
                s.delete(task)
        self._changed(app_id)

    def move_task(self, task_id: int, delta: int) -> None:
        with self.db.session() as s:
            task = s.get(Task, task_id)
            tasks = sorted(task.application.tasks, key=lambda t: t.position)
            i = tasks.index(task)
            j = max(0, min(len(tasks) - 1, i + delta))
            tasks.insert(j, tasks.pop(i))
            for pos, t in enumerate(tasks):
                t.position = pos
            app_id = task.application_id
        self._changed(app_id)

    # ------------------------------------------------------------------ #
    def list(self, statuses=None) -> list[ApplicationView]:
        with self.db.session() as s:
            q = (select(Application).options(
                selectinload(Application.tasks),
                selectinload(Application.opportunity).selectinload(Opportunity.dates),
                selectinload(Application.opportunity).selectinload(Opportunity.matches)))
            if statuses:
                q = q.where(Application.status.in_(list(statuses)))
            names = dict(s.execute(select(Project.id, Project.name)).all())
            views = [self._view(a, names) for a in s.scalars(q)]
        order = {st: i for i, st in enumerate(ACTIVE + WAITING + FINISHED)}
        views.sort(key=lambda v: (order[v.status], v.deadline or date.max, v.opportunity_title))
        return views

    def get(self, app_id: int) -> ApplicationView | None:
        with self.db.session() as s:
            a = s.get(Application, app_id)
            if a is None:
                return None
            return self._view(a, dict(s.execute(select(Project.id, Project.name)).all()))

    @staticmethod
    def _view(a: Application, names: dict[int, str]) -> ApplicationView:
        o = a.opportunity
        d = o.current_date_obj()
        general = next((m for m in o.matches if m.project_id is None), None)
        return ApplicationView(
            id=a.id, opportunity_id=o.id, opportunity_title=o.title, organization=o.organization,
            category=o.category, project_id=a.project_id, project_name=names.get(a.project_id),
            status=a.status, deadline=d.value if d else None, deadline_official=bool(d and d.is_official),
            opportunity_status=o.status, official_url=o.official_url or (o.sources[0].url if o.sources else None),
            submitted_at=a.submitted_at, notes=a.notes, history=list(a.status_history or []),
            tasks=[TaskView(t.id, t.title, t.due_date, t.is_done, t.position)
                   for t in sorted(a.tasks, key=lambda t: t.position)],
            match_score=general.score if general else None,
        )

    def upcoming_tasks(self, days: int = 14) -> list[tuple[TaskView, ApplicationView]]:
        """Aktif başvurulardaki, tarihi geçmiş veya önümüzdeki N gün içindeki yapılmamış görevler."""
        today = self.today()
        out = []
        for v in self.list(ACTIVE):
            for t in v.tasks:
                if not t.is_done and t.due_date and (t.due_date - today).days <= days:
                    out.append((t, v))
        out.sort(key=lambda x: (x[0].due_date, x[1].opportunity_title))
        return out


__all__ = ["ACTIVE", "FINISHED", "WAITING", "ApplicationManager", "ApplicationView", "SubmissionNotConfirmedError",
           "TaskView"]
