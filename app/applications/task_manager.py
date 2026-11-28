"""Fırsat türüne göre hazırlık görevi şablonları (bölüm 10).

Son başvuru tarihi biliniyorsa görevlere geriye doğru hedef tarih verilir
(ör. "Başvuruyu gönder" son tarihten 1 gün önce). Tarih bilinmiyorsa görevler
tarihsiz eklenir; tarih uydurulmaz.
"""

from __future__ import annotations

from datetime import date, timedelta

from app.database.models import OpportunityCategory as C

# (görev, son tarihten kaç gün önce) — None: tarihsiz
TEMPLATES: dict[C, list[tuple[str, int | None]]] = {
    C.ENTREPRENEURSHIP: [
        ("Başvuru şartlarını incele", 14), ("Proje sunumunu güncelle", 10), ("İş modelini hazırla", 8),
        ("Takım bilgilerini düzenle", 6), ("Bütçe dosyasını hazırla", 5), ("Başvuru formunu doldur", 2),
        ("Başvuruyu gönder", 1),
    ],
    C.RESEARCH_GRANT: [
        ("Çağrı metnini ve başvuru şartlarını incele", 21), ("Araştırma problemini netleştir", 18),
        ("Danışman hocanla görüş", 16), ("Literatür taramasını tamamla", 12), ("İş paketlerini ve takvimi oluştur", 9),
        ("Bütçeyi hazırla", 6), ("Proje önerisini yaz ve kontrol ettir", 3), ("Başvuruyu gönder", 1),
    ],
    C.COMPETITION: [
        ("Yarışma kurallarını ve değerlendirme kriterlerini incele", 10), ("Takımı oluştur / takım şartını doğrula", 8),
        ("Proje fikrini ve kapsamı belirle", 6), ("Prototip / demo hazırla", 3), ("Sunum ve video hazırla", 2),
        ("Başvuruyu / gönderimi tamamla", 1),
    ],
    C.INTERNSHIP: [
        ("İlan şartlarını incele (sınıf, zorunlu staj, şehir)", 7), ("Özgeçmişi ilana göre güncelle", 5),
        ("Ön yazı hazırla", 4), ("GitHub ve proje bağlantılarını gözden geçir", 3), ("Başvuruyu gönder", 1),
    ],
    C.SCHOLARSHIP: [
        ("Burs şartlarını incele", 10), ("Gerekli belgeleri topla (transkript, öğrenci belgesi)", 7),
        ("Referans mektubu iste", 7), ("Niyet mektubunu yaz", 4), ("Başvuruyu gönder", 1),
    ],
    C.EDUCATION: [
        ("Program içeriğini ve şartları incele", 5), ("Başvuru formunu doldur", 2), ("Başvuruyu gönder", 1),
    ],
    C.RESEARCH: [
        ("Araştırma grubunu ve konuyu incele", 10), ("Özgeçmiş ve niyet mektubu hazırla", 6),
        ("Danışman/referans iste", 6), ("Başvuruyu gönder", 1),
    ],
}
DEFAULT_TEMPLATE: list[tuple[str, int | None]] = [
    ("İlan şartlarını incele", 7), ("Gerekli belgeleri hazırla", 4), ("Başvuruyu gönder", 1),
]


def tasks_for(category: C, deadline: date | None, today: date) -> list[tuple[str, date | None]]:
    """Şablondaki görevleri hedef tarihleriyle döner. Geçmişe düşen tarihler bugüne çekilir."""
    out = []
    for title, before in TEMPLATES.get(category, DEFAULT_TEMPLATE):
        due = None
        if deadline is not None and before is not None:
            due = max(deadline - timedelta(days=before), min(today, deadline))
        out.append((title, due))
    return out
