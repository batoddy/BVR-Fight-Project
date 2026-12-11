# Doğrulama ve test rehberi

Bu belge tekrar çalıştırılabilir kontrolleri ve doğrulamanın sınırlarını tanımlar. Kullanım için [görüntüleyici rehberi](README.md),
kayıt biçimi için [kayıt spesifikasyonu v1](../bvr-protocol/KAYIT_SPESIFIKASYONU_V1.md) okunur.

## Python testleri

Depo kökünden:

```powershell
.venv\Scripts\python.exe -m pytest packages\bvr-viewer\tests -q
```

Kapsam: v1 kayıt okuma (manifest, nesneler, kanalların türlerine göre çözülmesi), koordinat ve hız dönüşümleri, kanalların
ölçümlere tam zamanla bağlanması, eski biçimin reddedilip dönüştürücüye yönlendirilmesi, dönüştürücü, gerçek simülatörün
kaydedicisiyle uçtan uca kayıt (canlı okuyucunun ilk ölçümden sonra kaydı açabilmesi dahil), canlı izlemenin alt klasörleri,
kayıt deposu (oturma bekleme, hatalı kayıtta eskisini koruma, sayfalama), katalog ve silme, HTTP uçları. Yerleşik Windows
klasör penceresi testlerde taklit edilir.

Bütün sistem (protokol, simülatör, C++ koşusu, RL bölümleri) için depo kökündeki README'nin test komutu kullanılır.

## JavaScript testleri

Node.js kuruluysa görüntüleyici dizininde:

```powershell
node --test tests/stream.test.mjs tests/units.test.mjs tests/range.test.mjs tests/basemap.test.mjs
```

Kontroller oynatma saati, interpolasyon, birimler, nesne ölçeği, menzil/analiz yardımcıları ve harita projeksiyonunu kapsar.
Normal görüntüleyici çalışması için Node.js gerekmez.

## Tarayıcı kontrolleri

`tests/browser-qa.mjs` ve `tests/review-browser.mjs`, Playwright ile ayrı sunucu ve geçici kayıt açar (Node.js, Playwright ve
uyumlu Chromium gerekir):

```powershell
node tests/browser-qa.mjs --python "C:\ortam\python.exe" --playwright "C:\paketler\playwright\index.js" --browser "C:\tarayici\chrome.exe"
```

Node.js yoksa başsız Chrome ile ekran görüntüsü alınabilir: görüntüleyici bir kayıtla başlatılır, ardından
`chrome --headless=new --window-size=1700,1000 --virtual-time-budget=30000 --screenshot=ekran.png http://127.0.0.1:8765/`.
Büyük kayıtlarda yükleme sanal süreye sığmazsa sahne boş görünür; süre artırılır.

Elle incelemede kayıt açma/silme, hatalı kayıtta eski görüntünün korunması, iki görünümde hedef/radar/WEZ katmanları,
Ayarlar → Görünüm · kanallar, zaman sarma, klavye, birimler, panel boyutlandırma, tema ve isteğe bağlı harita denenir.

## Python–C++–görüntüleyici zinciri

C++ derlendikten sonra kısa bir koşuda (`packages\bvr-sim\simulator\main.py` + iki `main.exe --aircraft`) zincir:

```text
Session: hello → hello_ack (kanal bildirimi) → [state → command (flight, launch, annotations)] × N → end
→ Recorder: objects/, events.jsonl, annotations/<uçak>.csv, manifest.json
→ görüntüleyici read_recording
```

Bu zincir `tests/karakterizasyon` ile her koşuda başvuruya karşı birebir doğrulanır.

## 11 Aralık 2026 doğrulaması (modüler mimari)

| Kontrol | Sonuç |
|---|---|
| Bütün Python testleri (protokol, görüntüleyici, simülatör, karakterizasyon) | 89 test, başarılı |
| Karakterizasyon: iki C++ süreci (protokol v3) | eski tek süreçli koşuyla bit düzeyinde aynı uçuş |
| Eski kayıtların dönüştürülmesi | dönüştürülmüş eski başvuru = yeni kaydedicinin çıktısı (birebir) |
| Başsız Chrome ekran görüntüsü | ajan kaydı, C++ kaydı, BVR adı taşımayan uydurma kayıt (genel Kanallar paneli, bilinmeyen stilde halka) |
| Canlı kip | operatör + C++ koşusu kontrol kipinde açıldı ve aktı |

Node.js PATH'te bulunmadığı için JavaScript ve Playwright testleri bu doğrulamada çalıştırılmadı.
