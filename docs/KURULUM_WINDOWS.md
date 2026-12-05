# FırsatRadar AI — Windows kurulumu

## Hazır paketle (önerilen)

1. GitHub'daki depoda **Actions → Windows** iş akışının son başarılı çalışmasını açın ve
   **FirsatRadarAI-windows** dosyasını indirin (sürüm yayımlandıysa **Releases** sayfasından da
   indirilebilir).
2. Zip'i bir klasöre çıkarın (ör. `C:\Users\<siz>\FirsatRadarAI`). Kurulum gerekmez.
3. `FirsatRadarAI.exe`'ye çift tıklayın.
   - Windows SmartScreen “Windows bilgisayarınızı korudu” uyarısı gösterebilir: uygulama dijital
     olarak imzalı olmadığı için normaldir. **Ek bilgi → Yine de çalıştır**.
4. İlk açılışta:
   - **Ayarlar → Veri kaynakları → Tüm kaynakları tara** (2–3 dakika)
   - **Hazırlık merkezi → Geçmişi güncelle** (ilk seferde birkaç dakika)
   - **Bildirimler → Deneme bildirimi gönder** (Windows bildiriminin göründüğünü kontrol edin)
5. İsterseniz **Ayarlar → Windows açılışında başlat**'ı açın: uygulama pencere açmadan sistem
   tepsisinde başlar ve arka planda takip eder.

Verileriniz `%APPDATA%\FirsatRadarAI` klasöründedir (veritabanı, yedekler, loglar). Uygulama
klasörünü silmek verileri silmez.

### Güncellemeler

Sürüm 1.2.0'dan itibaren uygulama, açılışta ve açık kaldıkça günde bir **Releases** sayfasında yeni
sürüm olup olmadığına bakar. Yeni sürüm varsa sürüm notlarıyla birlikte sorar; **Şimdi güncelle**
denirse paket indirilir, SHA-256 özetiyle doğrulanır, uygulama kapanıp yeni sürümle yeniden açılır.
Profil, ilanlar ve başvurular (`%APPDATA%` altında) korunur.

- **Ayarlar → Uygulama tercihleri → Güncellemeleri denetle** ile elle denetlenebilir; otomatik denetim
  aynı yerden kapatılabilir. “Bu sürümü atla” denen sürüm bir daha otomatik sorulmaz.
- Uygulama klasörü yazılamıyorsa (ör. `C:\Program Files`) otomatik kurulum yapılamaz; klasörü kendi
  kullanıcı klasörünüze taşıyın ya da yeni sürümü elle indirin.
- 1.1.0 ve öncesinde güncelleme özelliği yok: bu sürümler bir kez elle güncellenmelidir.

### Kurulumu sınamak

Komut İstemi'nde uygulama klasöründe:

```
FirsatRadarAI-cli.exe --self-test rapor.json
```

`rapor.json` içinde her adımın (`timezone`, `database`, `matching`, `scheduler`, `window`, `pages`,
`notification`, `autostart`, `ssl_request` …) sonucu yazar. Sorun bildirirken bu dosyayı ekleyin.

### Komut satırı

`FirsatRadarAI-cli.exe` aynı komutları destekler: `summary`, `scan`, `match -n 5`,
`predict --refresh --accuracy`, `notify --test`, `backup`, `restore DOSYA`.

## Kaynak koddan (geliştiriciler için)

Python 3.13 gerekir.

```
git clone https://github.com/esmanurpolattimur/FirsatRadarAI.git
cd FirsatRadarAI
py -3.13 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python main.py
```

EXE'yi kendiniz derlemek için:

```
.venv\Scripts\pip install pyinstaller
.venv\Scripts\python tools\make_icon.py
.venv\Scripts\python tools\write_version_info.py
.venv\Scripts\pyinstaller --noconfirm packaging\firsatradar.spec
```

Çıktı `dist\FirsatRadarAI\` klasörüdür.

## Yeni sürüm yayınlamak (geliştiriciler için)

1. `config.py` içindeki `APP_VERSION`'ı yükseltin (ör. `1.3.0`) ve main'e gönderin.
2. Aynı sürümle etiket atın: `git tag v1.3.0 && git push origin v1.3.0`.
3. Windows iş akışı testleri çalıştırır, EXE'yi paketler, etiketin `APP_VERSION` ile aynı olduğunu
   denetler ve sürüm sayfasına `FirsatRadarAI-windows.zip` ile `.sha256` dosyasını yükler.
   Kullanıcıların uygulaması yeni sürümü bu sayfadan bulur.

## Sorun giderme

| Belirti | Çözüm |
|---|---|
| Bildirim görünmüyor | Windows Ayarları → Sistem → Bildirimler: bildirimler ve “Rahatsız etmeyin” kapalı olmalı. Uygulamada sessiz saatleri kontrol edin. |
| “FırsatRadar AI zaten çalışıyor” | Uygulama tepside açık; saatin yanındaki simgeye tıklayın. |
| Tarama hatası | Ayarlar → Veri kaynakları tablosunda “Son hata” sütununa bakın; log: `%APPDATA%\FirsatRadarAI\logs\firsatradar.log`. |
