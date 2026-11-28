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

## Aşama 2 — Masaüstü arayüzü (PySide6) ✅

**Yapılanlar**
- Koyu lacivert tema, mor/mavi vurgular, kart tabanlı düzen, sol navigasyon (plandaki 14 ekran).
- Dashboard: günün yeni fırsatları, açık fırsatlar, 30 gün içindeki son tarihler, başvuru
  sayıları, kaynak sağlığı, son tarama zamanı. Veri yoksa dürüst boş durum mesajları.
- Fırsat listesi (Keşfet, Yarışmalar, Stajlar, Girişimcilik, Akademi): arama, durum filtresi,
  sıralama; kapanan ilanlar varsayılan olarak gizli. Resmî olarak doğrulanmamış tarih “?” ve
  turuncu renkle işaretli.
- Fırsat detayı: bilgiler, tarihler + kanıt + güven seviyesi + değişiklik geçmişi, bütün
  kaynak bağlantıları.
- Profil ve projeler, kaynak yönetimi, başvurular, ayarlar (yedekle / geri yükle) ekranları.
- Henüz yapılmamış modüller (Sana özel, Hazırlık, Takvim, Bildirimler) hangi aşamada
  geleceğini söyleyen ekranlarla gösteriliyor; tamamlanmış gibi gösterilmiyor.
- Sistem tepsisi: pencere kapatılınca tepsiye küçülür (ayarla kapatılabilir), tepsiden
  Göster / Çıkış.
- `python main.py demo` ile arayüzü denemek için 4 DEMO kayıt eklenebilir
  (`--remove` ile silinir). DEMO kayıtlar her yerde açıkça işaretlidir.
- 3 arayüz duman testi eklendi; toplam 31 test geçiyor.

**Bilinen kısıtlar**
- Arayüz Linux'ta ekransız modda test edildi; Windows'ta gerçek pencere, tepsi ve görev
  çubuğu simgesi henüz denenmedi.
- Profil/proje düzenleme yok (Aşama 3).

## Aşama 3 — Kullanıcı profili ve proje portföyü ✅

**Yapılanlar**
- `app/portfolio/`: profil, beceri, ilgi alanı ve proje yönetimi; arayüzden bağımsız iş
  mantığı ve Türkçe hata mesajlı doğrulama (zorunlu alanlar, sınıf aralığı, e-posta, web
  adresi, tekrarlı ad kontrolü). Değişiklikte `profile.changed` / `portfolio.changed`
  olayları yayınlanır (Aşama 5'te eşleştirmeyi yeniden tetiklemek için).
- “Profil ve projeler” ekranı üç sekme:
  - **Profil:** akademik, kişisel (vatandaşlık, İngilizce seviyesi) ve hedef bilgileri.
  - **Beceriler ve ilgi alanları:** beceri ekle/düzenle/sil, seviye, kanıt bağlantısı, son
    güncelleme tarihi; ilgi alanı ekle/sil ve önem katsayısı (0,5–3).
  - **Projeler:** plandaki bütün alanlar (problem, çözüm, teknolojiler, alanlar, aşama, takım,
    danışman, GitHub, demo, sunum dosyası, hedef sektör, ticarileşme, fikrî mülkiyet). Eksik
    alan uyarısı, kaydedilmemiş değişiklik uyarısı, silme onayı.
- Açılır kutu ve sayı kutusu okları temaya uygun hale getirildi.
- 14 yeni test; toplam 45 test geçiyor.

**Testte bulunan ve düzeltilen hata**
- Tekrar kontrolü Türkçe büyük “İ” harfini yanlış küçültüyordu (“TEKNOLOJİLERİ” ile
  “teknolojileri” farklı sayılıyordu). Bütün ad karşılaştırmaları Türkçe uyumlu
  normalizasyona geçirildi.

**Bilinen kısıtlar**
- Başlangıçtaki 7 projenin açıklama, problem, çözüm ve teknoloji bilgileri boş; doldurulması
  Aşama 5'teki eşleştirme kalitesini doğrudan etkiler.

## Sıradaki: Aşama 4 — Fırsat toplama motoru
