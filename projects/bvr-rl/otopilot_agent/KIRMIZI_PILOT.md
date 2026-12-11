# Kırmızı pilot: davranış

Kırmızı uçak (ajanın rakibi) her aşamada kurallı bir pilotla uçar. Kod: `pilots.py` (pilot sınıfları), `maneuvers.py`
(manevralar), `stages/<aşama>/pilot.py` (aşamanın pilotu ve ayarları), `stages/<aşama>/episode.yaml` (füze sayısı).

Pilot her tick (1/12 s) kendi Picture'ına bakar ve bir manevra seçer. Ajan gibi 2 saniyede bir karar vermez.

Manevralar ajanınkilerle aynı sınıflardır (`maneuvers.py`): art yakıcı yok, hepsi askeri güç; out dışındaki
manevralar savaş irtifasına (bölümün başlangıç irtifası) döner, out'tan sonra uçak geri tırmanır.

## Aşamalara göre kırmızı

| Aşama | Pilot | Füze | Davranış |
|---|---|---|---|
| 1_atis | `ReactingPilot` | 0 | Maviyi kovalar. Mavinin füzesi havadayken crank'le yana açılır (taraf rastgele), füze bitince yeniden kovalar. Datalink'i koparılan uzak atış ıskalar. |
| 2_atis_menzili | `NormalPilot` (füzesiz) | 0 | Kovalar. Mavinin füzesine notch ya da drag yapar, sonra recommit. |
| 3_savunma | `ShooterPilot` + `AfterLaunchPilot` | 1 | İlk tick'te atar. Pitbull'a kadar crank, sonra pump. Füze bitince de pump'ta kalır. |
| 4_rastgele_atan | `ShooterPilot` + `AfterLaunchPilot` | 1 | 10–60 NM arası rastgele bir menzilde bir kez atar. Pitbull'a kadar crank, füze bitene kadar pump, sonra recommit. |
| 5_tek_fuzeli_dusman | `NormalPilot` | 1 | Normal düşman tek füzeyle, 80 NM'den burun buruna. 4. aşamadan farkı: mavinin füzesine savunur, kötü zamanlı atış ıskalar. |
| 6_normal_dusman | `NormalPilot` | 2–5 | Normal düşman (aşağıda), 80 NM'den burun buruna başlar. |
| 7_normal_dusman_genel | `NormalPilot` | 4 | Normal düşman. Başlangıç menzili, yön, irtifa ve hız rastgele. |

6, 7 ve 8. aşamalarda normal düşmanın atış doktrini **her atıştan sonra yeniden seçilir** (ezberlenecek sabit profil yok):

| Doktrin | Ne zaman atar | MAR |
|---|---|---|
| `wez` | Rmax'ının 0.65–0.85'inde (baskı atışı) | dinamik MAR'da döner |
| `dor` | kendi DOR'una girince | dinamik MAR'da döner |
| `nez` | mavinin kaçamayacağı mesafenin (NEZ) 1.0–1.2 katında | atana kadar MAR'ı yok sayar (risk alır) |

Sınavda ilk atışın doktrini uçuş sırasına göre dönüşümlü (24 uçuşta 8/8/8), sonrakiler rastgele. MAR sabit 12 NM değil,
`engagement.mar_nm` (C++ ile aynı hesap). Bantlar tasarım seçimidir. Füzesi biten kırmızı seyir gazıyla (0.45) çekilir.

**Uyarıya dayalı savunma** (4, 6, 7, 8. aşama; `pilots.WarningDefense`): kırmızı "çarpmaya kaç s kaldı"yı bilmez, pilotun
eline geçen uyarıya göre döner. Her gelen füzede bir uyarı seçilir, savunma o uyarıdan gecikme kadar sonra başlar:

| Aşama | MAW (pitbull) payı | MLW'den (atış) gecikme | MAW'dan gecikme |
|---|---|---|---|
| 4_bvr_temel | %80 (kolaylaştırma: geç savunma) | 0–5 s | 2–6 s |
| 6, 7, 8 | %60 (pilot genelde pitbull'da döner) | 0–5 s | 0–4 s |

Uyarıların anı OPRF'e dayanır (MLW füze atılınca, MAW füze kendi arayıcısını açınca); paylar ve gecikmeler tasarım seçimidir.

Füze sayısı `episode.yaml` içindeki `enemy_missiles: [en az, en çok]` alanından her bölümün başında seçilir.

## Normal düşman (`NormalPilot`)

### Her tick'te manevra seçimi

Kurallar sırayla denenir, ilk tutan uygulanır:

| Sıra | Koşul | Manevra | Açıklama |
|---|---|---|---|
| 1. Savun | Bana gelen füzenin varmasına T saniye ya da daha az kaldı; o füze yenilene ya da bitene kadar sürer | `Notch`, `Drag` ya da `Out` | Tehdide dik uçar (notch) ya da sırtını döner (drag / out). Füze benden yavaş ve bana yaklaşmıyorsa yenilmiştir, bir daha savunma başlatmaz. |
| 2. Destekle | Havada füzem var ve henüz pitbull'a girmedi | `Crank` | Maviyi radar gimbal'inin kenarında (57°) tutarak döner. Datalink füzeyi güdmeye devam eder. |
| 2b. Dönene bas | Mavi sırtını döndü (ben onun burnunun 90°'sinden gerideyim) | `Pursuit("pure")` | Pump ve MAR kaçışı yapmaz, kovalar. Arkasını dönmenin bedeli rakibe mesafe kazandırmak: mavi geri döndüğünde kırmızı daha yakından atar. |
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
| Savunma zamanı | Her gelen füzede | 2, 3, 5. aşama: çarpmaya T s kala (10–18 s). 4, 6, 7, 8. aşama: uyarıya dayalı (aşağıda) |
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
| Atış oranı, savunma zamanı bantları / uyarı kuralı, notch ve baskı payları | `stages/<aşama>/pilot.py` (`FIRE_FRACTION_BAND`, `DEFENSE_TIME_BAND_S` ya da `WARNING_DEFENSE`, `NOTCH_SHARE`, `PRESS_SHARE`) |
| Füze sayısı | `stages/<aşama>/episode.yaml` → `enemy_missiles` |
| Crank açısı, recommit atış açısı, dönüş g'si | `bridge/profiles.py` (F-16: gimbal 60°, crank 57°, recommit ATA 30°, out_g 6) |
| Karşılaştırma pilotunun sabitleri | `env/combat_env.py` (`BASELINE_FIRE_FRACTION`, `BASELINE_DEFENSE_TIME_S`) |
