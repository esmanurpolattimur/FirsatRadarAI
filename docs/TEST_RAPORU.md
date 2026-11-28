# FırsatRadar AI — Test ve Hata Raporu (Aşama 9)

Tarih: 28 Kasım 2026 · Sürüm 1.0.0 · Test ortamları: Linux (geliştirme) ve **Windows Server 2025** (GitHub Actions: testler + paketlenmiş EXE öz testi)

## Özet

| | |
|---|---|
| Otomatik test | **198 test, hepsi geçiyor** (`python -m pytest`) |
| Kod kapsamı | **%88** (`app/` paketi, 6.900 satır) |
| Statik analiz | ruff (pyflakes + bugbear + hata kuralları): işlevsel bulgu yok |
| Bağımsız kod incelemesi | 2 ayrı inceleme, **20 doğrulanmış hata → hepsi düzeltildi**, her biri için regresyon testi |
| Uçtan uca deneme | Boş veritabanı → 3 kaynak gerçek tarama (230 ilan) → puanlama → bildirimler → TÜBİTAK arşivi (118 sayfa, 732 duyuru) → 232 tahmin |
| Dayanıklılık denemesi | Arayüz + bütün arka plan servisleri 60 sn gerçek veriyle; bütün ekranlar gezildi; **log'da 0 hata/uyarı**, temiz çıkış |

## Kabul kriterleri (plan bölüm 16)

| Kriter | Durum | Kanıt / not |
|---|---|---|
| Windows bilgisayarda açılıyor | ✅ | Paketlenmiş EXE (pencereli ve konsol) GitHub Actions Windows Server 2025 masaüstünde öz testten geçti: gerçek `windows` grafik altyapısında pencere + 14 ekran ([çalışma](https://github.com/esmanurpolattimur/FirsatRadarAI/actions/runs/46193614776)). |
| Pencere kapatılınca tepsiye küçültme | ✅ | Mantık testleri + Windows'ta sistem tepsisi kullanılabilir ve simge oluşturuldu (öz test). |
| Otomatik başlatma kullanıcı izniyle | ✅ | Varsayılan kapalı; yalnızca Ayarlar'dan açılır. Windows'ta gerçek kayıt defterine yazma/okuma/silme öz testte doğrulandı. |
| Bilgisayar kapansa da veriler korunuyor | ✅ | SQLite (WAL), yedekleme/geri yükleme testleri; uygulama yeniden açıldığında bütün veri yerinde. |
| Gerçek kaynaklardan fırsat toplanabiliyor | ✅ | Devpost 140, TÜBİTAK 29, TEKNOFEST 61 ilan (canlı tarama). |
| Aynı ilan ikinci kez eklenmiyor | ✅ | Tekrar taramada 0 yeni / 0 gereksiz güncelleme; ölçülen tekrar oranı %0. |
| İlanlar doğru kategorilere ayrılıyor | ✅ (kural tabanlı) | Sınıflandırıcı testleri; incelemede bulunan kelime sınırı hataları düzeltildi (ör. “International” → staj, “Bursa” → burs). |
| Uygunluk puanları gerekçeli | ✅ | 7 ölçüt, her biri gerekçe/eksik/kanıtla; zorunlu şart engelleri ayrı. |
| Projelerle fırsatlar eşleştiriliyor | ✅ | Genel + proje bazlı eşleşme satırları. |
| Bildirimler doğru zamanda gönderiliyor | ✅ | Sabit saatli testler (7/3/1 gün, son gün, sessiz saat, günlük sınır, tekrar yok). Windows'ta Windows bildirim göstericisi hatasız çalıştı ve uygulama kimliği kaydedildi; bildirimin ekranda görünmesi CI'da gözle doğrulanamaz. |
| Son başvuru tarihleri takip ediliyor | ✅ | Tarih geçmişi, süre uzatma birleştirme, hatırlatmalar yeniden planlanıyor. |
| Tahminler resmî duyurulardan ayrı | ✅ | Ayrı tablo, “TAHMİN” etiketi, takvimde yok, uyarı metni; tek dönemden yüksek güven yok. |
| Başvuru durumu güncellenebiliyor | ✅ | 9 durum, geçmiş; “Başvuru yapıldı” yalnızca onayla; geri alınınca onay sıfırlanıyor. |
| Hatalı kaynaklar loglanıyor | ✅ | `scan_runs`, art arda hata sayısı, son hata; 3 hatada bildirim. |
| Uygulama EXE olarak çalıştırılabiliyor | ✅ | PyInstaller paketi Windows'ta derleniyor ve öz testten geçiyor; her `main` güncellemesinde otomatik. |
| Yeniden başlatmada zamanlanmış görevler kaybolmuyor | ✅ | Tarama vadesi ve hatırlatmalar veritabanında (`test_run_due_survives_restart`, hatırlatma testleri). |
| Kaynak tarama hatası anlaşılır gösteriliyor | ✅ | Türkçe hata mesajları, Kaynak yönetimi ekranı, durum çubuğu. |
| Testler otomatik çalıştırılabiliyor | ✅ | `python -m pytest`; GitHub Actions'ta her güncellemede **Windows'ta** 198 test. |

## Performans hedefleri (plan bölüm 16) — gerçek veritabanında ölçüldü

| Metrik | Hedef | Ölçülen | Not |
|---|---|---|---|
| Kaynak entegrasyonu | 15+ | **3 ilan kaynağı** + TÜBİTAK arşivi + elle bağlantı | ❌ Hedefin altında. 11 kaynak “Bekliyor” (bkz. bilinen kısıtlar). |
| Fırsat kategorisi | 6+ | Sistem 9 kategori destekliyor; mevcut veride **5** kategori var | Veri kaynakları ağırlıkla yarışma/TÜBİTAK olduğu için. |
| Kaynak bağlantısı bulunan ilan | %100 | **%100** | ✅ Kaynak bağlantısız ilan kaydedilemez. |
| Doğrulanmış son tarih | %95+ | Son tarihi olanların **%100**'ü resmî kaynaktan | ✅ Ancak ilanların yalnızca %58'inde son tarih var: belirsiz tarih tahmin edilmiyor (bilinçli karar). |
| Bildirim zamanlama başarısı | %99 | Testlerde %100 (Linux ve Windows) | Uzun süreli gerçek kullanımda ölçülmedi. |
| Tekrarlı ilan | <%1 | **%0** | ✅ |
| Tahmin isabeti (ek) | — | Geriye dönük testte %62 (ortanca hata 13 gün) | Aşama 8'e bakın. |

## Bağımsız incelemede bulunan ve düzeltilen hatalar

Kodun yazımında yer almamış iki inceleme ajanı kodu ayrı ayrı inceledi; aşağıdakilerin hepsi
yeniden üretildi, düzeltildi ve `tests/test_regressions.py` ile korunuyor.

**Yüksek önem**
1. Pencere kapatılınca (tepsiye küçültme kapalıyken) uygulama görünmez şekilde çalışmaya ve bildirim göndermeye devam ediyordu.
2. İngilizce “Mar” ve “May” ay kısaltmaları tanınmıyordu: Mart/Mayıs'a denk gelen Devpost etkinliklerinin son tarihi kayboluyor, hatırlatma gönderilmiyordu.
3. “Projeler 31 Aralık'a kadar tamamlanmalı” gibi başvuruyla ilgisiz tarihler resmî son başvuru tarihi olarak kaydediliyordu.

**Orta önem**
4. Arka plan yenilemesi Başvurularım ve Ayarlar'daki kaydedilmemiş yazıları siliyordu.
5. Tahmin güncellenince hazırlığına başlanmış tahminin görevleri siliniyordu (iki incelemenin ortak bulgusu).
6. Tarama sürerken uygulamadan çıkmak çökmeye yol açıyordu (QThread yıkımı).
7. Durumu tarihten “açık”a dönen ilanlar için “Başvurular açıldı” bildirimi hiç gönderilmiyordu.
8. Arşiv taraması tamamen başarısız olsa da başarılı sayılıyor, 7 gün yeniden denenmiyordu.
9. Tek eksik yıl, yıllık programı “2 yılda bir” gösterip bir yılı atlatıyordu.
10. “2026 Yılı … Çağrısı” gibi başlıklarda yıl, TÜBİTAK program kodu sanılıyordu.
11. Sınıflandırıcı kelime önekleriyle eşleşiyordu (“International” → staj, “Bursa” → burs).
12. “2., 3. ve 4. sınıf” listesi “en az 4. sınıf” şartı olarak okunuyordu.
13. Gösterilemeyen bildirimler “gönderildi” olarak kaydediliyordu.
14. Hatırlatma saati 00:00 ve eşik 0 kaydedilemiyordu (`or` varsayılanı).
15. Sınıra takılan “son tarihe 1 gün kaldı” hatırlatmaları kalıcı olarak kayboluyordu (artık ertesi güne bekletiliyor).

**Düşük önem**
16. Yüksek güven, son 4 dönemi düzensiz programlara da veriliyordu.
17. Dış kaynaklı metindeki `<` karakteri etiketlerde metni yutuyordu (“Sınıf<3” → “Sınıf”).
18. “Başvuru yapıldı” geri alındığında onay bayrağı kalıyordu.
19. Durum geçmişi tarihleri UTC gösteriliyordu; durum kuralları UTC gününü kullanıyordu.
20. Kayıt sırasında hata olursa tarama kaydı “çalışıyor” durumunda takılı kalıyordu; uygulamaya özel robots.txt kuralları uygulanmıyordu; profil değişikliğiyle aynı anda gelen yeni ilanların bildirimi kaybolabiliyordu.

Ayrıca: tek kopya kilidi eklendi (iki kopya = çift tarama/bildirim); geri yükleme öncesi yedek
yedekler klasörüne alınıyor ve yeniden başlatma öneriliyor; tarama sırasında gelen yüzlerce
olay için sayfa yenilemesi tek seferde toplanıyor.

## Bilinen kısıtlar (açık kalan)

- Windows bildiriminin ekranda göründüğü otomatik testte gözle doğrulanamaz; ilk kullanımda “Deneme bildirimi gönder” ile kontrol edin.
- EXE dijital olarak imzalı değildir; SmartScreen ilk açılışta uyarı gösterebilir.
- 11 kaynağın adaptörü yok (KOSGEB, Kapsül, EURAXESS, Erasmus+, F6S, MLH, Startup Centrum, T3 Vakfı,
  Techcareer, Toptalent, Youthall); LinkedIn ve Kariyer.net kullanım koşulları nedeniyle pasif.
- winotify bildirimini PowerShell ile gösterir; PowerShell içindeki hatalar Python'a yansımaz.
- Puanlama ve şart çıkarımı kural tabanlıdır; metinde olmayan şart bilinemez. LLM analizi (V1.5) yok.
- Tahminler yalnızca TÜBİTAK geçmişine dayanır; yalnızca açılış tarihi tahmin edilir; yeniden
  adlandırılan programlar ayrı sanılabilir.
- Tam puanlama tek veritabanı işleminde yapılır; çok büyük veride (binlerce ilan) diğer yazma
  işlemlerini kısa süre bekletebilir.
