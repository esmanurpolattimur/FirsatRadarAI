"""İlk kurulum verisi: boş kullanıcı profili ve kaynak listesi.

Uygulama kişiseldir: profil, beceriler, ilgi alanları ve projeler her kullanıcı tarafından
ilk açılışta uygulama içinden girilir. Burada hiçbir kişisel bilgi bulunmaz.

Kaynakların hiçbiri için adaptör henüz doğrulanmadı
(`integration_verified=False`). Bir adaptör yazılıp gerçek veriyle test
edildiğinde bu alan True yapılır.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logger import get_logger
from app.database.models import AccessMethod, Source, TrustLevel, User

log = get_logger("seed")

# Tarama sıklıkları (bölüm 4.4): kritik resmî 6s, yarışma/staj 12s, girişimcilik/akademik 24s.
SOURCES = [
    dict(key="tubitak", name="TÜBİTAK", url="https://tubitak.gov.tr/",
         purpose="Destekler, burslar, yarışmalar", categories=["research_grant", "scholarship", "competition"],
         access_method=AccessMethod.OFFICIAL_PAGE, trust_level=TrustLevel.OFFICIAL, scan_interval_hours=6),
    dict(key="teknofest", name="TEKNOFEST", url="https://www.teknofest.org/",
         purpose="Teknoloji yarışmaları", categories=["competition", "entrepreneurship"],
         access_method=AccessMethod.OFFICIAL_PAGE, trust_level=TrustLevel.OFFICIAL, scan_interval_hours=12),
    dict(key="t3vakfi", name="T3 Vakfı", url="https://t3vakfi.org/",
         purpose="Teknoloji ve girişimcilik", categories=["entrepreneurship", "education"],
         access_method=AccessMethod.OFFICIAL_PAGE, trust_level=TrustLevel.OFFICIAL, scan_interval_hours=24),
    dict(key="kosgeb", name="KOSGEB", url="https://www.kosgeb.gov.tr/",
         purpose="Girişimcilik destekleri", categories=["entrepreneurship", "research_grant"],
         access_method=AccessMethod.OFFICIAL_PAGE, trust_level=TrustLevel.OFFICIAL, scan_interval_hours=6),
    dict(key="kapsul", name="Kapsül Teknoloji Platformu", url="https://www.kapsulteknoloji.com/",
         purpose="Girişimcilik programları", categories=["entrepreneurship"],
         access_method=AccessMethod.OFFICIAL_PAGE, trust_level=TrustLevel.OFFICIAL, scan_interval_hours=24),
    dict(key="linkedin", name="LinkedIn Jobs", url="https://www.linkedin.com/jobs/",
         purpose="Staj ve kariyer ilanları", categories=["internship"],
         access_method=AccessMethod.MANUAL, trust_level=TrustLevel.COMMUNITY, scan_interval_hours=12,
         is_active=False,
         terms_note="Kullanım koşulları otomatik veri toplamayı yasaklar. İzinsiz scraping yapılmaz; "
                    "yalnızca kullanıcının eklediği bağlantılar veya izin verilen e-posta bildirimleri kullanılır."),
    dict(key="youthall", name="Youthall", url="https://www.youthall.com/",
         purpose="Genç yetenek programları", categories=["internship"],
         access_method=AccessMethod.OFFICIAL_PAGE, trust_level=TrustLevel.TRUSTED, scan_interval_hours=12),
    dict(key="kariyernet", name="Kariyer.net", url="https://www.kariyer.net/",
         purpose="İş ve staj ilanları", categories=["internship"],
         access_method=AccessMethod.MANUAL, trust_level=TrustLevel.TRUSTED, scan_interval_hours=12,
         is_active=False,
         terms_note="Kullanım koşulları ve robots.txt entegrasyon öncesinde kontrol edilmeli."),
    dict(key="toptalent", name="Toptalent", url="https://toptalent.co/",
         purpose="Yetenek ve staj programları", categories=["internship"],
         access_method=AccessMethod.OFFICIAL_PAGE, trust_level=TrustLevel.TRUSTED, scan_interval_hours=12),
    dict(key="techcareer", name="Techcareer.net", url="https://www.techcareer.net/",
         purpose="Teknoloji eğitimleri ve etkinlikler", categories=["education", "competition", "event"],
         access_method=AccessMethod.OFFICIAL_PAGE, trust_level=TrustLevel.TRUSTED, scan_interval_hours=12),
    dict(key="startupcentrum", name="Startup Centrum", url="https://startupcentrum.com/",
         purpose="Girişimcilik ekosistemi", categories=["entrepreneurship"],
         access_method=AccessMethod.OFFICIAL_PAGE, trust_level=TrustLevel.COMMUNITY, scan_interval_hours=24),
    dict(key="f6s", name="F6S", url="https://www.f6s.com/",
         purpose="Uluslararası hızlandırma programları", categories=["entrepreneurship"],
         access_method=AccessMethod.OFFICIAL_PAGE, trust_level=TrustLevel.COMMUNITY, scan_interval_hours=24),
    dict(key="devpost", name="Devpost", url="https://devpost.com/",
         purpose="Hackathonlar", categories=["competition"],
         access_method=AccessMethod.API, trust_level=TrustLevel.TRUSTED, scan_interval_hours=12),
    dict(key="mlh", name="Major League Hacking", url="https://www.mlh.com/",
         purpose="Uluslararası hackathonlar", categories=["competition"],
         access_method=AccessMethod.OFFICIAL_PAGE, trust_level=TrustLevel.TRUSTED, scan_interval_hours=12),
    dict(key="erasmus", name="Erasmus+", url="https://erasmus-plus.ec.europa.eu/",
         purpose="Uluslararası programlar", categories=["education", "scholarship"],
         access_method=AccessMethod.OFFICIAL_PAGE, trust_level=TrustLevel.OFFICIAL, scan_interval_hours=24),
    dict(key="euraxess", name="EURAXESS", url="https://euraxess.ec.europa.eu/",
         purpose="Araştırma ve staj fırsatları", categories=["research", "internship"],
         access_method=AccessMethod.RSS, trust_level=TrustLevel.OFFICIAL, scan_interval_hours=24),
]


def seed_initial_data(session: Session) -> bool:
    """Veritabanı boşsa başlangıç verisini ekler. Ekleme yaptıysa True döner."""
    if session.scalar(select(User).limit(1)) is not None:
        return False

    session.add(User())  # boş profil; kullanıcı ilk açılışta kendisi doldurur

    existing = set(session.scalars(select(Source.key)))
    for src in SOURCES:
        if src["key"] not in existing:
            session.add(Source(**src))

    session.flush()
    log.info("Başlangıç verisi eklendi: boş profil, %d kaynak.", len(SOURCES))
    return True


_DEFINITION_FIELDS = ("name", "url", "purpose", "categories", "access_method", "trust_level", "terms_note")


def sync_sources(session: Session) -> int:
    """Kaynak tanımlarını günceller (adres değişikliği vb.), eksik kaynakları ekler.

    Kullanıcının değiştirebildiği alanlara (aktiflik, tarama sıklığı) dokunmaz.
    Değişen/eklenen kaynak sayısını döner.
    """
    existing = {s.key: s for s in session.scalars(select(Source))}
    changed = 0
    for definition in SOURCES:
        src = existing.get(definition["key"])
        if src is None:
            session.add(Source(**definition))
            changed += 1
            continue
        for f in _DEFINITION_FIELDS:
            if f in definition and getattr(src, f) != definition[f]:
                setattr(src, f, definition[f])
                changed += 1
    return changed
