"""Eşleştirme sonucunu plandaki çıktı formatında (bölüm 6.3) metne çevirir."""

from __future__ import annotations

from app.ai.scorer import CRITERIA_LABELS
from app.database.models import Opportunity, OpportunityMatch
from app.ui_text import fmt_date, fmt_datetime


def format_match(o: Opportunity, m: OpportunityMatch, project_names: dict[int, str], tz: str) -> str:
    lines = [f"FIRSAT ADI:\n{o.title}", "", f"UYGUNLUK:\n{m.score:.0f}/100"]
    if m.hard_blockers:
        lines += ["", "ENGELLER:"] + [f"- {b}" for b in m.hard_blockers]
    if m.reasons:
        lines += ["", "NEDEN UYGUN?"] + [f"- {r}" for r in m.reasons[:6]]
    related = [project_names[p] for p in m.related_project_ids if p in project_names]
    if related:
        lines += ["", "İLGİLİ PROJELER:"] + [f"- {n}" for n in related]
    if m.gaps:
        lines += ["", "EKSİKLER:"] + [f"- {g}" for g in m.gaps[:6]]
    if m.recommendation:
        lines += ["", f"ÖNERİ:\n{m.recommendation}"]
    sources = [s.url for s in o.sources]
    lines += ["", "KAYNAK:", *(f"- {u}" for u in sources[:3])]
    dl = o.deadline
    verification = {"verified_official": "Resmî kaynak", "secondary_source": "İkincil kaynak",
                    "unverified": "Doğrulanmadı", "suspicious": "Şüpheli", "demo": "DEMO"}[o.verification.value]
    lines += ["", "DOĞRULAMA:", f"{verification} / son kontrol {fmt_datetime(o.last_checked_at, tz)}",
              f"Son başvuru: {fmt_date(dl) if dl else 'doğrulanmadı'}"]
    lines += ["", "PUAN DÖKÜMÜ:"] + [f"- {CRITERIA_LABELS[k]}: {v:g}" for k, v in (m.score_breakdown or {}).items()]
    return "\n".join(lines)
