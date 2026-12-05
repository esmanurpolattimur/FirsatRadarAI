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
- Başlangıç verisi: boş profil ve 16 kaynak (kişisel veri yüklenmez; ilk açılışta profil oluşturma penceresi).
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
- Kullanıcının projelerinin açıklama, problem, çözüm ve teknoloji bilgilerini doldurması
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

## Aşama 5 — AI analiz ve eşleştirme ✅

**Yöntem (planın 6.4 “ilk sürüm”ü; ağır yerel model yok)**
- **İki dilli kavram sözlüğü** (`app/ai/lexicon.py`, 37 kavram): “bilgisayarlı görü”, “computer
  vision”, “OpenCV” aynı kavrama eşlenir; Türkçe ekler ve İngilizce çoğullar tanınır, kısa
  kısaltmalar (“ai”, “ml”) yalnızca tam kelime eşleşir. Alt kavramlar üst kavramı kapsar
  (makine öğrenmesi → yapay zekâ).
- **Şart çıkarımı** (`app/ai/requirements.py`): hedef kitle (lisans, yüksek lisans, doktora,
  doktora sonrası, akademisyen, şirket/KOBİ, öğretmen, lise), sınıf, takım, vatandaşlık/ikamet,
  yaş, İngilizce — her biri ilan metninden kanıt parçasıyla `opportunity_requirements`'a yazılır.
- **Puanlama** (`app/ai/scorer.py`): plandaki 7 ölçüt ve ağırlıklar (ayarlardan değiştirilebilir).
  Her ölçüt Türkçe gerekçe ve eksik üretir. Proje uyumunda kavram örtüşmesi + scikit-learn TF-IDF
  kosinüs benzerliği.
- **Zorunlu şart engelleri** puandan ayrı gösterilir ve puanı 25 ile sınırlar (ör. doktora/KOBİ
  programları, yabancı ülke ikamet şartı). Yurt dışında yüz yüze etkinlikler gerekçesiyle 60 ile
  sınırlanır (plan ağırlıklarında konum yalnızca 5 puan olduğu için).
- Sonuçlar `opportunity_matches`'e yazılır: genel eşleşme + her ilgili proje için ayrı satır.
- Yeni/güncellenen ilan ve profil/proje değişikliğinde otomatik yeniden puanlama (olay yolu).
  230 ilan < 1 saniyede puanlanıyor.
- Duyuru eki farklı başlıklar birleştiriliyor (“… Çağrısı Açıldı” + “… Süresi Uzatıldı” → tek
  kayıt, son tarih geçmişi korunur; farklı dönemler ayrı kalır).

**Arayüz ve komutlar**
- “Sana özel” ekranı: puana göre sıralı kartlar (gerekçe, eksik, engel, ilgili projeler, öneri),
  kategori ve en düşük puan filtresi; kapanan/engelli ilanlar varsayılan olarak gizli.
- Fırsat detayında puan dökümü, çıkarılan şartlar ve kanıtları; listelerde “Uygunluk” sütunu
  (engel varsa ⚠); panoda en uygun 5 fırsat.
- `python main.py match -n 5`: plandaki 6.3 formatında çıktı.
- 25 yeni test; toplam 123 test geçiyor.

**Gerçek veriyle ayarlama sırasında bulunan ve düzeltilen hatalar**
1. “Yüksek lisans bursu” içindeki “lisans burs” ve “doktora öğrencileri” içindeki “öğrenci”
   yanlış eşleşiyordu → doktora/yüksek lisans programları lisans öğrencisine açık görünecekti.
   Özel gruplar önce bulunup metinden çıkarılıyor.
2. “STAR Lisans ve STAR Öğretmen” başlığında tek başına “Lisans” tanınmadığı için program
   öğretmenlere özel sanılıp engelleniyordu.
3. Profil “yapay zekâ” kelimesini içermediği için (beceriler: makine öğrenmesi, derin öğrenme…)
   sistem “yapay zekâ becerin yok” diyordu → kavram kapsama kuralı.
4. Her TÜBİTAK metninde geçen “araştırma” kelimesi yüzünden aynı proje her çağrıyla “uyumlu”
   görünüyordu → genel kavramlar tek başına proje eşleşmesi saymıyor.
5. Kavram kalıpları ekli/çoğul kelimeleri (“startups”, “girişimciler”, “yapay zekânın”)
   kaçırıyordu.

**Bilinen kısıtlar**
- Puanlar ilan metninden kural tabanlı çıkarıma dayanır; metinde olmayan şart bilinemez.
  TÜBİTAK açıklamaları 1500 karakterle sınırlı olduğu için bazı şartlar görünmeyebilir.
- Hedef kitle başlıkta değil yalnızca metinde geçiyorsa engel üretilmez; “doğrulanmalı” denir.
- 7 başlangıç projesinin açıklama/teknoloji bilgileri boş olduğu için proje uyumu şu an çoğunlukla
  proje adı ve alanlarından hesaplanıyor.
- LLM ile ilan analizi (V1.5) henüz yok.

## Aşama 6 — Bildirim sistemi ✅

**Bildirim türleri (bölüm 8.1)**

| Olay | Ne zaman | Öncelik |
|---|---|---|
| Yeni fırsatlar | Tarama başına tek özet | Düşük |
| Çok uygun yeni fırsat | Puan ≥ “çok uygun” eşiği (70), engelsiz, açık. 3'ten fazlaysa tek toplu bildirim | Yüksek |
| Başvuru açıldı | Durum “yakında/duyuruldu”dan “açık”a geçti ve resmî kaynakta doğrulandı | Orta |
| Son başvuruya 7 / 3 gün | Saat 09:00 (ayarlanabilir) | Orta |
| Son başvuruya 1 gün | 09:00 | Yüksek |
| Son gün | 09:00 | Kritik |
| Kaynak hatası | Kaynak art arda 3 kez taranamadığında, her hata serisinde bir kez | Orta |
| Daha sonra hatırlat | Kullanıcı ertelediğinde, 1 gün sonra | Orta |

- Son tarih hatırlatmaları yalnızca **takip edilen** fırsatlar için: aktif başvurusu olanlar
  veya puanı **hatırlatma eşiğinin (80)** üstündekiler. Başvuru yapıldı/vazgeçildi, ilan kapandı
  veya puan düştüyse bekleyen hatırlatmalar iptal edilir.
- Hatırlatmalar `reminders` tablosunda planlanır: yeniden başlatmada kaybolmaz; son tarih
  değişirse yeniden planlanır. Son tarihe az kala bulunan ilanlarda geçmiş günlerin hatırlatması
  atlanır.
- Teslim kuralları: sessiz saatlerde bekletme (gece yarısını aşan aralık desteklenir), günlük
  sınır (kritikler hariç), kategori bazında kapatma, son tarihi geçmiş hatırlatmaları bastırma.
  Her bildirim benzersiz anahtarla bir kez oluşur; bastırılan ve gösterilemeyenler nedeniyle
  geçmişte kalır.
- Göstericiler: Windows'ta **winotify** (Windows bildirim merkezi; “İlanı Gör” ve “Takvime Ekle”
  düğmeleri), diğer durumlarda sistem tepsisi balonu (tıklayınca fırsat detayı açılır).
  “Takvime Ekle” son başvuru tarihini `.ics` dosyası olarak (1 gün önce alarmıyla) açar.
- Bildirimler ekranı: geçmiş, durum/bastırılma nedeni, okundu, “Daha sonra hatırlat”, deneme
  bildirimi; menüde okunmamış sayısı.
- Ayarlar ekranı düzenlenebilir: bildirimler açık/kapalı, sessiz saatler, günlük sınır, iki
  eşik, hatırlatma saati, kategoriler, tepsiye küçültme, **Windows açılışında başlat** (yalnızca
  kullanıcı açarsa; `HKCU\...\Run`, `--minimized` ile tepside başlar).
- Zamanlayıcı her dakika bildirim kontrolü yapar. Komut satırı: `python main.py notify`,
  `notify --test`, `notify --history 20`.
- 17 yeni test (sabit saatle): toplam 140 test geçiyor.

**Uçtan uca deneme (gerçek Devpost taraması, boş veritabanı)**
- Tarama → 1 özet bildirimi; otomatik puanlama → 48 çok uygun ilan için 1 toplu bildirim;
  son tarih hatırlatma eşiğini geçen 15 ilan için 60 hatırlatma planlandı; ikinci çalıştırmada
  tekrar bildirim yok.

**Bu aşamada verilen tasarım kararı**
- İlk denemede hatırlatmalar “çok uygun” eşiğine (70) bağlıydı; 48 hackathon için 4'er
  hatırlatma planlanıyordu, bu da her gün günlük sınırı dolduracaktı. Hatırlatmalar için ayrı
  eşik (varsayılan 80) eklendi; takip edilen başvurular eşikten bağımsız hatırlatılır.

**Bilinen kısıtlar**
- **Windows bildirimleri bu ortamda gerçek olarak test edilemedi** (Linux). Windows
  göstericisi winotify ile yazıldı ve kurulamazsa tepsi balonuna düşecek şekilde korundu;
  Windows'ta deneme bildirimi ile doğrulanmalı. Windows başlangıç kaydı sahte kayıt defteriyle
  test edildi.
- Windows bildirimindeki düğmeler tarayıcıyı/takvim dosyasını açar; uygulama içinde işlem
  (ör. “Daha sonra”) bildirim merkezinden yapılamaz, Bildirimler ekranından yapılır.
- Hazırlık hatırlatmaları (tahmini dönemler) Aşama 8'de, başvuru takibi hatırlatmaları
  Aşama 7'de eklenecek.

## Aşama 7 — Takvim ve başvuru yönetimi ✅

**Başvuru yönetimi (`app/applications/`)**
- Fırsat detayından, “Sana özel” kartlarından tek tıkla **takibe alma**; aynı fırsat iki kez
  takibe alınmaz.
- Kategoriye göre hazır **görev şablonları** (girişimcilik şablonu plandaki bölüm 10 örneğinin
  aynısı; TÜBİTAK tipi çağrılar için bölüm 7.2'deki hazırlık adımları). Son tarih biliniyorsa
  görevlere geriye doğru hedef tarih verilir; bilinmiyorsa tarih uydurulmaz.
- Plandaki 9 başvuru durumu; durum geçmişi saklanır. **“Başvuru yapıldı” yalnızca onay
  penceresiyle** işaretlenir; kabul/ret için önce gönderim onayı gerekir. Uygulama hiçbir yere
  başvuru göndermez.
- Görev ekle/sil/sırala/tamamla, hedef tarih değiştir; başvuru notları; takipten çıkarma.
- Takibe alınan fırsatlar puandan bağımsız olarak son tarih hatırlatmalarına girer; başvuru
  gönderilince/vazgeçilince hatırlatmalar iptal olur.

**Başvuru takibi bildirimleri (bölüm 8.1 “Kullanıcı tamamlamadıysa”)**
- Günü gelen veya geciken görevler için günde en fazla bir “Yapılacaklar” bildirimi.
- Son tarihi geçtiği halde “Hazırlanıyor/Başvuruya uygun” kalan başvurular için
  “Başvuruyu gönderdin mi?” sorusu (bir kez).

**Takvim**
- Ay görünümü: resmî son tarihler (kırmızı), doğrulanmamış son tarihler (turuncu), görevler (mor),
  henüz açılmamış fırsatların başvuru başlangıcı (yeşil), etkinlikler (mavi). Kapanmış ilanlar ve
  tahminler gösterilmez. Seçili gün ve önümüzdeki 30 gün listesi; “Yalnızca takip ettiklerim”.
- **.ics dışa aktarma**: tek fırsat (detay penceresinde “Takvime ekle”) veya takip edilen bütün
  son tarihler ve görevler (her biri 1 gün önce alarmlı).
- Panoda “Yapılacaklar (14 gün)” kartı.
- 10 yeni test; toplam 150 test geçiyor.

**Testte bulunan ve düzeltilen hata**
- Qt açılır kutusu durum değerini düz metne çevirdiği için “Durumu güncelle” düğmesi
  çöküyordu. Başvuru yöneticisi artık gelen değeri her zaman duruma dönüştürüyor.

**Bilinen kısıtlar**
- Takvim yalnızca uygulama içinde; Google/Outlook takvimiyle otomatik eşitleme yok (.ics ile
  elle eklenir).
- Tahmini dönemler takvimde yok (Aşama 8'de “Hazırlık merkezi”nde ayrı gösterilecek).

## Aşama 8 — Geçmiş dönem tahmin sistemi ✅

**Veri: gerçek resmî geçmiş**
- TÜBİTAK duyuru arşivi (liste sayfaları, 2018'e kadar 118 sayfa) taranır; yalnızca
  “… Açıldı / Yayınlandı / Başladı” duyuruları alınır (sonuç, süre uzatma vb. hariç).
  Yayın tarihi o dönemin resmî açılış tarihi olarak, duyuru bağlantısıyla `historical_events`'e
  yazılır. İlk taramada **732 açılış duyurusu, 449 program** (64'ünde ≥3 dönem). Sonraki
  taramalar artımlıdır (bilinen kayıtlara ulaşınca durur), haftada bir.
- Program kimliği TÜBİTAK program kodundan (2209-A, 2211…) ve dönem numarasından üretilir;
  kodsuz başlıklarda yıl ve duyuru ekleri atılır.

**Yöntem (`app/ai/prediction.py`)**
- Tahmin = sonraki dönem + son 3 dönemdeki açılış gününün ortancası; aralık geçmiş yayılıma
  göre (en az ±14, en çok ±45 gün). 2 yılda bir açılan programlar algılanır.
- Tahmin **yapılmayan** durumlar: son kaydı eskimiş programlar (ör. 2209-A'nın 2022'de biten
  “2. dönem” yapısı) ve aynı yıl içinde düzensiz çok sayıda açılışı olan programlar (ör. 1007).
- Beklenen pencere duyurusuz geçtiyse sonraki döneme kaydırılır ve güven düşük olur.
- Güven: ≥4 dönem + yayılım ≤14 gün + yakın tarihli kayıt → yüksek; ≥3 dönem + yayılım ≤30
  gün → orta; diğerleri düşük. **Tek dönemden asla yüksek güven çıkmaz.**
- Her tahminde “Tahmin: Geçmiş dönemlere dayalıdır. Resmî başvuru tarihi değildir.” uyarısı ve
  gerekçe notları; gerçek duyuru görülünce `actual_date` ve gün cinsinden hata kaydedilir.

**Geriye dönük test (doğruluk ölçümü)**
- Her programın son dönemi, önceki dönemlerinden tahmin edilip gerçek açılış tarihiyle
  karşılaştırıldı (39 program):

  | | Örnek | Gerçek tarih aralıkta |
  |---|---|---|
  | Genel | 39 | %62 (ortanca hata 13 gün, ortalama 41 gün) |
  | Düşük güven | 24 | %58 |
  | Orta güven | 12 | %67 |
  | Yüksek güven | 3 | %67 |

- Parametreler bu testle seçildi: tüm yılların ortancası yerine son 3 yıl (ortanca hata 19 → 13
  gün), en az ±14 gün aralık. İlk denenen güven kuralında “orta” güvenin isabeti (%53) “düşük”ten
  (%59) kötüydü; güven artınca isabetin de arttığı kural seçildi. Büyük hatalar program
  takviminin değiştiği yıllardan geliyor (ör. 2223/2224 3. dönemi 2026'da Haziran'dan Ekim'e
  kaydı) — bu tür değişiklikler geçmişten öngörülemez.
- Örneklem küçük olduğu için ölçülen isabet oranları Hazırlık merkezinde de gösteriliyor.

**Kişiselleştirme, arayüz, bildirim**
- Tahminler profile göre puanlanır (programın en son ilanının eşleşme puanı veya program adı
  üzerinden); doktora/KOBİ gibi engelli programlar varsayılan olarak gizli. 232 tahminin 19'u
  “bana uygun” (12 ay içinde).
- Hazırlık merkezi: TAHMİN etiketi, aralık, güven + o güvenin ölçülen isabeti, geçmiş resmî
  duyuru bağlantıları, hazırlık görevleri (“Hazırlığa başla” ile takip), uyarı metni; süre ve
  güven filtresi; “Geçmişi güncelle”. Tahminler takvime eklenmez.
- “HAZIRLIK ZAMANI” bildirimi (bölüm 7.2 metni): uygun ve orta/yüksek güvenli (veya hazırlığına
  başlanmış) tahminlerde, tahmini açılıştan 45 gün önce, bir kez.
- `python main.py predict --refresh --accuracy`; zamanlayıcı 6 saatte bir tahminleri günceller,
  arşivi haftada bir tarar.
- 21 yeni test; toplam 171 test geçiyor.

**Bilinen kısıtlar**
- Geçmiş veri şimdilik yalnızca TÜBİTAK. TEKNOFEST takvimi görsel olduğu için, Devpost
  etkinlikleri ise genelde tekrar etmediği için kullanılamıyor.
- Aynı program yıllar içinde farklı adlarla duyurulmuşsa (ör. “Kamu Yapay Zekâ Ekosistemi” /
  “1711 – Yapay Zekâ Ekosistem”) ayrı programlar sanılabiliyor.
- Yalnızca başvuru açılış tarihi tahmin ediliyor; son başvuru tarihi tahmini yok (liste
  sayfalarında yok, detay sayfaları çok dönemli tablolar içeriyor).

## Aşama 9 — Test ve hata düzeltme ✅

Ayrıntılı rapor: [TEST_RAPORU.md](TEST_RAPORU.md).

- Statik analiz (ruff): işlevsel bulgu yok; küçük temizlikler yapıldı.
- Kodu yazmamış iki bağımsız inceleme: **20 doğrulanmış hata**, hepsi düzeltildi ve
  `tests/test_regressions.py`'deki 24 testle korunuyor. En önemlileri: tepsi kapalıyken uygulamanın
  kapanmaması, İngilizce Mart/Mayıs'ın tanınmaması (Devpost son tarihleri), başvuruyla ilgisiz
  tarihlerin son başvuru sayılması, kaydedilmemiş yazıların arka plan yenilemesiyle silinmesi,
  hazırlık görevlerinin silinmesi, çıkışta çökme.
- Tek kopya kilidi, geri yükleme iyileştirmeleri, olay yağmurunda toplu sayfa yenileme.
- Uçtan uca deneme (boş veritabanı → gerçek tarama → puanlama → bildirim → arşiv → tahmin) ve
  60 saniyelik arayüz dayanıklılık denemesi: log'da hata yok.
- **198 test, %88 kod kapsamı.**
- Kabul kriterleri ve performans hedefleri dürüstçe tablolaştırıldı; Windows'a özgü maddeler
  bu ortamda doğrulanamadı, kaynak sayısı hedefin (15+) altında (3).

## Aşama 10 — Windows ve EXE paketleme ✅ (sürüm 1.0.0)

- **GitHub Actions (Windows)**: her `main` güncellemesinde 198 test Windows'ta; PyInstaller ile
  EXE paketi; paketlenmiş **pencereli ve konsol** sürüm gerçek Windows masaüstünde öz testten
  geçiyor; zip olarak indirilebilir; `v*` etiketinde GitHub sürüm sayfası.
- **Öz test** (`FirsatRadarAI-cli.exe --self-test rapor.json`): saat dilimi, veritabanı,
  puanlama, zamanlayıcı, pencere ve bütün ekranlar, tepsi, Windows bildirimi, başlangıç kaydı, takvim
  dosyası, HTTPS. Windows Server 2025'te bütün adımlar başarılı ([çalışma](https://github.com/esmanurpolattimur/FirsatRadarAI/actions/runs/46193614776)).
- **Windows uyumluluğu**: bildirimler için AppUserModelID kaydı (uygulama adı/simgesi), UTF-8
  konsol çıktısı, konsolsuz pakette güvenli loglama, saat dilimi verisi ve HTTPS sertifikaları
  pakette, APScheduler tetikleyicileri nesne olarak (pakette entry point sorunu), çok boyutlu
  simge, Windows sürüm bilgisi, tek kopya kilidi, `%APPDATA%\FirsatRadarAI` veri klasörü.
- **Windows'ta bulunan ve düzeltilen hata**: yardımcı betikler Windows konsolunun cp1252
  kodlaması yüzünden Türkçe karakterde çöküyordu.
- Kurulum kılavuzu: [KURULUM_WINDOWS.md](KURULUM_WINDOWS.md).

## Arayüz yenilemesi — kullanıcı tasarımı ✅ (sürüm 1.1.0)

Arayüz, kullanıcının verdiği `firsat_radar_ui.py` tasarımına göre baştan yazıldı. Tasarımdaki
sabit örnek veriler yerine her yerde gerçek veritabanı verisi kullanılır.

- **Açık tema (varsayılan)**: beyaz kenar çubuğu, mavi vurgu (#2864F0), 14 px köşeli kartlar,
  üst arama çubuğu, tema (☼/☾) ve bildirim (♧) düğmeleri, kenar çubuğu altında profil kartı.
  Eski koyu tema ☾ düğmesiyle veya Ayarlar → Uygulama tercihleri'nden seçilebilir.
- **Menü** (tasarımdaki 8 ekran + Hazırlık Merkezi): Ana Panel, Fırsat Keşfet, Sana Özel,
  Hazırlık Merkezi, Takvim, Başvuru Takibi, Proje Portföyü, Bildirimler, Ayarlar.
- **Ana Panel**: degrade afiş, 4 metrik (son 7 günde yeni fırsat, 14 gün içindeki tarihler,
  aktif başvuru, portföy projesi), “%93 uyum” rozetli öne çıkan fırsatlar, tahmin kartları
  (çubuk = o güven seviyesinin geriye dönük testte ölçülen isabet oranı), yapılacaklar.
- **Fırsat Keşfet**: kategori / alan / konum / durum / sıralama filtreleri. Eski
  Yarışmalar, Stajlar, Girişimcilik ve Akademi ekranları buradaki kategori filtresine taşındı;
  üstteki arama kutusu da buraya yönlendirir.
- **Takvim**: ay tablosu, seçili gün ve önümüzdeki 30 gün listesi, .ics dışa aktarma.
- **Başvuru Takibi**: Toplam / Devam ediyor / Tamamlandı metrikleri ve Fırsat · Son başvuru ·
  Durum · Sonraki adım (ilk tamamlanmamış görev) · Başvuru tarihi tablosu; seçilen başvurunun
  durum, görev ve notları altında.
- **Proje Portföyü**: proje kartları, “Düzenle” penceresi, “+ Yeni proje ekle”.
- **Bildirim Merkezi**: göreli zamanlı bildirim kartları (Aç, Yarın hatırlat, Okundu).
- **Ayarlar**: profil bilgileri, ilgi alanları ve beceriler, bildirim ve uygulama tercihleri,
  veri kaynakları (tarama düğmeleri), yedekleme.

## Sonraki sürümler (plan bölüm 15.1)

- **V1.5**: LLM ile ilan analizi, daha fazla kaynak adaptörü (KOSGEB, EURAXESS, Youthall,
  Techcareer…), haftalık rapor, program yeniden adlandırma eşleştirmesi.
- **V2.0**: çok kullanıcılı platform, bulut veritabanı, web paneli.
