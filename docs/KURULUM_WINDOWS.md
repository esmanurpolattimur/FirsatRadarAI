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

## Sorun giderme

| Belirti | Çözüm |
|---|---|
| Bildirim görünmüyor | Windows Ayarları → Sistem → Bildirimler: bildirimler ve “Rahatsız etmeyin” kapalı olmalı. Uygulamada sessiz saatleri kontrol edin. |
| “FırsatRadar AI zaten çalışıyor” | Uygulama tepside açık; saatin yanındaki simgeye tıklayın. |
| Tarama hatası | Ayarlar → Veri kaynakları tablosunda “Son hata” sütununa bakın; log: `%APPDATA%\FirsatRadarAI\logs\firsatradar.log`. |
