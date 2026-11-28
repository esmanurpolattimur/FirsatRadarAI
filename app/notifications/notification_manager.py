"""Bildirim yöneticisi: olaylardan bildirim üretir, hatırlatmaları tetikler,
sessiz saat / günlük sınır / kategori ayarlarını uygulayarak teslim eder.

Her bildirim önce `notifications` tablosuna yazılır (benzersiz `dedup_key` ile;
aynı bildirim iki kez oluşmaz), sonra teslim edilir. Teslim edilemeyen veya
bastırılan bildirimler de geçmişte nedeniyle birlikte görünür.
"""

from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.event_bus import bus
from app.core.logger import get_logger
from app.database.connection import Database
from app.database.models import (
    Application, ApplicationStatus, Notification, NotificationPriority as P, NotificationType as T, Opportunity, OpportunityStatus, Project,
    Reminder, ScanStatus, Source, VerificationStatus,
)
from app.database.repository import SettingsRepository
from app.notifications import notification_rules as R
from app.notifications.calendar_export import write_ics
from app.notifications.reminder_scheduler import due_reminders, sync_reminders
from app.notifications.windows_toast import LogNotifier, Notifier, Toast

log = get_logger("notifications")

SOURCE_ERROR_THRESHOLD = 3
NEW_WINDOW = timedelta(days=2)  # "yeni" sayılacak fırsatın ilk görülme penceresi


class NotificationManager:
    def __init__(self, db: Database, notifier: Notifier | None = None, now=None) -> None:
        self.db = db
        self.notifier = notifier or LogNotifier()
        self._now = now
        self._lock = threading.RLock()
        self._handlers = {
            "matches.updated": self._on_matches_updated,
            "opportunity.updated": self._on_opportunity_updated,
            "scan.finished": self._on_scan_finished,
            "applications.changed": lambda **_: self._tick_in_background(),
        }

    def _tick_in_background(self) -> None:
        threading.Thread(target=self._safe_tick, name="notification-tick", daemon=True).start()

    def _safe_tick(self) -> None:
        try:
            self.tick()
        except Exception:  # noqa: BLE001
            log.exception("Bildirim kontrolü hatası")

    def now(self) -> datetime:
        return self._now() if self._now else datetime.now(timezone.utc)

    def attach(self) -> None:
        for e, h in self._handlers.items():
            bus.subscribe(e, h)

    def detach(self) -> None:
        for e, h in self._handlers.items():
            bus.unsubscribe(e, h)

    def settings(self, s: Session) -> R.NotificationSettings:
        return R.NotificationSettings.from_store(SettingsRepository(s).get)

    # ------------------------------------------------------------------ #
    # Bildirim oluşturma
    # ------------------------------------------------------------------ #
    def _create(self, s: Session, ntype: T, priority: P, title: str, body: str, dedup_key: str,
                opportunity_id: int | None = None, reminder_id: int | None = None) -> Notification | None:
        if s.scalar(select(Notification.id).where(Notification.dedup_key == dedup_key)) is not None:
            return None
        n = Notification(notification_type=ntype, priority=priority, title=title, body=body,
                         opportunity_id=opportunity_id, reminder_id=reminder_id, dedup_key=dedup_key,
                         created_at=self.now())
        try:
            with s.begin_nested():
                s.add(n)
                s.flush()
        except IntegrityError:  # eşzamanlı oluşturma: zaten var
            return None
        return n

    @staticmethod
    def _project_names(s: Session) -> dict[int, str]:
        return dict(s.execute(select(Project.id, Project.name)).all())

    def _load(self, s: Session, ids) -> list[Opportunity]:
        return list(s.scalars(select(Opportunity).where(Opportunity.id.in_(list(ids))).options(
            selectinload(Opportunity.dates), selectinload(Opportunity.matches),
            selectinload(Opportunity.applications), selectinload(Opportunity.sources))))

    # ------------------------------------------------------------------ #
    # Olaylar
    # ------------------------------------------------------------------ #
    def _on_matches_updated(self, opportunity_ids=None, **_) -> None:
        """Yeni puanlanan fırsatlar arasında çok uygun olanları bildirir."""
        if not opportunity_ids:
            self.tick()  # toplu yeniden puanlama: yalnızca hatırlatmaları güncelle
            return
        with self._lock, self.db.session() as s:
            cfg = self.settings(s)
            now = self.now()
            strong = [o for o in self._load(s, opportunity_ids)
                      if R.is_strong_match(o, cfg) and R.category_enabled(o, cfg)
                      and now - o.first_seen_at <= NEW_WINDOW
                      and s.scalar(select(Notification.id).where(
                          Notification.dedup_key == f"high_match:{o.id}")) is None]
            if not strong:
                pass
            elif len(strong) <= R.GROUP_THRESHOLD:
                names = self._project_names(s)
                for o in strong:
                    title, body = R.high_match_text(o, names)
                    self._create(s, T.HIGH_MATCH, P.HIGH, title, body, f"high_match:{o.id}", o.id)
            else:
                title, body = R.grouped_high_match_text(strong)
                key = "high_match_group:" + ",".join(str(o.id) for o in sorted(strong, key=lambda o: o.id))[:150]
                group = self._create(s, T.HIGH_MATCH, P.HIGH, title, body, key)
                if group is not None:
                    # Gruptakiler tek tek tekrar bildirilmesin diye işaretlenir (geçmişte görünmez).
                    for o in strong:
                        marker = self._create(s, T.HIGH_MATCH, P.HIGH, o.title, "Toplu bildirimde yer aldı.",
                                              f"high_match:{o.id}", o.id)
                        if marker is not None:
                            marker.suppressed_reason = R.GROUPED_MARKER
        self.tick()

    def _on_opportunity_updated(self, opportunity_id: int, previous_status=None, **_) -> None:
        if previous_status not in (OpportunityStatus.UPCOMING, OpportunityStatus.ANNOUNCED, OpportunityStatus.UNKNOWN):
            return
        with self._lock, self.db.session() as s:
            cfg = self.settings(s)
            for o in self._load(s, [opportunity_id]):
                if (o.status in (OpportunityStatus.OPEN, OpportunityStatus.CLOSING_SOON)
                        and o.verification == VerificationStatus.VERIFIED_OFFICIAL
                        and (R.is_tracked(o, cfg)) and R.category_enabled(o, cfg)):
                    title, body = R.opened_text(o)
                    self._create(s, T.APPLICATION_OPENED, P.MEDIUM, title, body, f"opened:{o.id}:{o.period}", o.id)

    def _on_scan_finished(self, summary, **_) -> None:
        with self._lock, self.db.session() as s:
            if summary.new and summary.source_key != "manual":
                title, body = R.digest_text(summary.source_name, summary.new)
                self._create(s, T.NEW_OPPORTUNITY, P.LOW, title, body,
                             f"digest:{summary.source_key}:{self.now():%Y%m%d%H%M%S}")
            if summary.status == ScanStatus.FAILED:
                src = s.scalar(select(Source).where(Source.key == summary.source_key))
                if src is not None and src.consecutive_failures >= SOURCE_ERROR_THRESHOLD:
                    streak = src.last_success_at.isoformat() if src.last_success_at else "never"
                    title, body = R.source_error_text(src.name, src.consecutive_failures, src.last_error)
                    self._create(s, T.SOURCE_ERROR, P.MEDIUM, title, body, f"source_error:{src.key}:{streak}")
        self.deliver_pending()

    # ------------------------------------------------------------------ #
    # Periyodik iş
    # ------------------------------------------------------------------ #
    def tick(self) -> int:
        """Hatırlatmaları planla, vadesi gelenleri bildirime çevir, bekleyenleri teslim et."""
        with self._lock:
            now = self.now()
            with self.db.session() as s:
                cfg = self.settings(s)
                sync_reminders(s, now, cfg)
                names = self._project_names(s)
                for r in due_reminders(s, now):
                    self._fire_reminder(s, r, names)
                self._application_followups(s, now, cfg)
                self._preparation(s, now, cfg)
            return self.deliver_pending()

    PREPARATION_LEAD_DAYS = 45

    def _preparation(self, s: Session, now: datetime, cfg: R.NotificationSettings) -> None:
        """“Hazırlık zamanı” (bölüm 7.2): uygun programın tahmini açılışı yaklaşırken bir kez."""
        from app.ai.prediction import list_predictions
        from app.database.models import Confidence

        today = now.astimezone(cfg.tz()).date()
        for v in list_predictions(self.db, horizon_days=self.PREPARATION_LEAD_DAYS, min_relevance=cfg.min_score,
                                  today=today):
            started = bool(v.started_tasks)
            if not started and v.confidence == Confidence.LOW:
                continue
            if today < v.start - timedelta(days=self.PREPARATION_LEAD_DAYS):
                continue
            name = v.program_name
            tasks = [t for _, t, done in v.started_tasks if not done] if started else v.tasks
            body = "\n".join([
                f"{name[:90]} için yeni dönem çağrısı yaklaşabilir.",
                "Henüz yeni dönem resmî olarak açıklanmadı.",
                f"Tahmini açılış: {v.start:%d.%m.%Y} – {v.end:%d.%m.%Y}",
                "Önerilen görevler:", *[f"{i}. {t}" for i, t in enumerate(tasks[:5], 1)],
                "Tahmin: Geçmiş dönemlere dayalı. Resmî başvuru tarihi değildir.",
            ])
            self._create(s, T.PREPARATION, P.MEDIUM, "HAZIRLIK ZAMANI", body,
                         f"prep:{v.program_key}:{v.target_period}")

    def _application_followups(self, s: Session, now: datetime, cfg: R.NotificationSettings) -> None:
        """Başvuru takibi (bölüm 8.1): günü gelen görevler ve gönderildiği onaylanmamış başvurular.

        Hatırlatma saatinden önce oluşturulmaz; her görev/başvuru için günde en fazla bir kez.
        """
        local = now.astimezone(cfg.tz())
        if local.hour < cfg.reminder_hour:
            return
        today = local.date()
        apps = s.scalars(select(Application).where(Application.status.in_(list(R.ACTIVE_APPLICATION))).options(
            selectinload(Application.tasks), selectinload(Application.opportunity).selectinload(Opportunity.dates)))
        for app in apps:
            opp = app.opportunity
            due_today = [t for t in app.tasks if not t.is_done and t.due_date and t.due_date <= today]
            if due_today:
                lines = [f"• {t.title}" + (" (gecikti)" if t.due_date < today else "") for t in due_today[:4]]
                if len(due_today) > 4:
                    lines.append(f"… ve {len(due_today) - 4} görev daha")
                self._create(s, T.APPLICATION_FOLLOWUP, P.MEDIUM, f"Yapılacaklar: {opp.title[:60]}",
                             "\n".join(lines), f"tasks:{app.id}:{today.isoformat()}", opp.id)
            deadline = opp.deadline
            if deadline is not None and deadline < today and app.status in (ApplicationStatus.ELIGIBLE,
                                                                            ApplicationStatus.PREPARING):
                self._create(s, T.APPLICATION_FOLLOWUP, P.MEDIUM, "Başvuruyu gönderdin mi?",
                             f"{opp.title}\nSon başvuru tarihi geçti ({deadline:%d.%m.%Y}). Gönderdiysen "
                             "Başvurularım ekranından “Başvuru yapıldı” olarak işaretle; göndermediysen "
                             "“Vazgeçildi” seç.", f"submitted_check:{app.id}:{deadline.isoformat()}", opp.id)

    def _fire_reminder(self, s: Session, r: Reminder, names: dict[int, str]) -> None:
        r.is_sent, r.sent_at = True, self.now()
        loaded = self._load(s, [r.opportunity_id]) if r.opportunity_id else []
        opp = loaded[0] if loaded else None
        if opp is None or opp.status in R.INACTIVE_OPPORTUNITY:
            return
        days = next((d for d, (t, _) in R.DEADLINE_REMINDERS.items() if t == r.reminder_type), None)
        if days is None:  # ertelenmiş ("daha sonra") hatırlatma
            priority = P.MEDIUM
            today = self.now().astimezone(self.settings(s).tz()).date()
            if opp.deadline is not None and opp.deadline < today:
                title, body = "Hatırlatma", f"{opp.title}\nSon başvuru tarihi geçti ({opp.deadline:%d.%m.%Y})."
                self._create(s, r.reminder_type, priority, title, body, f"reminder:{r.id}", opp.id, r.id)
                return
            if opp.deadline is None:
                title, body = "Hatırlatma", f"{opp.title}\nSon başvuru tarihi henüz doğrulanmadı."
                self._create(s, r.reminder_type, priority, title, body, f"reminder:{r.id}", opp.id, r.id)
                return
            days = max(0, (opp.deadline - self.now().astimezone(self.settings(s).tz()).date()).days)
        elif opp.deadline is None:
            return
        else:
            priority = R.DEADLINE_REMINDERS[days][1]
        title, body = R.deadline_text(opp, days, names)
        self._create(s, r.reminder_type, priority, title, body, f"reminder:{r.id}", opp.id, r.id)

    def deliver_pending(self) -> int:
        """Bekleyen bildirimleri ayarlara göre teslim eder. Teslim edilen sayıyı döner."""
        delivered = 0
        with self._lock, self.db.session() as s:
            cfg = self.settings(s)
            now = self.now()
            pending = list(s.scalars(select(Notification).where(
                Notification.delivered_at.is_(None), Notification.suppressed_reason.is_(None),
                Notification.delivery_error.is_(None))))
            pending.sort(key=lambda n: (R.PRIORITY_ORDER[n.priority], n.created_at))
            if not pending:
                return 0
            if not cfg.enabled:
                for n in pending:
                    n.suppressed_reason = "Bildirimler kapalı"
                return 0
            if R.in_quiet_hours(now, cfg):
                return 0  # sessiz saat bitince teslim edilir
            day_start = R.local_day_start(now, cfg)
            sent_today = s.scalar(select(func.count()).select_from(Notification).where(
                Notification.delivered_at >= day_start.astimezone(timezone.utc))) or 0
            for n in pending:
                opp = s.get(Opportunity, n.opportunity_id) if n.opportunity_id else None
                if opp is not None and not R.category_enabled(opp, cfg):
                    n.suppressed_reason = "Bu kategori için bildirimler kapalı"
                    continue
                if opp is not None and n.notification_type in (T.DEADLINE_TODAY, T.DEADLINE_1D, T.DEADLINE_3D,
                                                               T.DEADLINE_7D) \
                        and (opp.deadline is None or opp.deadline < now.astimezone(cfg.tz()).date()):
                    n.suppressed_reason = "Son tarih geçti"
                    continue
                if cfg.daily_limit and sent_today >= cfg.daily_limit and n.priority != P.CRITICAL:
                    if n.notification_type in (T.DEADLINE_1D, T.DEADLINE_3D, T.DEADLINE_7D):
                        continue  # kaybolmasın: yarın (son tarih geçmediyse) teslim edilir
                    n.suppressed_reason = "Günlük bildirim sınırı aşıldı"
                    continue
                try:
                    self.notifier.show(self._toast(n, opp))
                    n.delivered_at = now
                    sent_today += 1
                    delivered += 1
                except Exception as e:  # noqa: BLE001
                    log.exception("Bildirim gösterilemedi")
                    n.delivery_error = str(e)[:500]
        if delivered:
            bus.publish("notifications.changed")
        return delivered

    @staticmethod
    def _toast(n: Notification, opp: Opportunity | None) -> Toast:
        url = cal = None
        if opp is not None:
            url = opp.official_url or opp.application_url or (opp.sources[0].url if opp.sources else None)
            d = opp.current_date_obj()
            if d is not None:
                try:
                    cal = write_ics(opp.id, opp.title, d.value, url)
                except OSError:
                    cal = None
        return Toast(title=n.title, body=n.body, priority=n.priority.value, opportunity_id=n.opportunity_id,
                     url=url, calendar_file=cal, notification_id=n.id)

    # ------------------------------------------------------------------ #
    # Kullanıcı işlemleri
    # ------------------------------------------------------------------ #
    def snooze(self, notification_id: int, hours: int = 24) -> bool:
        """"Daha sonra": aynı fırsat için belirtilen süre sonra yeniden hatırlatır."""
        with self._lock, self.db.session() as s:
            n = s.get(Notification, notification_id)
            if n is None or n.opportunity_id is None:
                return False
            n.read_at = n.read_at or self.now()
            s.add(Reminder(opportunity_id=n.opportunity_id, reminder_type=T.APPLICATION_FOLLOWUP,
                           remind_at=self.now() + timedelta(hours=hours)))
        bus.publish("notifications.changed")
        return True

    def mark_read(self, notification_ids: list[int] | None = None) -> None:
        with self.db.session() as s:
            q = select(Notification).where(Notification.read_at.is_(None))
            if notification_ids is not None:
                q = q.where(Notification.id.in_(notification_ids))
            for n in s.scalars(q):
                n.read_at = self.now()
        bus.publish("notifications.changed")

    def unread_count(self) -> int:
        with self.db.session() as s:
            return s.scalar(select(func.count()).select_from(Notification).where(
                Notification.read_at.is_(None), Notification.delivered_at.isnot(None))) or 0

    def send_test(self) -> bool:
        with self._lock, self.db.session() as s:
            n = self._create(s, T.NEW_OPPORTUNITY, P.LOW, "FırsatRadar AI test bildirimi",
                             "Bildirimler çalışıyor. Bu bir deneme bildirimidir.", f"test:{self.now().isoformat()}")
            if n is None:
                return False
            try:
                s.flush()
                self.notifier.show(self._toast(n, None))
                n.delivered_at = self.now()
                return True
            except Exception as e:  # noqa: BLE001
                n.delivery_error = str(e)[:500]
                return False


def record_delivery_failure(db: Database, notification_id: int | None, error: Exception) -> None:
    """Arayüz iş parçacığında sonradan başarısız olan gösterimi kaydeder ("gönderildi" kalmasın)."""
    if notification_id is None:
        return
    with db.session() as s:
        n = s.get(Notification, notification_id)
        if n is not None:
            n.delivered_at = None
            n.delivery_error = str(error)[:500]
    bus.publish("notifications.changed")
