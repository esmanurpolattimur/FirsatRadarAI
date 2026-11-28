"""Bildirim kuralları: öncelikler, sessiz saatler, takip edilen fırsatlar, metinler.

Saf fonksiyonlardır; veritabanına yazmaz. Bölüm 8.1–8.2'deki tablolar burada
uygulanır.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.database.models import (
    ApplicationStatus, NotificationPriority as P, NotificationType as T, Opportunity, OpportunityStatus,
)
from app.ui_text import fmt_date

# Son başvuru hatırlatmaları: kaç gün önce → (tür, öncelik)
DEADLINE_REMINDERS: dict[int, tuple[T, P]] = {
    7: (T.DEADLINE_7D, P.MEDIUM),
    3: (T.DEADLINE_3D, P.MEDIUM),
    1: (T.DEADLINE_1D, P.HIGH),
    0: (T.DEADLINE_TODAY, P.CRITICAL),
}
PRIORITY_ORDER = {P.CRITICAL: 0, P.HIGH: 1, P.MEDIUM: 2, P.LOW: 3}
ACTIVE_APPLICATION = {ApplicationStatus.DISCOVERED, ApplicationStatus.REVIEWING, ApplicationStatus.ELIGIBLE,
                      ApplicationStatus.PREPARING}
INACTIVE_OPPORTUNITY = {OpportunityStatus.CLOSED, OpportunityStatus.CANCELLED}
GROUP_THRESHOLD = 3
GROUPED_MARKER = "Toplu bildirimde yer aldı"  # iç kayıt: geçmişte gösterilmez  # bir partide bundan fazla çok uygun fırsat → tek toplu bildirim


@dataclass(frozen=True)
class NotificationSettings:
    enabled: bool
    quiet_start: time | None
    quiet_end: time | None
    daily_limit: int
    min_score: float
    reminder_min_score: float
    categories: dict[str, bool]
    reminder_days: tuple[int, ...]
    reminder_hour: int
    timezone: str

    @classmethod
    def from_store(cls, get) -> "NotificationSettings":
        quiet = get("notifications.quiet_hours") or {}

        def parse(v):
            try:
                h, m = (int(x) for x in str(v).split(":"))
                return time(h, m)
            except (ValueError, TypeError):
                return None

        def num(key, default):
            value = get(key)
            return default if value is None else value  # 0 geçerli bir değerdir ("or" kullanılmaz)

        return cls(
            enabled=bool(get("notifications.enabled")),
            quiet_start=parse(quiet.get("start")), quiet_end=parse(quiet.get("end")),
            daily_limit=int(num("notifications.daily_limit", 0)),
            min_score=float(num("notifications.min_match_score", 70)),
            reminder_min_score=float(num("notifications.reminder_min_score", 80)),
            categories=dict(get("notifications.categories") or {}),
            reminder_days=tuple(sorted({int(d) for d in (get("deadline_reminder_days") or [7, 3, 1, 0])},
                                       reverse=True)),
            reminder_hour=int(num("notifications.reminder_hour", 9)),
            timezone=get("timezone") or "Europe/Istanbul",
        )

    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


def in_quiet_hours(now: datetime, s: NotificationSettings) -> bool:
    if s.quiet_start is None or s.quiet_end is None or s.quiet_start == s.quiet_end:
        return False
    t = now.astimezone(s.tz()).time()
    if s.quiet_start < s.quiet_end:
        return s.quiet_start <= t < s.quiet_end
    return t >= s.quiet_start or t < s.quiet_end  # gece yarısını aşan aralık (ör. 23:00–08:00)


def local_day_start(now: datetime, s: NotificationSettings) -> datetime:
    local = now.astimezone(s.tz())
    return datetime.combine(local.date(), time(0, 0), s.tz())


def reminder_time(deadline: date, days_before: int, s: NotificationSettings) -> datetime:
    return datetime.combine(deadline - timedelta(days=days_before), time(s.reminder_hour, 0), s.tz())


def category_enabled(opp: Opportunity | None, s: NotificationSettings) -> bool:
    if opp is None:
        return True
    return s.categories.get(opp.category.value, True)


def general_match(opp: Opportunity):
    return next((m for m in opp.matches if m.project_id is None), None)


def is_strong_match(opp: Opportunity, s: NotificationSettings) -> bool:
    m = general_match(opp)
    return bool(m and m.score >= s.min_score and not m.hard_blockers and opp.status not in INACTIVE_OPPORTUNITY
                and not opp.is_demo)


def is_tracked(opp: Opportunity, s: NotificationSettings) -> bool:
    """Son tarih hatırlatması gönderilecek fırsatlar: aktif başvurusu olanlar veya çok uygun olanlar."""
    if opp.status in INACTIVE_OPPORTUNITY or opp.is_demo:
        return False
    if any(a.status in ACTIVE_APPLICATION for a in opp.applications):
        return True
    if any(a.status not in ACTIVE_APPLICATION for a in opp.applications):
        return False  # başvuru yapıldı / vazgeçildi → hatırlatma yok
    # Takip edilmeyen fırsatlar için ayrı ve daha yüksek eşik: her "çok uygun" ilana 4 hatırlatma
    # gönderilirse bildirimler gürültüye dönüşür.
    m = general_match(opp)
    return is_strong_match(opp, s) and m.score >= s.reminder_min_score


# --------------------------------------------------------------------------- #
# Metinler (bölüm 8.3)
# --------------------------------------------------------------------------- #

def _related(opp: Opportunity, project_names: dict[int, str]) -> str | None:
    m = general_match(opp)
    names = [project_names[i] for i in (m.related_project_ids if m else []) if i in project_names]
    return ", ".join(names[:2]) if names else None


def _deadline_text(opp: Opportunity) -> str:
    d = opp.current_date_obj()
    if d is None:
        return "doğrulanmadı"
    return fmt_date(d.value) + ("" if d.is_official else " (resmî olarak doğrulanmadı)")


def high_match_text(opp: Opportunity, project_names: dict[int, str]) -> tuple[str, str]:
    m = general_match(opp)
    lines = [f"Program: {opp.title}", f"Uygunluk: %{m.score:.0f}", f"Son başvuru: {_deadline_text(opp)}"]
    rel = _related(opp, project_names)
    if rel:
        lines.append(f"İlgili proje: {rel}")
    if m.recommendation:
        lines.append(f"Öneri: {m.recommendation}")
    return "Çok uygun yeni fırsat", "\n".join(lines)


def grouped_high_match_text(opps: list[Opportunity]) -> tuple[str, str]:
    top = sorted(opps, key=lambda o: -general_match(o).score)[:3]
    lines = [f"• %{general_match(o).score:.0f} {o.title}" for o in top]
    if len(opps) > 3:
        lines.append(f"… ve {len(opps) - 3} fırsat daha (Sana özel ekranında).")
    return f"{len(opps)} çok uygun yeni fırsat", "\n".join(lines)


def deadline_text(opp: Opportunity, days: int, project_names: dict[int, str]) -> tuple[str, str]:
    when = {0: "Son gün bugün", 1: "Son başvuruya 1 gün kaldı"}.get(days, f"Son başvuruya {days} gün kaldı")
    lines = [opp.title, f"Son başvuru: {_deadline_text(opp)}"]
    rel = _related(opp, project_names)
    if rel:
        lines.append(f"İlgili proje: {rel}")
    return when, "\n".join(lines)


def opened_text(opp: Opportunity) -> tuple[str, str]:
    return "Başvurular açıldı", f"{opp.title}\nSon başvuru: {_deadline_text(opp)}"


def digest_text(source_name: str, count: int) -> tuple[str, str]:
    return "Yeni fırsatlar bulundu", f"{source_name} kaynağında {count} yeni ilan bulundu. Çok uygun olanlar ayrıca bildirilir."


def source_error_text(source_name: str, failures: int, error: str | None) -> tuple[str, str]:
    first = (error or "").splitlines()[0][:160] if error else "bilinmeyen hata"
    return "Kaynak taranamıyor", f"{source_name} art arda {failures} kez taranamadı: {first}"
