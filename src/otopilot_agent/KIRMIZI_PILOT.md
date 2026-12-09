# Kırmızı pilot: davranış

Kırmızı uçak (ajanın rakibi) her aşamada kurallı bir pilotla uçar. Kod: `pilots.py` (pilot sınıfları), `maneuvers.py`
(manevralar), `stages/<aşama>/pilot.py` (aşamanın pilotu ve ayarları), `stages/<aşama>/episode.yaml` (füze sayısı).

Pilot her tick (1/12 s) kendi Picture'ına bakar ve bir manevra seçer. Ajan gibi 2 saniyede bir karar vermez.

## Aşamalara göre kırmızı

| Aşama | Pilot | Füze | Davranış |
|---|---|---|---|
| 1_atis | `ManeuverPilot(Pursuit)` | 0 | Maviyi kovalar (pure pursuit). Savunmaz. |
| 2_atis_menzili | `NormalPilot` (füzesiz) | 0 | Kovalar. Mavinin füzesine notch ya da drag yapar, sonra recommit. |
| 3_savunma | `ShooterPilot` + `AfterLaunchPilot` | 1 | İlk tick'te atar. Pitbull'a kadar crank, sonra pump. Füze bitince de pump'ta kalır. |
| 4_rastgele_atan | `ShooterPilot` + `AfterLaunchPilot` | 1 | 10–60 NM arası rastgele bir menzilde bir kez atar. Pitbull'a kadar crank, füze bitene kadar pump, sonra recommit. |
| 5_tek_fuzeli_dusman | `NormalPilot` | 1 | Normal düşman tek füzeyle, 80 NM'den burun buruna. 4. aşamadan farkı: mavinin füzesine savunur, kötü zamanlı atış ıskalar. |
| 6_normal_dusman | `NormalPilot` | 2–3 | Normal düşman (aşağıda), 80 NM'den burun buruna başlar. |
| 7_normal_dusman_genel | `NormalPilot` | 2–4 | Normal düşman. Başlangıç menzili, yön, irtifa ve hız rastgele. |

Füze sayısı `episode.yaml` içindeki `enemy_missiles: [en az, en çok]` alanından her bölümün başında seçilir.

## Normal düşman (`NormalPilot`)

### Her tick'te manevra seçimi

Kurallar sırayla denenir, ilk tutan uygulanır:

| Sıra | Koşul | Manevra | Açıklama |
|---|---|---|---|
| 1. Savun | Bana gelen füzenin varmasına T saniye ya da daha az kaldı | `Notch` ya da `Drag` | Tehdide dik uçar (notch) ya da sırtını döner (drag). |
| 2. Destekle | Havada füzem var ve henüz pitbull'a girmedi | `Crank` | Maviyi radar gimbal'inin kenarında (57°) tutarak döner. Datalink füzeyi güdmeye devam eder. |
| 3. Pump | Havadaki füzem pitbull'a girdi | `Pump` | Füze artık kendi arayıcısıyla gidiyor. Kırmızı maviye sırtını döner (drag gibi) ve menzili açar. Füze bitene kadar sürer. |
| 4. Geri dön | Daha önce savundum ya da pump yaptım | `RecommitPursuit` | Sert dönüşle atış açısına (ATA 30°) gelir, sonra pure pursuit. |
| 5. Yaklaş | Diğer her durumda | `Pursuit("pure")` | Burnu maviye doğru uçar. |

**Baskı:** Her pitbull'da %30 olasılıkla pump yapılmaz, 3. kural atlanır. Kırmızı maviye yaklaşmaya devam eder (4. ya da 5. kural).

### Atış

Kırmızı şu koşulların hepsi sağlanınca atar:

- savunmuyor,
- havada füzesi yok (at, bak, at: aynı anda tek füze),
- rafta füzesi var, mavi WEZ'inde ve radar gimbal'inde (±60°) (`can_fire`),
- menzil ≤ f × Rmax.

Füzeler tek tek atıldığı için kırmızının her füzesi yukarıdaki döngüyü baştan başlatır.

### Rastgelelik: her olayda yeniden

Bölüm başında tek bir ayar seçilseydi ajan onu ilk atışta görüp ezberlerdi. Bu yüzden her karar olduğu anda yeniden seçilir:

| Karar | Ne zaman seçilir | Aralık (5., 6. ve 7. aşama) |
|---|---|---|
| Atış oranı f | Bölüm başında ve her atıştan sonra (sıradaki atış için) | 0.5–0.9 × Rmax |
| Crank tarafı | Her atışta | sol / sağ, %50 / %50 |
| Savunma türü | Her yeni gelen füzede (o an savunmuyorsa) | notch / drag, %50 / %50 |
| Savunma zamanı T | Savunma türüyle birlikte | 20–40 s |
| Pump ya da baskı | Her pitbull'da | pump %70 / baskı %30 |

Sınavda bu seçimler sabit tohumlu üreteçle yapılır. Aynı sınav uçuşu her seferinde aynı kırmızıyla uçulur.

### Örnek bir angajman (3 füzeli kırmızı)

1. **Yaklaş:** Pure pursuit ile maviye uçar.
2. **1. atış:** Menzil 0.8 × Rmax'a inince atar. Sıradaki atış için yeni oran seçilir, örneğin 0.6.
3. **Destekle:** Sağa crank yapar, füze datalink'le güdülür.
4. **Pump:** Füze pitbull'a girer. Kırmızı sırtını döner ve menzili açar.
5. **Savun:** Bu sırada mavi atarsa, füzesinin varmasına 27 s kalınca notch yapar.
6. **Geri dön:** Kendi füzesi biter, mavinin füzesi ıskalar. Recommit ile sert döner ve yeniden yaklaşır.
7. **2. atış:** Menzil 0.6 × Rmax'a inince ikinci füzeyi atar. Ardından yine crank ve pitbull gelir. Bu pitbull'da baskı seçilirse pump yapmaz, maviye yaklaşmaya devam eder.
8. **Döngü:** Füzeleri bitene ya da biri düşene kadar sürer.

## Tek atışlı kırmızı (3. ve 4. aşama)

`ShooterPilot` atış menziline kadar `before_fire` pilotuyla uçar (pure pursuit), bir kez atar, sonra `after_fire` pilotuna geçer.
`AfterLaunchPilot`:

- **Crank:** Füze havada görülene ve pitbull'a girene kadar.
- **Pump:** Pitbull'dan sonra, füze bitene kadar.
- **Füze bitince:** 3. aşamada pump sürer (aşamanın konusu savunma). 4. aşamada recommit, sonra pure pursuit.

Crank tarafı ve (4. aşamada) atış menzili bölüm başında rastgele seçilir.

## Karşılaştırma pilotu (mavi)

Raporlardaki çıta, hedef sınavında maviyi uçuran `NormalPilot`'tur. Rastgelelik kullanmaz (`env/combat_env.py`):

- Her atış 0.7 × Rmax'ta.
- Savunma her zaman notch, T = 30 s.
- Crank tarafı otomatik.
- Pitbull'da her zaman pump.

## Ajan kırmızı hakkında ne görür

Ajan kırmızının rafta kaç füzesi kaldığını görmez. Gözlemde yalnızca kendisine atılmış füzeler var: havadakilerin
konumu, hızı ve varış süresi, bitenler için de "ıskaladı" bayrağı (6 yuva, `common.yaml` → `missile_slots`). Füze sayısı
2–4 arasında rastgele olduğu için, bir füzeyi ıskalatmak kırmızının bittiği anlamına gelmez.

## Neden böyle

- **Pump:** Önceki sürümde kırmızı pitbull'dan sonra dümdüz maviye yaklaşıyordu. Tek füzesi de olduğu için ajan
  "kırmızının füzesini boşa çıkar, sonra dipten (0.1–0.25 Rmax) vur" stratejisini öğrendi (deneme1_6_7, 12 sınav uçuşunun
  12'si). Pitbull'dan sonra desteğe gerek yok. Sırt dönmek karşı atışı zorlaştırır ve menzili yeniden açar. BVR'de
  "Fox-3, pump" olarak bilinen davranış budur.
- **Baskı (%30):** Ajan "her kırmızı pitbull'da döner" diye ezberlemesin. Bazı kırmızılar yaklaşmaya devam eder.
- **Her olayda rastgele seçim:** Aynı bölümde ikinci atışın menzili, ikinci savunmanın türü ve tarafı ilkinden
  bağımsızdır. Ajan ilk atıştan sonrakileri tahmin edemez.
- **Rastgele füze sayısı:** Ajan sabit bir sayıya alışmasın.

## Ayarların yeri

| Ayar | Dosya |
|---|---|
| Atış oranı, savunma zamanı bantları, notch ve baskı payları | `stages/<aşama>/pilot.py` (`FIRE_FRACTION_BAND`, `DEFENSE_TIME_BAND_S`, `NOTCH_SHARE`, `PRESS_SHARE`) |
| Füze sayısı | `stages/<aşama>/episode.yaml` → `enemy_missiles` |
| Crank açısı, recommit atış açısı, dönüş g'si | `bridge/profiles.py` (F-16: gimbal 60°, crank 57°, recommit ATA 30°, out_g 6) |
| Karşılaştırma pilotunun sabitleri | `env/combat_env.py` (`BASELINE_FIRE_FRACTION`, `BASELINE_DEFENSE_TIME_S`) |
