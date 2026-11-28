# Geliştirme ilerlemesi

## Aşama 1 — Proje altyapısı ve veritabanı ✅

**Yapılanlar**
- Proje iskeleti, `config.py` (veri klasörü; paketlenmiş sürümde `%APPDATA%\FirsatRadarAI`).
- Dönen dosya loglama, katmanlar arası olay yolu (`event_bus`).
- SQLAlchemy 2 modeli: plandaki 17 tablo + `opportunity_dates` (tarih kanıtı ve
  değişiklik geçmişi) + `schema_version`.
- Bütün zaman damgaları UTC olarak saklanıp saat dilimli okunur; saat dilimsiz
  datetime yazımı reddedilir. Varsayılan gösterim dilimi `Europe/Istanbul`.
- Repository katmanı: tekrarsız ekleme/güncelleme, kaynak birleştirme, tarih
  geçmişi, resmî tarih koruması, tarihe göre durum güncelleme, kaynak tarama
  kaydı ve sağlık takibi, başvuru durumları (gönderim için kullanıcı onayı
  zorunlu), görevler, ayarlar (gizli anahtar kaydı reddedilir).
- SQLite çevrim içi yedekleme ve doğrulamalı geri yükleme.
- Başlangıç verisi: profil, 17 beceri, 16 ilgi alanı, 7 proje, 16 kaynak.
- 28 otomatik test (hepsi geçiyor).

**Testte bulunan ve düzeltilen hata**
- Aynı duyuru listesi sayfasından gelen farklı ilanlar tek kayıtta
  birleşiyordu. URL eşleşmesine dönem ve başlık benzerliği (≥0,85) şartı eklendi.

**Bilinen kısıtlar**
- Testler Linux'ta çalıştırıldı; Windows'ta henüz denenmedi.
- Beceri seviyeleri planda belirtilmediği için hepsi "orta" girildi.
- Hiçbir kaynağın adaptörü yok (`integration_verified=False`). LinkedIn ve
  Kariyer.net kullanım koşulları nedeniyle varsayılan olarak pasif.
- Metin benzerliğiyle tekrar tespiti (TF-IDF vb.) Aşama 4–5'te eklenecek.

## Sıradaki: Aşama 2 — Masaüstü arayüzü (PySide6)
