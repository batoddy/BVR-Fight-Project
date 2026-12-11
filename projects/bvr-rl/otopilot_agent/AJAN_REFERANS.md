# RL Ajanı Referans Belgesi (Girdi, Çıktı ve Ödül Havuzu)

Bu belge `otopilot_agent` ajanının güncel **gözlem uzayını (girdiler)**, **eylem uzayını (çıktılar)**, **ödül havuzunu** ve **müfredat özetini** tek yerde toplar.
Kaynak dosyalar: `common.yaml`, `env/observation.py`, `env/actions.py`, `env/reward.py`, `training/policy.py`, `maneuvers.py`, `run.py`.

---

## 1. Girdiler (Observation Space — 114 Sayı)

Ajan her **2 saniyede bir** (`decision_ticks: 24`, `1/12 s` tick) `float32[114]` vektörü alır (`ACTION_COUNT = 10`).
Füze yuvaları atış sırasına değil **tehlikeye** göre dolar: 1. tehdit yuvası her zaman bana en kısa sürede varacak füzedir.
Bitmiş füzeler yuva tutmaz, sonuçları sayılarda kalır.

| Blok | İndeks Aralığı | Boyut | Açıklama |
|---|---|---:|---|
| **Kendim** | `0 – 14` | 15 | Kendi uçağımın kinematiği, yakıt, tetik durumu, savaş irtifasına göre irtifa |
| **Düşman Uçak** | `15 – 33` | 19 | Düşmanın bana göre konumu, hızı, WEZ ve Rmax oranları, NEZ / MAR / DOR oranları |
| **Düşman Füzeleri** | `34 – 84` | 51 (`3 × 17`) | Havadaki düşman füzeleri, TTI'ye göre sıralı (en tehlikelisi önde) |
| **Füze Sayıları** | `85 – 89` | 5 | Düşmanın attığı / ıskalayan, rafımdaki / attığım / ıskalayan |
| **Kendi Füzelerim** | `90 – 103` | 14 (`2 × 7`) | Havadaki füzelerim, hedefe kalan süreye göre sıralı |
| **Son Eylem** | `104 – 113` | 10 | Bir önceki adımda seçilen manevra (one-hot) |
| **Toplam** | `0 – 113` | **114** | |

### 1.1 Kendim (`0 – 14`, 15 sayı)

| İndeks | Ad (Rapor) | Hesap / Ölçek | Açıklama |
|---:|---|---|---|
| 0 | `ben: irtifa` | `altitude_ft / 40000` | MSL irtifa |
| 1 | `ben: Mach` | `mach / 2.0` | Mach sayısı |
| 2 | `ben: gaz` | `throttle` (`0..1`) | Sim'in son uyguladığı gaz (`0.5` askeri güç; art yakıcı kullanılmıyor) |
| 3 | `ben: g` | `load_factor_g / max_g` | Anlık yük faktörü (`max_g = 9.0`) |
| 4 | `ben: yatış sin` | `sin(roll)` | Yatış açısı sinüsü (`+` sağa) |
| 5 | `ben: yatış cos` | `cos(roll)` | Yatış açısı kosinüsü |
| 6 | `ben: tırmanma` | `climb_sine` (`-1..1`) | Uçuş yolu açısının sinüsü (`+` tırmanma, `-` alçalma) |
| 7 | `ben: dönüş hızı` | `turn_rate_dps / 20.0` | Heading değişim hızı (`+` sağa) |
| 8 | `ben: ileri ivme` | `longitudinal_accel_g` | Gövde ekseni boyunca ivme (`+` hızlanıyor) |
| 9 | `ben: manevra oturdu` | `0 / 1` | Seçili manevra hedefine oturdu mu (`SATISFIED` / `DONE`) |
| 10 | `ben: geçen süre` | `time_s / fire_time_limit_s` | Bölüm süresine göre ilerleme |
| 11 | `ben: atış bekleme` | `cooldown_rem / 10.0` (`0..1`) | Salvo bekleme süresinden kalan oran |
| 12 | `ben: tetik açık` | `0 / 1` | **`CAN_FIRE_INDEX`** — hazır füze + WEZ + gimbal + cooldown dolmuş |
| 13 | `ben: yakıt oranı` | `fuel_kg / initial_fuel_kg` (`0..1`) | Kalan yakıt oranı |
| 14 | `ben: savaş irtifasına göre` | `(alt - savaş irtifası) / 10000` | `+` savaş irtifasının üstündeyim; savaş irtifası bölümün başlangıç irtifası |

### 1.2 Düşman Uçak (`15 – 33`, 19 sayı)

Düşman görünmüyorsa tamamı `0.0`.

| İndeks | Ad | Hesap / Ölçek | Açıklama |
|---:|---|---|---|
| 15 | `düşman: var mı` | `0 / 1` | Düşman görünür durumda mı |
| 16 | `düşman: menzil` | `range_3d_nm / 100.0` | 3B mesafe |
| 17–18 | `düşman: ATA sin / cos` | `sin/cos(ata)` | Burnuma göre düşman açısı (`0°` tam burunda, `+` sağda) |
| 19 | `düşman: irtifa farkı` | `(enemy_alt - own_alt) / 10000` | `+` düşman benden yüksekte |
| 20–21 | `düşman: hız yönü sin / cos` | `sin/cos(vel_off_nose)` | Düşman hız vektörünün burnuma göre açısı |
| 22 | `düşman: tırmanma` | `climb_sine` | Düşmanın tırmanma sinüsü |
| 23 | `düşman: hız` | `speed_kt / 1000.0` | Düşman hızı |
| 24–25 | `düşman: TA sin / cos` | `sin/cos(ta)` | Düşmanın burnuna göre benim açım (`0°` burnu bende) |
| 26 | `düşman: radar payı` | `(gimbal - |TA|) / gimbal` | `1` burnu tam bende, `0` gimbal sınırı, `< 0` beni radarında tutamıyor |
| 27 | `düşman: WEZ'imde` | `0 / 1` | Düşman benim AIM-120C WEZ'imde mi |
| 28 | `düşman: menzil / Rmax'ım` | `range_3d_nm / my_rmax_nm` | `1.0` WEZ kenarı, küçüldükçe daha yakından atış |
| 29 | `düşman: menzil / düşmanın Rmax'ı` | `range_3d_nm / enemy_rmax_nm` | `< 1.0` ise ben düşmanın WEZ'indeyim |
| 30 | `düşman: menzil / NEZ'im` | `range / nez_nm(düşman, ben)` (tavan 5) | `≤ 1.0`: şimdi atarsam düşman out yapsa da kaçamaz |
| 31 | `düşman: menzil / düşmanın NEZ'i` | `range / nez_nm(ben, düşman)` (tavan 5) | `≤ 1.0`: düşman şimdi atarsa ben kaçamam |
| 32 | `düşman: menzil / MAR'ım` | `range / mar_nm(ben, düşman)` (tavan 5) | `≤ 1.0`: dönüp kaçma emniyetimi kaybettim |
| 33 | `düşman: menzil / DOR'um` | `range / dor_nm(ben, düşman)` (tavan 5) | `≤ 1.0`: dönmek için son konforlu mesafe |

NEZ / MAR / DOR: `bridge/engagement.py`, C++ `engagement.cpp` ile aynı hesap. Temeli R_cold (kaçan hedefe füzenin yetiştiği en büyük
mesafe): `{2.514, 0.1109, −0.00158, 0.00002, ×1.1}`, bugünkü sim'le doğrulandı (2026-12-11; 4–10 km'de ort. 0.04 NM, 12 km'de %4).
Out dönüşü 4 g (C++ profilinde 6 g).

### 1.3 Düşman Füzeleri (`34 – 84`, 3 yuva × 17 sayı)

Havadaki düşman füzeleri bana varma süresine (TTI) göre sıralanır; yaklaşmayanlar en sonda. Boş yuva `0.0`.
Aynı anda 3'ten çok füze havadaysa en az tehlikeli olanlar gözleme girmez.

| Yuva İçi Sıra | Ad | Hesap / Ölçek | Açıklama |
|---:|---|---|---|
| 0–8 | Cisim özellikleri (9) | `object_features(..., 2500 kt)` | `var mı`, `menzil`, `ATA sin/cos`, `irtifa farkı`, `hız yönü sin/cos`, `tırmanma`, `hız` |
| 9 | `uçuş süresi` | `flight_time_s / 200.0` | Füzenin havada kalma süresi |
| 10 | `pitbull` | `0 / 1` | Kendi aktif arayıcısıyla güdülüyor mu |
| 11 | `kapanma` | `closure_kt / 2500.0` | `+` yaklaşıyor, `-` uzaklaşıyor |
| 12 | `kalan süre` | `min(tti_s, 120.0) / 60.0` | Çarpmaya tahmini süre (tavan 120 s) |
| 13–14 | `burun açısı sin / cos` | `sin/cos(aspect)` | Füze burnunun bana açısı (`0°` bana nişanlı) |
| 15 | `ivme` | `accel_kt_s / 100.0` | `+` motor yanıyor, `-` enerji kaybediyor |
| 16 | `yenildi` | `0 / 1` | Füze benden yavaş ve bana yaklaşmıyor (kaçtığım sürece yetişemez) |

### 1.4 Füze Sayıları (`85 – 89`, 5 sayı, her biri `/ 6`)

| İndeks | Ad | Açıklama |
|---:|---|---|
| 85 | `sayı: düşmanın attığı` | Bana atılan füze sayısı (havada ya da bitmiş) |
| 86 | `sayı: düşmanın ıskalayan` | Bunlardan ıskalayarak bitenler |
| 87 | `sayı: rafımda hazır` | Atılmayı bekleyen füzelerim |
| 88 | `sayı: attığım` | Attığım füze sayısı (havada ya da bitmiş) |
| 89 | `sayı: ıskalayan` | Benim ıskalayan füzelerim |

### 1.5 Kendi Füzelerim (`90 – 103`, 2 yuva × 7 sayı)

Havadaki füzelerim hedefe kalan süreye göre sıralanır (en yakın vuracak önde). Uçuş sayıları (1–6) yalnızca hedef görünüyorsa doludur.

| Yuva İçi Sıra | Ad | Hesap / Ölçek | Açıklama |
|---:|---|---|---|
| 0 | `var mı` | `0 / 1` | Yuvada havada füze var mı |
| 1 | `uçuş süresi` | `flight_time_s / 200.0` | Havada kalma süresi |
| 2 | `güdümlü` | `0 / 1` | `datalink` veya `seeker` aktif mi (`0` ise inertial / kör) |
| 3 | `pitbull` | `0 / 1` | Aktif arayıcı devrede mi |
| 4 | `hedefe menzil` | `range_3d_nm / 100.0` | Füzenin hedefe mesafesi |
| 5 | `hedefe kapanma` | `closure_kt / 2500.0` | Hedefe kapanma hızı |
| 6 | `hedefe kalan süre` | `min(tti_s, 120.0) / 60.0` | Hedefe tahmini varış süresi |

### 1.6 Son Eylem (`104 – 113`, 10 sayı)
- Son adımda seçilen manevranın 10 boyutlu one-hot vektörü.

---

## 2. Çıktılar (Action Space — `MultiDiscrete([10, 2])`)

Ağ her 2 s adımda **iki ayrı başlık** üretir: `[manevra (0..9), ateş (0..1)]`.
Ağ mimarisi: `pi = [256, 256]`, `vf = [256, 256]` (`MaskedActorCriticPolicy`).

### 2.1 Manevra Çıktısı (`0 – 9`)

**Gaz (tüm manevralar, kırmızı da):** art yakıcı **yok**; bütün manevralar **askeri güç** (`0.50`).
Art yakıcısız out ilk 30 s'de 70–150 kt yavaş, 120 s'de fark 20–50 kt.
Ölçüm (sim, 60 s sürekli dönüş, Mach 0.9'dan): askeri güç 30 bin ft'te 3 g'de Mach 0.84'e, 4 g'de 0.58'e düşer.

**İrtifa:** out dışındaki manevralar **savaş irtifasını** (bölümün başlangıç irtifası) tutar; out'tan sonra uçak geri tırmanır.

| No | Eylem Adı | Sınıf | G Sınırı | Davranış / Özel Kural |
|---:|---|---|---:|---|
| 0 | `hold` | `Hold` | `4g` | Giriş yönünü korur |
| 1 | `pure pursuit` | `Pursuit("pure")` | `4g` | Burnu doğrudan düşmana çevirir |
| 2 | `crank sol` | `Crank(LEFT)` | `2g` | Düşmanı radar gimbal sınırında (`57°`) tutarak füzeyi datalink'le destekler |
| 3 | `crank sağ` | `Crank(RIGHT)` | `2g` | Aynısı, sağa |
| 4 | `notch sol` | `Notch(LEFT)` | `4g` | Ana tehdide (gelen füze, yoksa düşman) dik (`90°`) uçar |
| 5 | `notch sağ` | `Notch(RIGHT)` | `4g` | Aynısı, sağa |
| 6 | `drag` | `Drag` | `4g` | Ana tehdide sırt döner |
| 7 | `out` | `Out` | `4g` | Düşmana kuyruk döner, `3300 ft` alçalır (taban `10.000 ft`) |
| 8 | `dön sol` | `Turn(LEFT)` | `3g` | Düşmandan bağımsız sürekli sola dönüş |
| 9 | `dön sağ` | `Turn(RIGHT)` | `3g` | Düşmandan bağımsız sürekli sağa dönüş |

### 2.2 Ateş Çıktısı (`0 = atma`, `1 = at`)

- **Tetik Maskesi (`MaskedActorCriticPolicy`):** Gözlemdeki `CAN_FIRE_INDEX` (`12`) `0` ise `1 (at)` seçeneği ağ seviyesinde maskelenir. Tetik yalnızca şu 4 şart birlikte sağlanınca açılır:
  1. Rafta hazır füze var
  2. Düşman WEZ içinde (`in_wez`)
  3. Düşman radar gimbal sınırında (`|ATA| ≤ 60°`)
  4. Salvo bekleme süresi dolmuş (`fire_cooldown_s = 10.0 s`)
- **Ardışık Onay (`fire_confirm_steps: 2`):** Füzenin ateşlenmesi için ajanın **art arda 2 karar adımında** `at` demesi gerekir (tetik kilitlenirse sayaç sıfırlanır).
- **Sınav / Gerçek Kullanım:** Deterministik (`P(at) > %50` ise `at`); eğitimde PPO dağılımından örneklenir.

---

## 3. Ödül Havuzu (`common.yaml → reward`)

Toplam adım ödülü 12 kalemin toplamıdır (`gamma = 0.995`). Rapor grafiklerinde **6 grupta** toplanır: `sonuç`, `atış`, `pitbull`, `datalink`, `angajman`, `uçuş`.

**Hesaplar** (2 s adım, `gamma 0.995`, bölümün ortasından bakan ajan): `0.995^50 = 0.78`, `0.995^200 = 0.37`, 200 adımın indirimli toplamı `126.6`.
- Vurulmak (100 s sonra): `−2 × 0.78 = −1.56`. Süre dolana kadar kaçmak: `−0.017 × 126.6 − 1.8 × 0.37 ≈ −2.81` → kaçmak vurulmaktan açıkça kötü.
- Atmaya değen en düşük vuruş olasılığı: vuran atış `≈ +1.93`, ıskalayan `−0.17` (datalink koparsa `−0.42`) → `p* ≈ %8` (crank ile desteklenen), `≈ %18` (datalink'i koparılan).
- Datalink ödülünün suistimal sınırı: füze başına en çok `~20 adım × 0.005 = +0.10` (< atış cezası `0.15`); ödül için atılıp ıskalayan füze net `−0.09`.

### 3.1 Olay ve Bölüm Sonu Ödülleri

| Kalem | Rapor Grubu | Değer | Ne Zaman Tetiklenir |
|---|---|---:|---|
| `vurma` (`enemy_down`) | sonuç | **`+2.00`** | Kırmızı düştüğünde (bir kez) |
| `vurulma` (`hit`) | sonuç | **`-2.00`** | Mavi vurulduğunda (bir kez) |
| `vuramama` (`no_kill`) | sonuç | **`-1.80`** | Bölüm bittiğinde mavi sağ ama kırmızı düşmediyse |
| `ıska` (`miss`) | atış | **`-0.10`** | Kendi füzem ıskaladığında (yalnız kırmızı hâlâ hayattaysa) |
| `pitbull` (`pitbull`) | pitbull | **`+0.06`** | Kendi füzem aktif arayıcıya (pitbull) girdiğinde (füze başı 1 kez) |
| `datalink kopması` (`datalink_lost`) | datalink | **`-0.25`** | Kendi füzemin datalink'i pitbull'dan önce koptuğunda (füze başı 1 kez) |

### 3.2 Atış Anı Ödülleri (Sim atışı kabul ettiğinde, füze başına)

| Kalem | Rapor Grubu | Değer | Ne Zaman Tetiklenir |
|---|---|---:|---|
| `atış` (`launch`) | atış | **`-0.15`** | Her fırlatılan füze için |
| `atış açısı` (`aligned_launch`) | atış | **`+0.02`** | Atış anında `|ATA| ≤ 15°` ise |
| `atış açısı` (`misaligned_launch`) | atış | **`-0.05`** | Atış anında `|ATA| > 15°` ise |

### 3.3 Adım Başı Ödüller (Bölüm devam ederken, her 2 s adımda)

| Kalem | Rapor Grubu | Değer | Ne Zaman Tetiklenir |
|---|---|---:|---|
| `datalink` (`datalink`) | datalink | **`+0.005`** | Datalink'le güdülen her füzem için (füzeyi desteklemek) |
| `uzaklaşma` (`retreat`) | angajman | **`-0.015`** | Havada hiç füze yokken düşmandan uzağa uçuyorsam (`|ATA| > 90°`) |
| `pasif` (`idle_step`) | angajman | **`-0.002`** | Havada hiç füze yokken her adımda (savunmada 0) |
| `manevra değişimi` (`maneuver_switch`) | uçuş | **`-0.005`** | Bir önceki adıma göre farklı manevra seçildiğinde |

Kaldırılan kalemler: `düşman ıskası`, `yakın atış`, `radar` (yerine `uzaklaşma`), `art yakıcı` (ajan gazı seçmiyor; maliyet yakıtta), `MAR` (MAR içi en yüksek vuruş olasılığı bölgesi; risk vurulma cezasından öğrenilir).

---

## 4. Müfredat ve Sınav Özeti (`run.py`)

- **Paralel Ortamlar:** `n_envs: 14` (`n_steps: 512`, `batch_size: 256`, `lr: 0.0003`; keşif: 1–3. aşama `ent_coef: 0.004, fire_entropy_scale: 0.05`, 6–8. aşama `ent_coef: 0.008, fire_entropy_scale: 0.15`).
- **Doğrulama Sınavı:** 1–4. aşamalarda `12`, 6–8. aşamalarda `24` uçuş; hedef sınavı `24` uçuş (`7_normal_dusman_genel`, `EXAM_SEED = 1000`).
  Normal düşmanın profili sınavda uçuş sırasına göre dönüşümlü (çift sıra sabırlı): sınav iki profili eşit ölçer, `best_model` bu sınavla seçilir.
  Sınav ortamı en çok `n_envs` kadar; fazla uçuş partiler hâlinde koşar.
- **Bağımsız Nihai Test:** Her aşama sonunda `best_model.zip` ile `24` uçuş (`TEST_SEED = 5000`, model seçimine girmez).

| Sıra | Aşama | Maks. Adım | Kırmızı Füze | Kırmızı Profili / Amaç |
|---:|---|---:|---:|---|
| 1 | `1_atis` | 100k | 0 | Kovalar; mavinin füzesi gelince crank'le yana açılır → WEZ atış + crank ile destek (uzak atışta datalink'i koparılan füze ıskalar) |
| 2 | `3_savunma` | 100k | 1 | 25–55 NM hemen atar, crank sonrası `recommit` → savun + karşı atış |
| 3 | `4_bvr_temel` | 125k | 2–3 | Köprü: `0.50–0.75 Rmax`, uyarıya dayalı geç savunma (MAW %80), `double_shot=False` → BVR ilk atış + crank |
| 4 | `6_normal_dusman` | 400k | 2–5 | Doktrinli `NormalPilot` (her atışta wez/dor/nez, `double_shot`, uyarıya dayalı savunma MAW %60, dinamik MAR) |
| 5 | `7_normal_dusman_genel` | 500k | 4 | 4v4 eşit, rastgele menzil/yön/irtifa/hız (hedef sınavı çıtası) |
| 6 | `8_self_play` | 300k | 4 | %70 geçmiş dondurulmuş modeller (`ModelPilot`) + %30 `NormalPilot v2` çapa |
