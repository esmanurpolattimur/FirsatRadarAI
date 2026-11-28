"""Son başvuru hatırlatmalarını `reminders` tablosunda planlar.

Hatırlatmalar veritabanında durduğu için uygulama yeniden başlatıldığında
kaybolmaz. Son tarih değişirse eski hatırlatmalar iptal edilir, yenileri
planlanır; fırsat takipten çıkarsa (kapandı, başvuru yapıldı, puan düştü)
gönderilmemiş hatırlatmaları iptal edilir.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database.models import NotificationType, Opportunity, Reminder
from app.notifications.notification_rules import (
    DEADLINE_REMINDERS, NotificationSettings, is_tracked, local_day_start, reminder_time,
)

DEADLINE_TYPES = {t for t, _ in DEADLINE_REMINDERS.values()}


def desired_reminders(opp: Opportunity, now: datetime, s: NotificationSettings) -> set[tuple[NotificationType, datetime]]:
    deadline = opp.deadline
    if deadline is None or not is_tracked(opp, s):
        return set()
    today_start = local_day_start(now, s)
    out = set()
    for days in s.reminder_days:
        if days not in DEADLINE_REMINDERS:
            continue
        at = reminder_time(deadline, days, s)
        # Geçmiş günlerin hatırlatması gönderilmez (ör. ilan son tarihe 2 gün kala bulunduysa
        # 7 ve 3 gün hatırlatmaları atlanır); bugünün saati geçmişse hemen gönderilir.
        if at >= today_start:
            out.add((DEADLINE_REMINDERS[days][0], at))
    return out


def sync_reminders(session: Session, now: datetime, s: NotificationSettings) -> tuple[int, int]:
    """Bütün fırsatların hatırlatmalarını günceller. (eklenen, iptal edilen) döner."""
    added = cancelled = 0
    opps = session.scalars(select(Opportunity).options(
        selectinload(Opportunity.dates), selectinload(Opportunity.matches), selectinload(Opportunity.applications)))
    existing: dict[int, list[Reminder]] = {}
    for r in session.scalars(select(Reminder).where(Reminder.is_sent.is_(False), Reminder.is_cancelled.is_(False),
                                                    Reminder.reminder_type.in_(DEADLINE_TYPES))):
        existing.setdefault(r.opportunity_id, []).append(r)
    for opp in opps:
        want = desired_reminders(opp, now, s)
        have = existing.get(opp.id, [])
        have_keys = {(r.reminder_type, r.remind_at) for r in have}
        for r in have:
            if (r.reminder_type, r.remind_at) not in want:
                r.is_cancelled = True
                cancelled += 1
        for rtype, at in want - have_keys:
            already = session.scalar(select(Reminder).where(Reminder.opportunity_id == opp.id,
                                                            Reminder.reminder_type == rtype,
                                                            Reminder.remind_at == at))
            if already is None:
                session.add(Reminder(opportunity_id=opp.id, reminder_type=rtype, remind_at=at))
                added += 1
            elif already.is_cancelled and not already.is_sent:
                already.is_cancelled = False  # tekrar takibe alındı
                added += 1
    session.flush()
    return added, cancelled


def due_reminders(session: Session, now: datetime) -> list[Reminder]:
    return list(session.scalars(select(Reminder).where(
        Reminder.is_sent.is_(False), Reminder.is_cancelled.is_(False), Reminder.remind_at <= now)
        .order_by(Reminder.remind_at)))
