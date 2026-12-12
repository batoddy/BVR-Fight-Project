# Görüntüleyiciyi değiştirme ve yapılandırma

Görüntüleyici yalnız **kayıt spesifikasyonu v1**'e ([KAYIT_SPESIFIKASYONU_V1.md](../packages/bvr-protocol/KAYIT_SPESIFIKASYONU_V1.md)) uyan kayıtları okur ve oynatır. Simülatörü çalıştırmaz; tek istisna kontrol kipinde sim'in kontrol portuna operatör emri iletmesidir. Neyi göstereceğini kaydın manifest'inden öğrenir, bu yüzden çoğu "yeni bilgi göster" isteği görüntüleyici kodunu değiştirmeden çözülür. Çalıştırma için [README.md](README.md); veri akışı [aşağıda](#veri-akışı), testler [Doğrulama](#doğrulama) bölümünde.

## Dizin haritası

```
diskteki kayıt → recordings.py → server.py (JSON) → web/app.js → scene.js / scene2d.js + paneller
```

`RecordingStore` manifest'i, nesne ve kanal CSV'lerini okur, birimleri çevirir ve `/api/state` paketini üretir. Tarayıcıda `SampleBuffer` (`stream.js`) örnekleri toplar, `app.js` paneli ve sahneyi her karede günceller.

| Dosya | Rol | Ne zaman dokunulur |
|---|---|---|
| [viewer.py](viewer.py) | Komut satırı, depoyu ve sunucuyu bağlar | Yeni CLI argümanı |
| [server.py](server.py) | HTTP uçları, `FILES` beyaz listesi | Yeni web dosyası, yeni uç |
| [recordings.py](recordings.py) | Kayıt okuma, katalog, silme, canlı izleme, kip | Kayıt alanı okuma, uyarı, paket içeriği |
| [telemetry.py](telemetry.py) | Hız/Mach türetme (ölçüm yoksa konumdan) | Türetilen büyüklükler |
| [kayit_donustur.py](kayit_donustur.py) | Eski kayıt → v1 | Eski biçim sorunu |
| [native_picker.py](native_picker.py) | Windows klasör seçme penceresi | Nadiren |
| [operator_control/live_link.py](operator_control/live_link.py) | Sim kontrol portu istemcisi, canlı dosya takibi | Operatör emir türü |
| [web/app.js](web/app.js) | Ana mantık: paneller, ayarlar, kanal panelleri, oynatma | Çoğu arayüz değişikliği |
| [web/channels.js](web/channels.js) | Kanal bildirimi okuma, görünürlük, metin/halka/koni yardımcıları | Yeni kanal türü |
| [web/stream.js](web/stream.js) | `SampleBuffer` (örnek tamponu), `ReplayClock` (oynatma saati), interpolasyon | Oynatma/zaman davranışı |
| [web/scene.js](web/scene.js) / [web/scene2d.js](web/scene2d.js) | 3D (Three.js) / 2D (SVG) çizim | Yeni geometri, etiket, çizgi |
| [web/aircraft3d.js](web/aircraft3d.js) | Yerel uçak/füze model geometrileri | Yeni model |
| [web/recording-geometry.js](web/recording-geometry.js) | "Kayıttan geometri" ayarı: kayıtta olmayan ATA, bearing, mesafe, aspect, closure'ı konumdan hesaplar (C++ tanımlarıyla) | Bu ayarın hesabı |
| [web/units.js](web/units.js) | Birimler, `ENEMY_ZONES` (halka renk ve stilleri), etiket metinleri | Yeni bilinen halka stili |
| [web/decision-log.js](web/decision-log.js), [web/inventory.js](web/inventory.js), [web/recording-menu.js](web/recording-menu.js), [web/ruler.js](web/ruler.js), [web/basemap.js](web/basemap.js) | Karar günlüğü, envanter, kayıt menüsü, cetvel, harita | İlgili özellik |
| [web/operator/](web/operator) | Operatör paneli (`operator-panel.js`, `operator.css`) | Canlı kip kontrolleri |
| [web/index.html](web/index.html), [web/styles.css](web/styles.css) | İskelet ve stil (açık/koyu tema) | Panel yerleşimi, görünüm |
| [web/vendor/](web/vendor) | Three.js ve OrbitControls (yerel) | Sürüm yükseltme |

## Ayarlar

**Komut satırı** (`viewer.py`):

| Argüman | Varsayılan | Anlamı |
|---|---|---|
| `--recording` | `<depo kökü>/recordings` | Oturum klasörü ya da kütüphane kökü |
| `--port` | `8765` | Arayüz portu (yalnız `127.0.0.1`'e bağlanır) |
| `--mode` | `playback` | `playback` ya da `control` (canlı operatör) |
| `--control-port` | `6001` | Sim'in kontrol portu; `control` kipinde kullanılır |

`server.py`'nin ayrı bir komut satırı yoktur; `make_server(store, port)` ile `viewer.py` üzerinden başlar.

**Kayıt dizini.** Görüntüleyici `BVR_RECORDINGS` ortam değişkenini **okumaz**; o değişkeni simülatör kullanır ([scenario.py](../packages/bvr-sim/simulator/scenario.py)). Görüntüleyicinin dizini `--recording` ile verilir, çalışırken de kayıt menüsünden değişir. Menüden seçilen yol tarayıcıda hatırlanır (`localStorage`, `bvrgym-recording-directory`).

**Sunucu sabitleri** (Python):

| Sabit | Dosya | Anlamı |
|---|---|---|
| `settle_seconds=2.0`, `poll_seconds=.25` | `RecordingStore.__init__` | Klasör oturma bekleme ve yoklama |
| `EVENT_LIMIT = 5000` | recordings.py | Tutulan olay sayısı |
| `FOLDER_SCAN_DEPTH = 5` | recordings.py | Kayıt aranan klasör derinliği |
| `LIVE_POLL_S`, `TIMEOUT_S`, `REQUEST_TYPES` | live_link.py | Canlı okuma aralığı, sim zaman aşımı, kabul edilen emir türleri |
| 64 KiB gövde sınırı, `limit=2000` | server.py, `RecordingStore.packet` | POST gövdesi, bir pakette örnek sayısı |

**Arayüz ayarları (tarayıcıda, kayda yazılmaz):**

| Ne | Anahtar (`localStorage`) | Nerede |
|---|---|---|
| Görünüm tercihleri (iz süresi, ölçek, etiketler, halka kutuları, `geometryFromRecording` ...) | `bvrgym-layout-v2` | `app.js` `defaults` nesnesi; yalnız `defaults`'ta olan ve tipi eşleşen anahtarlar geri yüklenir |
| Tema | `bvrgym-viewer-theme` (`dark`/`light`) | `app.js`, `index.html` başındaki betik |
| Gizlenen kanallar | `bvr-gizli-kanallar` (anahtar adı listesi) | `channels.js` `HIDDEN_STORAGE_KEY` |
| Kayıt dizini | `bvrgym-recording-directory` | `recording-menu.js` `storageKey` |

Yeni bir tercih için `defaults`'a doğru tipte bir anahtar ekle, `save()` çağıran bir kontrol bağla; bir sonraki yüklemede otomatik geri gelir.

**JS dosya başı sabitleri:** `RELATIVE_KEYS` (app.js; "Hedefe göre" panelinin gösterdiği ve genel Kanallar panelinde tekrarlanmayan anahtarlar), `ZONE_BY_STYLE` (halka `style` → `ENEMY_ZONES` anahtarı), `METERS_PER_UNIT` (channels.js; halka birimleri), `PHASE_NAMES`/`PHASE_COLORS` (C++ `Phase` sırası), `playbackRates` (app.js), `MANEUVERS`/`THROTTLES`/`SPEEDS` (operator-panel.js).

## Sık yapılan değişiklikler

### 1. Kayda eklenen yeni kanalı göstermek

Genellikle **görüntüleyici kodu değişmez.** Kontrolcü kanalı manifest'te `annotations.<uçak>.channels` altında bildirir ve `annotations/<uçak>.csv`'ye sütun olarak yazar; görüntüleyici türüne bakarak çizer:

```json
{"key": "fuel_kg", "type": "number", "unit": "kg", "label": "Yakıt", "group": "durum"}
{"key": "ewr_range_nm", "type": "ring", "unit": "NM", "center": "self", "style": "ewr", "label": "EWR", "group": "geometri"}
{"key": "radar", "type": "cone", "range_key": "radar_range_nm", "half_angle_key": "radar_gimbal_deg", "label": "Radar", "group": "geometri"}
{"key": "maneuver_probs", "type": "distribution", "options": ["hold", "crank"], "label": "Manevra", "group": "ajan"}
```

| Tür | Görüntüleyicide |
|---|---|
| `text`, `number` (`unit` ile), `percent` (0..1 → %), `flag` (Evet/Hayır), `json` | Kanallar paneli, gruba göre ([`channelText`](web/channels.js)) |
| `distribution` | CSV'de `<key>.<seçenek>` sütunları; "Ajanın kararı" kartı ya da panelde seçenek satırları |
| `ring` | Haritada halka; `center: self` uçağın, `target` hedefin çevresinde |
| `cone` | Haritada radar konisi; `range_key` ve `half_angle_key` başka kanalları işaret eder |
| `maneuver` | Manevra şeridi (`catalog` manifest'te) |
| `line`, bilinmeyen tür | Ham değer olarak listelenir |

"Ajanın kararı" kartı kanalları `group` değerine göre ayırır (`agentChannels`): `olasılık` grubundaki `percent` ateş olasılığı, `ajan` grubundaki ilk `number` beklenti, `ödül` grubu ödül dökümü, `ajan` grubundaki `text` en etkili girdiler. Bu grup adları koda gömülüdür; başka ad kullanılırsa kanal genel Kanallar paneline düşer.

Değişiklik **gerekirse** yalnızca şu durumlarda: bilinen bir halka renginin istenmesi (bkz. tarif 3) ya da yeni tür (tarif 2). Kayıt tarafı için: [02_kayit_ve_goruntuleyici.md](../docs/rehberler/02_kayit_ve_goruntuleyici.md).

### 2. Yeni kanal türü eklemek

1. [web/channels.js](web/channels.js) `channelText` içine türün metin biçimini ekle:
   ```js
   else if(channel.type==='angle'&&Number.isFinite(value)){text=value.toFixed(1)+'°';}
   ```
2. Panel özel satır istiyorsa [web/app.js](web/app.js) `channelPanel` içinde `channel.type==='distribution'` ayrımının yanına dal ekle.
3. Haritada çizilecekse `channels.js`'e `ringsOf`/`coneOf` benzeri bir seçici yaz, `channelGeometry` (app.js) dönüş nesnesine ekle, `scene.js`/`scene2d.js` bunu `analysis` üzerinden çizer (tarif 3).
4. Türü [spesifikasyondaki](../packages/bvr-protocol/KAYIT_SPESIFIKASYONU_V1.md) tabloya ve `bvr_protocol/channels.py`'ye de eklemek ayrı bir protokol kararıdır; yalnız görüntüleyici tarafı yetmez.

### 3. Sahneye yeni geometri (halka/koni) çizmek

- **Bilinen halka stili** (kendi rengi, kutusu): `units.js` `ENEMY_ZONES`'a `{key,field,label,style:'line'|'dash'|'hatch',dark,light}` ekle, `app.js` `ZONE_BY_STYLE`'a `ewr:'ewr'` yaz, `defaults`'a `overlayEwr` tercihini ve Ayarlar'da kutusunu ekle. `style` bilinmiyorsa halka zaten gri düz çizgiyle çıkar (`OTHER_ZONE`).
- **Yeni geometri biçimi:** `channelGeometry` bir `{zones, ownRing, enemyRing, cone}` döner. Yeni alan ekle, `scene.js`'de (3D; radar için `radarPoints` örnek) ve `scene2d.js`'de (SVG; `analysis.cone` bloğu örnek) aynı alanı çiz. İki sahne ayrı koddur, ikisini de güncelle.
- Birim: halka yarıçapı `toMeters(değer, unit)` ile metreye çevrilir; yeni birim için `METERS_PER_UNIT`.

### 4. Yeni web dosyası eklemek

Sunucu yalnız `FILES` sözlüğündeki yolları sunar; listede olmayan her dosya `404` verir. `app.js` içindeki `import` başarısız olunca modül yüklenmez ve **sayfa boş açılır.**

```python
# server.py
FILES['/my-panel.js'] = ('my-panel.js', 'text/javascript; charset=utf-8')
```

Sonra `app.js`'de `import {...} from './my-panel.js';`. Stil dosyasıysa `index.html`'e `<link>` ekle ve `text/css; charset=utf-8` ile kaydet. Alt klasör (`operator/...`) yolu da aynen yazılır.

### 5. Eski formatlı kayıtları dönüştürmek

Spec v1 öncesi kayıtlar ("`<model> (<ad>--<uçak>) [<Takım>].csv`" + tek `calculations.csv`) görüntüleyicide doğrudan açılır: `read_recording` kaydı geçici klasörde v1'e çevirip okur, kaynağa dokunmaz. Kalıcı bir v1 kopyası için:

```powershell
.venv\Scripts\python.exe BVR-Viewer\kayit_donustur.py <eski kayıt ya da kök> <hedef kök>
```

Eski bir C++ kaydının kanalları `CPP_V2_CHANNELS` tablosundan gelir; yeni bir eski anahtar tanıtmak için o tabloya `dict(key=..., type=..., label=..., group=...)` ekle. Tanınmayan sütun için `declared_channels` türü `infer_channel` ile tahmin eder.

### 6. Panel, tema, CSS

- Renkler [web/styles.css](web/styles.css) başındaki `:root` (açık) ve `:root[data-theme=dark]` değişkenlerindedir (`--bg`, `--panel`, `--text`, `--blue`, `--red` ...). Önce değişkeni değiştir; sabit renk yazmaktan kaçın, iki temayı birlikte güncelle.
- Yeni panel: `index.html`'e kapsayıcı ekle, `app.js`'de bir `fooPanel()` yaz, `relativePanel()`/oynatma güncellemesinin çağırdığı yerden çağır. Panel yalnız görünür olduğunda çizilsin (mevcut paneller `hidden` ile saklanır, imza değişince yeniden kurulur).
- Operatör ve karar günlüğü kendi CSS'lerine sahiptir ([operator.css](web/operator/operator.css), [decision-log.css](web/decision-log.css)).

### 7. Canlı (operatör) kip

`--mode control` kipinde `RecordingStore` sim'in kontrol portunu (`--control-port`) yoklar ve sim'in kaydını canlı akıtır. Operatör panelinden gelen emir `POST /api/control` ile `store.control(payload)` → `live_link.send_control`'a gider; geçerli türler `REQUEST_TYPES`'tır. Yeni bir emir için: `operator-panel.js`'te kontrol, `REQUEST_TYPES`'a tür, sim tarafında ([live_control.py](../packages/bvr-sim/simulator/operator_control/live_control.py)) karşılığı. Kontrol kipine özel kod "operatör kontrolü" yorumuyla işaretlidir (`grep -rn "operatör kontrolü"`). Sim tarafının sözleşmesi bu paketin dışındadır.

## Veri akışı

Görüntüleyici disk kayıtlarını doğrulayıp tarayıcıya taşıyan yerel bir HTTP uygulamasıdır; simülasyonla ortak Python nesnesi ya da uçuş komutu kanalı paylaşmaz (kontrol kipindeki operatör emri hariç).

```mermaid
flowchart LR
    D[Kayıt dizini] --> R[recordings.py: okuma ve doğrulama]
    R --> S[RecordingStore: geçerli oturum]
    S --> H[server.py: HTTP]
    H --> B[stream.js: SampleBuffer]
    B --> A[app.js: zaman, seçim, panel]
    A --> V[scene.js / scene2d.js]
    A --> I[inventory.js / units.js]
    V --> M[basemap.js: isteğe bağlı harita]
```

### Okuma ve normalleştirme

- `read_manifest` v1 olmayan manifest'i `OldRecording` ile bildirir; `read_recording` bunu yakalayıp kaydı `kayit_donustur.py` ile geçici klasörde çevirir. Nesneler, türleri, takımları ve füze taşıyıcıları (`carrier`, `slot`) yalnız manifest'ten öğrenilir; dosya ya da sütun adından tahmin yürütülmez.
- `read_csv` `objects/*.csv` okur: `time_s`, `lat_deg`, `lon_deg`, `alt_ft` zorunludur. ft ve kt sütunları (`SOURCE_FIELDS`) metre ve m/s'ye çevrilir; dosya değiştirilmez. Sonlu olmayan değer, geriye giden zaman, aralık dışı koordinat, negatif hız/Mach, yinelenen sütun hata verir. Aynı zamanlı satırlardan sonuncusu kalır; boş hücre önceki değeri taşır, eksik yönelim için `*_known` bayrakları tutulur.
- `assemble` örnekleri ortak zamana göre sıralar ve WGS84 ECEF'ten yerel doğu/kuzey üretir; referans ilk uçak örneğidir. 3D sahne `x=doğu`, `y=irtifa`, `z=-kuzey` kullanır; irtifa kayıttaki referansta kalır.
- Ölçülen TAS ve Mach önceliklidir. TAS yoksa `telemetry.py` son ~1 s'lik ECEF hareketinden konum hızı, Mach yoksa standart atmosferden tahmin üretir.
- Füze sahipliği manifest'teki `carrier` ile çözülür; çözülemeyen mühimmat ayrı tutulur ve uyarılır. Uçuş ölçümü olmayan slot envantere girer, iz oluşturmaz.
- `events.jsonl` zaman ve `seq`'e göre sıralanır, ilk `EVENT_LIMIT` (5000) olay tutulur. `missile_hit`/`missile_lost` ajan ve slot üzerinden envantere bağlanır; sonuç olaydan başka yerden tahmin edilmez.
- Kontrolcü kanalları (`annotations/<uçak>.csv`) türüne göre çözülür ve uçak ölçümüne **tam eşit** zamanla bağlanır (`attach_calculations`); eşleşmeyen satır gösterilmez, uyarılır. Geçiş için `_nm`/`_kt`/`_ft` anahtarlarının metre karşılıkları (`_m`, `_mps`) okumada eklenir.

### Dizin izleme

İmza (`fingerprint`) kayıt dosyalarının (`objects/`, `annotations/`, üst düzey eski CSV'ler, `manifest.json`, `events.jsonl`) yol, boyut ve değişme zamanıdır. Yoklama `0.25 s`, oturma süresi `2 s`. Okumadan sonra imza tekrar karşılaştırılır; tam ve geçerli sonuç gelince örnekler, nesneler, kayıt adı ve oturum kimliği birlikte değişir. Boş ya da yazılmakta olan kayıtta bekleme sürer; okuma hatasında eski geçerli kayıt korunur ve hata bildirilir. CSV'de tamamlanma işareti olmadığı için uzun bir yazım duraklaması ayırt edilemez. Bütün örnekler bellekte tutulur. Kontrol kipinde oturma beklenmez, yeni satırlar aynı oturuma eklenir.

### HTTP sözleşmesi

Sunucu yalnız `127.0.0.1`'e bağlanır. POST istekleri JSON nesnesi ister, gövde sınırı 64 KiB; tarayıcı Origin gönderirse aynı origin kontrol edilir.

| Uç | İşlev |
|---|---|
| `GET /api/state?after=...&session=...` | Metadata ve en fazla 2000 örneklik parça |
| `GET /api/recordings` | Katalog: dizindeki kayıtlar ve uçuş içeren alt klasörler (`FOLDER_SCAN_DEPTH`) |
| `POST /api/directory` `{path}` ya da `{up: true}` | Listelenen dizini değiştirir; açık uçuşu değiştirmez |
| `POST /api/choose-directory` `{}` | Windows klasör seçimi; iptal mevcut dizini korur |
| `POST /api/open` `{id}` | Kaydı oturma/doğrulama yoluyla açar |
| `POST /api/delete` `{id}` | Kaydın dosyalarını siler; boş kalan `objects/`, `annotations/` ve alt kayıt klasörü kaldırılır, katalog kökü kalmaz |
| `POST /api/mode` `{mode}` | `playback` / `control` |
| `POST /api/control` | Operatör emrini sim'in kontrol portuna iletir, cevabı döner |

Paket (`RecordingStore.packet`) `schema_version=3`, `source="bvr-recording-v1"` taşır. `session` geçerli veri sürümü, `cursor` gönderilen örneklerin sonu, `sequence` toplam örnek sayısıdır; oturum değişirse eski cursor geçersizleşir ve aktarım baştan başlar. Ayrıca bounds, kayıt adı/yolu, uyarılar, envanter, olaylar, manifest özeti, kanallar, kontrolcüler, harita referansı ve canlı kip alanları gelir.

### Tarayıcı zamanı ve çizim

`SampleBuffer` tekrar gelen `sequence` değerlerini atlar, örnekleri nesne izlerine ayırır. `ReplayClock` gerçek zaman farkını oynatma hızıyla çarpar ve kayıt sınırlarında tutar. `interpolate` konum/ölçüm alanlarını doğrusal, heading ve roll'u en kısa açıdan ara değerler; gaz komutu ve `calc` önceki örnekten gelir. Uçaklar ilk ölçümden önce görünmez; füzeler yalnız kendi ölçüm aralığında oynatılır. İz çiziminde ikili arama ve nokta azaltma (`sampleWindow`) kullanılır; ham örnekler silinmez.

Analiz bakışı seçili uçak, seçili füzenin taşıyıcısı ya da uygun dost uçaktır. Hedef çizgisi, radar konisi ve halkalar kayıtlı kanal değerlerinden çizilir; 2D/3D yalnız gösterim seçimidir.

`basemap.js` ilk uçak referansıyla aynı ECEF/yerel dönüşümü kullanır, görünen bölge için Web Mercator karolarını doğrudan tarayıcıdan `tile.openstreetmap.org`'dan ister ve önbellekte tutar. Katman kapalıyken istek başlamaz; harita hatası uçuş verisini etkilemez. Harita 0 m zemindeki görseldir; arazi yüksekliği ya da jeoit dönüşümü değildir.

## Doğrulama

### Python testleri

Depo kökünden:

```powershell
.venv\Scripts\python.exe -m pytest BVR-Viewer\tests -q
```

42 test: v1 kayıt okuma (manifest, nesneler, kanal türleri), koordinat ve hız dönüşümleri, kanalların ölçüme tam zamanla bağlanması, eski biçimin açılması ve dönüştürücü, gerçek simülatör kaydedicisiyle uçtan uca kayıt (canlı okuyucunun ilk ölçümden sonra açabilmesi dahil), alt klasörlerde canlı izleme, kayıt deposu (oturma, hatalı kayıtta eskisini koruma, sayfalama), katalog ve silme, HTTP uçları. Windows klasör penceresi taklit edilir. Bütün sistem (protokol, simülatör, karakterizasyon) için depo kökündeki [README](../README.md#testler) test komutu kullanılır.

### JavaScript ve tarayıcı testleri

Node.js gerekir (**bu makinede yok**; normal çalışma için gerekmez). Görüntüleyici dizininde:

```powershell
node --test tests/stream.test.mjs tests/units.test.mjs tests/range.test.mjs tests/basemap.test.mjs
node tests/browser-qa.mjs --python "C:\ortam\python.exe" --playwright "C:\paketler\playwright\index.js" --browser "C:\tarayici\chrome.exe"
```

İlki oynatma saati, interpolasyon, birimler, nesne ölçeği, menzil yardımcıları ve harita projeksiyonunu sınar. `browser-qa.mjs` ve `review-browser.mjs` Playwright ile ayrı sunucu ve geçici kayıt açar (Playwright ve uyumlu Chromium gerekir).

### Elle ve ekran görüntüsüyle kontrol

- Görüntüleyiciyi ayrı bir portta (ör. `--port 8766`) bir kayıtla aç, **sert yenile** (Ctrl+F5; modül önbelleği takılabilir), konsolda hata olmadığını ve 2D ile 3D'nin ikisinin de çizdiğini gör.
- Node yoksa başsız Chrome ile ekran görüntüsü: görüntüleyici bir kayıtla çalışırken `chrome --headless=new --window-size=1700,1000 --virtual-time-budget=30000 --screenshot=ekran.png http://127.0.0.1:8766/`. Büyük kayıtta yükleme sanal süreye sığmazsa sahne boş çıkar; süreyi artır.
- Denenecekler: kayıt açma/silme, hatalı kayıtta eski görüntünün korunması, iki görünümde hedef/radar/halka katmanları, Ayarlar → Görünüm · kanallar, zaman sarma, klavye, birimler, panel boyutlandırma, tema, harita. Spec v1 uyumu için BVR adlarını taşımayan bir kayıt da aç (genel Kanallar paneli, bilinmeyen stilde gri halka).

### Sınırlar

- JS ve Playwright testleri bu ortamda koşulmaz; JS değişikliği yalnız elle ya da ekran görüntüsüyle doğrulanır.
- Sim → kayıt → görüntüleyici zinciri (`hello` → `hello_ack` → `state`/`command` × N → `end`; kaydedici `objects/`, `events.jsonl`, `annotations/`, `manifest.json` yazar; görüntüleyici `read_recording` ile okur) depo kökündeki `tests/karakterizasyon` ile başvuruya karşı birebir sınanır; görüntüleyicinin çizimini sınamaz.

## Dikkat

- **Spec v1 uyumu:** Görüntüleyici anahtar adına değil kanal türüne bakmalı; `RELATIVE_KEYS` ve "Hedefe göre" paneli yalnız önerilen adlar içindir ve adlar yoksa gizlenmelidir. Başka bir projenin kaydı ayarsız açılabilmeli (genel Kanallar paneli, bilinmeyen stil için gri halka).
- **`FILES` beyaz listesi:** Yeni dosya eklenip listeye yazılmazsa sayfa boş kalır (tarif 4).
- **Eski kayıtlar:** `recordings.py` eski biçimi kendisi okumaz, dönüştürücüden geçirir; eski biçime özel kod gerekiyorsa `kayit_donustur.py`'ye ekle.
- **Salt okunur sözleşme:** POST uçları `server.py` içindeki izin listesiyle sınırlıdır, aynı origin ve JSON ister. Uçuş komutu uygulayan bir uç ekleme; operatör emri yalnız sim'in kontrol portuna iletilir. `/api/delete` yalnız kayıt dosyalarını siler.
- **Hesabı yeniden üretme:** Görüntüleyici kontrolcünün kaydettiği değeri çizer, geometrisini kendisi hesaplamaz (yalnız "içinde" vurgusu için mesafe ölçer; istisna, kullanıcının açtığı "Kayıttan geometri" ayarıdır ve kayıtta değeri olan alana dokunmaz). Yeni hesabı kontrolcüde kanala yaz.
- **İki sahne:** 3D ve 2D ayrı koddur; görsel bir özelliği ikisine de ekle.
