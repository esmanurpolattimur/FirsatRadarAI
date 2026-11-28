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

## Aşama 4 — Fırsat toplama motoru ✅

**Yapılanlar**
- `PoliteHttpClient`: robots.txt kontrolü (4xx → serbest, 5xx/erişilemez → yasak), alan adı
  başına hız sınırı, 429/5xx/bağlantı hatalarında üstel geri çekilme ve `Retry-After`,
  5 MB yanıt sınırı. 401/403 ve CAPTCHA sayfaları **aşılmaz**, ayrı hata olarak raporlanır.
- İşlem hattı: HTML → güvenli düz metin, Türkçe/İngilizce tarih çıkarımı (kanıt parçasıyla),
  kural tabanlı sınıflandırma, tutarlılık kontrolü (3 yıldan uzak tarihler atılır, ters
  başlangıç/bitiş şüpheli işaretlenir), tekrarsız kayıt.
- Gerçek veriyle test edilmiş 3 adaptör + elle bağlantı ekleme:

  | Kaynak | Yöntem | İlk taramada |
  |---|---|---|
  | Devpost | Herkese açık JSON servisi | 140 hackathon (tarih, ödül, konum) |
  | TÜBİTAK | Duyuru listesi + detay sayfaları | 29 çağrı/burs duyurusu |
  | TEKNOFEST | Yarışma listesi | 61 yarışma (2026 sezonu, hepsi kapalı) |
  | Elle bağlantı | Sayfa başlığı/açıklaması/tarihleri | — |

- Kaynak yöneticisi: tarama geçmişi (`scan_runs`), kaynak sağlığı (art arda hata sayısı,
  son hata), başarısız/kısmi tarama ayrımı, yeni/güncellenen ilan olayları.
- Zamanlayıcı (APScheduler): 15 dakikada bir vadesi gelen kaynakları tarar. Vade
  veritabanındaki son başarılı taramadan hesaplandığı için yeniden başlatmada kaybolmaz.
- Arayüz: Kaynak yönetiminde “Tüm kaynakları tara”, “Seçili kaynağı tara”, “Bağlantı ekle”
  (arka planda, pencere donmadan); tarama bitince durum çubuğunda özet.
- Komut satırı: `python main.py scan [kaynak]`, `scan --due`, `add-link URL`.
- 53 yeni test (gerçek yanıtlardan küçültülmüş örneklerle, ağsız); toplam 98 test geçiyor.

**Gerçek veriyle testte bulunan ve düzeltilen hatalar**
1. TÜBİTAK çağrı takvimleri tablo halinde; düz metne çevrilince birden çok dönemin tarihleri
   yan yana geliyor. En erken tarih seçildiği için **açık çağrılar (ör. 2209-A) kapanmış
   görünüyordu.** Artık birden fazla farklı son tarih varsa tarih seçilmiyor; ilan “Duyuruldu”
   kalıyor ve açıklamada “birden fazla tarih geçiyor, resmî sayfadan kontrol edin” notu var.
2. Devpost'taki kayıtlı katılımcı sayısı her taramada değiştiği için 140 ilanın tamamı her
   seferinde “güncellendi” sayılıyordu (gereksiz bildirim riski). Bu alan artık saklanmıyor.
3. Tarihten hesaplanan “Kapanmak üzere” durumu her taramada kaynağın “açık” etiketiyle geri
   çevriliyordu. Hesaplanan durumlar artık kaynak etiketiyle ezilmiyor. Tekrar taramada
   güncelleme sayısı 0.
4. Uzun kaynak adresleri fırsat detay penceresini yatayda taşırıyordu; bağlantılar kısaltıldı.

**Bilinen kısıtlar**
- Adaptörü henüz olmayan kaynaklar (Bekliyor): KOSGEB (liste JavaScript ile yükleniyor),
  Kapsül (bu ortamdan yanıt vermedi), EURAXESS, Erasmus+, F6S, MLH, Startup Centrum, T3 Vakfı,
  Techcareer, Toptalent, Youthall. LinkedIn ve Kariyer.net kullanım koşulları nedeniyle pasif.
  Bu kaynaklardaki ilanlar “Bağlantı ekle” ile eklenebilir.
- TEKNOFEST başvuru tarihleri sitede görsel olarak yayınlandığı için tarih çıkarılmıyor;
  yalnızca durum etiketi kullanılıyor.
- TÜBİTAK duyurularının bir kısmında (çok dönemli takvimler) son tarih otomatik belirlenemiyor.
- Benzer başlıklı farklı duyurular (ör. “… Çağrısı Açıldı” ve “… Süresi Uzatıldı”) şimdilik
  ayrı kayıt; metin benzerliğiyle birleştirme Aşama 5'te.
- Tarama ve zamanlayıcı Linux'ta test edildi; Windows'ta arka plan davranışı henüz denenmedi.

## Sıradaki: Aşama 5 — AI analiz ve eşleştirme
