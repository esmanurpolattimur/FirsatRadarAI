# FırsatRadar AI

Kullanıcının profiline, becerilerine ve proje portföyüne göre hackathon, staj,
girişimcilik, hibe ve burs fırsatlarını takip eden, uygunluğu gerekçeli
puanlayan ve Windows bildirimi gönderen kişisel masaüstü asistanı.

Ürün gereksinimleri: [docs/PROJE_PLANI.md](docs/PROJE_PLANI.md) ·
Geliştirme durumu: [docs/ILERLEME.md](docs/ILERLEME.md) ·
Test raporu: [docs/TEST_RAPORU.md](docs/TEST_RAPORU.md)

> **Sürüm 1.0.0** — plandaki 10 aşamanın tamamı bitti. Windows'ta test edilmiş EXE:
> **[Releases](https://github.com/esmanurpolattimur/FirsatRadarAI/releases/latest)** sayfasından
> `FirsatRadarAI-windows.zip` indirin, çıkarın, `FirsatRadarAI.exe`'yi çalıştırın
> (ayrıntılar: [docs/KURULUM_WINDOWS.md](docs/KURULUM_WINDOWS.md)).

![Dashboard](docs/screenshots/dashboard.png)

## Kaynak koddan çalıştırma

Python 3.13 gerekir.

```powershell
py -3.13 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

`python main.py` masaüstü uygulamasını açar. İlk çalıştırmada `data/database/firsatradar.db` oluşturulur ve yalnızca 16 kaynak yüklenir;
profil boş gelir. Açılışta çıkan pencereden kendi profilini (bölüm, beceri, ilgi alanı, proje)
oluşturursun; öneriler bu profile göre puanlanır. Kişisel bilgiler yalnızca senin bilgisayarında saklanır.

```powershell
python main.py summary           # komut satırında özet
python main.py scan              # hazır kaynakları tara (scan tubitak: tek kaynak)
python main.py add-link URL      # bir ilan bağlantısını elle ekle
python main.py match -n 5        # en uygun 5 fırsatı gerekçeleriyle göster
python main.py notify --test     # deneme bildirimi (notify --history 20: geçmiş)
python main.py predict --refresh --accuracy  # TÜBİTAK arşivinden tahmin + doğruluk testi
python main.py demo              # arayüzü denemek için DEMO kayıt ekler (--remove ile siler)
python main.py backup            # data/backups altına yedek alır
python main.py restore DOSYA.db  # önce mevcut veritabanını yedekler, sonra geri yükler
python -m pytest                 # testler
```

Veri klasörü `FIRSATRADAR_DATA_DIR` ortam değişkeniyle değiştirilebilir.
Arayüz yazı tipi Urbanist'tir (`assets/fonts`, SIL Open Font License 1.1, bkz. `assets/fonts/OFL.txt`).
API anahtarları kaynak koduna veya ayarlar tablosuna yazılmaz; ortam
değişkenlerinden okunur.

## Klasör yapısı

```text
main.py, config.py
app/core/        önyükleme, loglama, olay yolu
app/database/    modeller, bağlantı/yedekleme, repository, DTO, geçişler
app/processors/  temizleme, Türkçe tarih çıkarımı, sınıflandırma, doğrulama, normalizasyon
app/seed/        başlangıç profili, projeler, kaynak listesi, demo veri
app/ai/          kavram sözlüğü, şart çıkarımı, puanlama, eşleştirme motoru
app/applications/ başvuru ve görev yönetimi, görev şablonları
app/notifications/ bildirim kuralları, hatırlatmalar, Windows bildirimi, takvim (.ics)
app/collectors/  kaynak adaptörleri, kurallara uyan HTTP istemcisi, tarama yöneticisi
app/scheduler/   arka plan zamanlayıcısı
app/portfolio/   profil, beceri, ilgi alanı ve proje yönetimi + doğrulama
app/ui/          PySide6 arayüzü: tema, bileşenler, ekranlar, veri katmanı
tests/           pytest testleri
docs/            proje planı ve ilerleme raporu
```

## Veri ilkeleri

- Her fırsatın kaynak bağlantısı zorunludur; aynı ilan farklı kaynaklarda
  bulunursa tek kayıtta birleşir ve bütün bağlantılar korunur.
- Başlık + kurum + dönem anahtarı kullanılır; farklı yılların aynı isimli
  etkinlikleri birleşmez.
- Tarihler kanıt, kaynak, güven seviyesi ve doğrulama zamanıyla tutulur. Tarih
  değişirse eski değer silinmez. Resmî olmayan kaynak resmî tarihi değiştiremez.
- Tahminler ayrı `predictions` tablosundadır ve resmî tarih olarak gösterilmez.
- "Başvuru yapıldı" durumu yalnızca kullanıcı onayıyla kaydedilir.
- Örnek veriler `is_demo` ile işaretlenir.
- Veri toplarken robots.txt kurallarına ve hız sınırlarına uyulur; CAPTCHA, oturum
  duvarı veya erişim engelleri aşılmaya çalışılmaz.
- Bir metinde birden fazla olası son tarih varsa tarih tahmin edilmez.
- Uygunluk puanı her zaman gerekçeli ve kanıtlıdır; zorunlu şart engelleri puandan ayrı
  gösterilir ve puanı sınırlar.
- Tahminler resmî tarihlerden ayrı tutulur, her zaman “TAHMİN” etiketi ve uyarıyla gösterilir;
  tek dönemden yüksek güvenli tahmin yapılmaz ve yöntemin ölçülen isabeti açıkça yazılır.
