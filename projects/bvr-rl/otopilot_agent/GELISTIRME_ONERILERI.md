# RL Ajanı Mimari Analiz, Eleştiriler ve Geliştirme Yol Haritası

Temel hedef: **Ajanın insan eliyle yazılmış dar kuralları ezberlemesi yerine, BVR hava muharebesinin fiziksel ve taktik doğasını kendi kendine keşfetmesi.**

Bu belge; mevcut `otopilot_agent` ve `simulator` mimarisinin bu vizyon açısından güçlü yönlerini, ajanın öğrenme özgürlüğünü kısıtlayan noktaları, ateş kararı ("zar atmak yerine doğru anda atış") mimarilerini ve önerilen evrim adımlarını toplar.

---

## 1. Mevcut Altyapının Güçlü Temelleri

- **NASA AML Uçuş Kontrolcüsü (`simulator/flight_control/`):** `FlightCommand` (`heading_deg`, `altitude_m`, `throttle`, `g_limit`) girdisini alıp JSBSim F-16 FBW yüzeylerine düzgün ve fiziksel olarak tutarlı biçimde çeviriyor.
- **Hazır Sensör ve Radar Altyapısı (`simulator/sensors/`):** Radar görüş konisi, menzil denklemi, *look-down* Doppler/notch filtresi, iz hafızası (`tracked`, `age_s`) ve RWR simülatörde halihazırda mevcut ve birim testlerinden geçiyor.
- **Simetrik Dünya Görüntüsü (`bridge/picture.py` & `episode_runner.py`):** Hem mavi hem kırmızı uçak kendi `Picture` nesnesinden karar veriyor; bu yapı ileride doğrudan **Self-Play (Öz-Oyun)** kurmak için %95 hazır.

---

## 2. "Kendi Öğrensin" Vizyonunu Kısıtlayan 6 Mimari Nokta

### 2.1. Kalıp Manevralar İrtifa, Gaz ve G Yönetimini Ajanın Elinden Alıyor (`maneuvers.py`)
Mevcut 10 eylem (`hold`, `pure pursuit`, `crank sol/sağ`, `notch sol/sağ`, `drag`, `out`, `recommit sol/sağ`) C++ FSM için yazılmış sabit kalıplardır:
- **Tırmanma imkânı yok:** 10 manevranın 9'u irtifayı sabit tutar, yalnız `Out` `-3300 ft` indirir. Ajan 15.000 ft'te doğup karşısında 40.000 ft'te düşman gördüğünde tırmanamaz. Oysa BVR'ın en temel fiziksel taktiği atış öncesi yükselip hızlanarak füze menzilini uzatmak (*high-fast perch*), savunmada ise kalın havaya dalıp gelen füzenin sürüklemesini artırmaktır.
- **Gaz (Throttle) kilitli (`0.45`):** `Pure Pursuit`, `Crank`, `Notch`, `Hold` sabit `0.45` (art yakıcısız seyir) gaz kullanır. Ajan düz yaklaşırken "art yakıcı açıp Mach 1.4 ile füze atayım" diyemez; tam gaz açabildiği tek hücum manevrası `Recommit` olduğu için düz uçuşta bile `recommit sol ↔ sağ` seçerek gazı "hack"lemeye çalışır.
- **Sabit açılar (`0°`, `±57°`, `±90°`, `180°`):** Örtüşen manevralar (`pure pursuit` ile `±30°` içinde birebir aynı komutu üreten `RecommitPursuit`, ya da kafa kafaya benzer yön veren `drag` ve `out`) politika olasılığının bölünmesine ve 2 saniyede bir manevra titremesine yol açar.

**Öneri (Özgür AML Komut Uzayı):**
Hazır manevra isimleri yerine ajana doğrudan AML `FlightCommand` parametrelerini seçtirmek:
- `Bağıl Yön (Δψ)`: Düşmana veya birincil tehdide göre hedef açı (ör. ayrık dilimler ya da sürekli `[-180°, +180°]`)
- `Dikey Komut (Δh)`: Dalış / Düz / Tırmanış
- `Gaz`: Seyir (`0.45`) / Askeri güç (`0.50`) / Art yakıcı (`1.0`)
- `G Limiti`: Ekonomik dönüş (`3G`) / Standart (`6G`) / Azami savunma (`9G`)

Bu yapıda *Crank*, *Notch*, *Loft/Perch* ve *Dalışla Füze Kırma* davranışlarını ajan fizik kurallarından sıfırdan kendi keşfeder.

---

### 2.2. Atış Kurallarındaki Yapay Maskeler (`WEZ` ve `10 s` Cooldown)
- **`engagement.in_wez()` tetik maskesi (`pilots.py`):** `wez_max_nm` yalnız kendi irtifamıza bakan, aynı irtifadaki düz uçuş için çıkarılmış logaritmik bir yaklaşımdır. Mavi yüksekte, kırmızı alçaktayken gerçek fiziksel menzil daha uzun olsa bile maske tetiği kilitler.
- **`fire_cooldown_s: 10.0` (`common.yaml`):** Eskiden boşa atılan füzeler pitbull ödülüyle kâr bıraktığı için konmuş yapay bir salvo kilididir. Gerçek muharebede bazen 2 sn arayla çift atış (*shoot-shoot*), bazen 40 sn beklemek (*shoot-look-shoot*) gerekir.

**Öneri:**
Boşa giden füze zaten net zarar yazdığı sürece, ileri aşamalarda `in_wez` maskesini kaldırıp (veya sadece `1.3 × Rmax` gibi çok geniş bir tavan bırakıp) yalnız fiziksel şartı (`hazır füze var + hedef radarda izleniyor`) korumak ve cooldown'u gerçekçi ray ayrılma süresine (`2 s`) çekmek ajana tam salvo özgürlüğü verir.

---

### 2.3. Ödülde "Taktik Dikte Eden" Ara Kalemler (`reward.py` & `common.yaml`)
Ara ödüller (shaping) erken aşamalarda öğrenmeyi hızlandırır ama ileri aşamalarda üst düzey taktikleri engelleyebilir:
- **`datalink_lost: -0.25` diktesi:** Gerçek BVR'da bazen düşmanı erken savunmaya/pump'a zorlamak için bir baskı füzesi (*spoof/skate shot*) atıp, gelen düşman füzesinden kurtulmak adına **bilerek pitbull'dan önce datalink'i kırmak** hayat kurtaran bir taktiktir. Sabit `-0.25` ceza ajana *"ölsen bile datalink'i bırakma"* kuralını dikte eder.
- **`aligned_launch` (`≤ 15°`) / `close_launch`:** Yüksek yanal hızda bazen `20°` önleme (*lead*) açısıyla atmak `0°` atmaktan daha yüksek vuruş olasılığı verir.

**Öneri (Reward Shaping Annealing — Destek Tekerleklerini Sökmek):**
1–4. aşamalarda mevcut ara ödülleri koruyup, son aşamada (veya Self-Play aşamasında) ara ödülleri sıfırlayarak yalnız **4 saf gerçeği** bırakmak:
1. `Düşmanı düşürdüm (+2.0)`
2. `Ben düştüm (-2.0)`
3. `Süre/mühimmat bitti, düşman sağ (-1.0)`
4. `Harcanan her füze maliyeti (-0.12 .. -0.15)`

Böylece burun hizalama, etkili menzil seçimi ve "ne zaman datalink tutulur, ne zaman can kurtarmak için bırakılır" kararı doğrudan hayatta kalma ve vurma hedefinden kendiliğinden doğar.

---

### 2.4. `sensors: false` (Tanrı Gözü) Kısıtı
Senaryolarda `sensors: false` açık olduğu için ajan sırtını dönüp kaçarken bile arkasındaki düşmanın ve henüz aktif (pitbull) olmamış düşman füzesinin gerçek 3B konumunu ve hızını eksiksiz görür; *look-down* radar notch fiziği de devreye girmez.

**Öneri:**
Müfredatın sonuna `sensors: true` olan bir aşama eklemek. Gözleme `iz yaşı (age_s)` ve `RWR uyarıları` girdiğinde ajan *"arkamı döndüğümde iz bayatlıyor, resmi tazelemek için ne zaman dönüp radarımla bakmalıyım?"* bilgisini dahi kendi öğrenir.

---

### 2.5. Hafızasız Ağ (`MLP [128, 128]`)
Düz MLP yalnız o anki tek kareyi görür; düşmanın son 20 saniyede agresif baskı mı yaptığını, *pump* mı yaptığını veya kendi başlattığı çok adımlı bir manevra planını hatırlayamaz.

**Öneri:**
Gözleme son 3–4 karar adımının temel kinematik geçmişini eklemek (*Frame Stacking*) veya `sb3-contrib` üzerindeki **`RecurrentPPO` (LSTM)** politikasına geçmek.

---

### 2.6. Tek Kurallı Rakip Ailesi (`NormalPilot`) → Self-Play İhtiyacı
Kırmızı ne kadar rastgeleleştirilirse rastgeleleştirilsin, yalnız `NormalPilot` ailesine karşı eğitilen ajan "genel BVR" değil, "`NormalPilot`'un kurallarını istismar etme" öğrenir (ör. tek füzeli aşamalarda ilk füzeyi bekleyip `0.15 Rmax` dibine yürüme ezberi).

**Öneri (League Self-Play):**
Müfredat (1–7. aşama) bittikten sonra **8. aşama** olarak kırmızının %30 olasılıkla `NormalPilot`, %70 olasılıkla **mavinin geçmiş en iyi checkpoint'lerinden biri** olduğu öz-oyun döngüsü kurmak.

---

## 3. "Zar Atmak Yerine Doğru Anda Ateş" İçin Mimari Seçenekler

Mevcut ikili `Bernoulli(p)` ateş kafası eğitimde her 2 saniyede bir zar attığı için, ağ düşük adım başı olasılıklarla (`P(at) ≈ %15–30`) bile 20 saniyelik pencerede yüksek kümülatif ateş üretir; ancak deterministik sınavda (`P(at) > %50`) eşiğe takılıp hiç ateş etmeyebilir veya rastgele anlarda tetik çekebilir.

Bunu "doğru anda deterministik karar" yapısına taşımak için 3 ana yaklaşım:

### Yaklaşım A — Öğrenilmiş Dinamik DLZ / $P_k$ Bilgisayarı (`PkNet`) + Taktik RL
Gerçek F-16/F-35 atış kontrol bilgisayarı (DLZ) mantığı:
1. **Çevrimdışı Veri Üretimi (`pk_tarama.py`):** Koordinattan bağımsız 8 girdiyle `(benim_irtifa, benim_Mach, düşman_irtifa, düşman_Mach, menzil_NM, |ATA|, |TA|, irtifa_açısı)` hafif 3-DOF `Missile` simülasyonları koşturulur (1 düz uçan hedef + 8 farklı `Notch/Drag` savunma tepkisi).
2. **Küçük Fizik Ağı (`PkNet`, `8 → 64 → 64 → 3`, ~20 KB):**
   - `Pk_düz`: Düşman manevra yapmazsa vuruş olasılığı (gerçek 3B `Rmax1` / baskı sınırı).
   - `Pk_savunan`: Düşman savunma yaparsa beklenen vuruş olasılığı (gerçek 3B `NEZ / Rtr`).
   - `t_pitbull`: Pitbull'a kadar gereken tahmini datalink destek süresi (ajan bunu kendisine gelen tehdidin kalan süresiyle kıyaslar).
3. **`1.0` Çıkmama ve Tavan Farkı Yönetimi:**
   - Gözleme anlık değerlerin yanında eğim (**`dPk/dt`**) verilir (yaklaşırken pozitif, düşman *pump*'a döndüğü an sıfır/negatif → fırsat penceresinin tepe noktasını gösterir).
   - Ajan sabit `1.0` beklemez; ateş kafası **kademeli doktrin eşiği** seçer: `[0: Silah Tut, 1: Baskı (Pk_düz ≥ 0.65), 2: Fırsat (Pk_savunan ≥ 0.35), 3: Kesin/NEZ (Pk_savunan ≥ 0.70)]`. Koşul ve burun açısı sağlandığı **ilk 1/12 sn tick'te** tetik %100 deterministik düşer.

### Yaklaşım B — `PkNet` Olmadan Parametrik Menzil Doktrini
Yeni bir ağ eğitmeden aynı deterministik tetik yapısını mevcut `Rmax` oranıyla kurmak:
- Ateş kafası `[0: Silah Tut, 1: Baskı (0.75 Rmax), 2: Dengeli (0.55 Rmax), 3: NEZ (0.35 Rmax)]` seçer; uçak menzil ve açı şartını sağladığı ilk fizik adımında zar atmadan ateşler.

### Yaklaşım C — Optimal Stopping ($Q_{\text{at}}$ vs $Q_{\text{bekle}}$ Değer Farkı)
Ateş kararını stokastik politika gradyanından çıkarıp değer farkına bağlamak:
- *"Şimdi atarsam beklenen toplam getirim $Q(s, \text{at})$, 2 sn daha bekleyip yaklaşırsam beklenen getirim $Q(s, \text{bekle})$'yi geçtiği ilk anda ateşle."*

---

## 4. Simülatör Tarafında Bekleyen Fizik Notu (`Mach 0.6` Bitişi)

- **Mevcut durum:** `missile.py` içinde motoru bitmiş füze `Mach < 0.6` (`min_guide_mach`) olduğu anda mesafeye bakmaksızın `lost` sayılıyor (65 m tapa yarıçapı içindeyse `hit` koruması eklendi).
- **İleride iyileştirme:** Füze `Mach < 0.6`'ya düştüğünde güdümü zaten kesiliyor. Eğer hedeften uzaklaşıyorsa (`closing_speed ≤ 0`) veya hedefe uzaksa (`> 500 m`) hemen `lost` bitirmek RL hızı için doğrudur; ancak **hedefin dibindeyse ve hâlâ yaklaşıyorsa (`≤ 500 m` ve `closing_speed > 0`)** balistik olarak 1–2 sn daha uçmasına izin vermek, ajanın "son anda Mach 0.6'ya düşürüp sihirli şekilde kurtulma" sınırını istismar etmesini tamamen önler.

---

## 5. Önerilen Evrim Sırası

1. **Faz 1 (Mevcut):** 7 aşamalı müfredat + düzeltilmiş ödül/entropi/tapa ile sağlam temel politikanın alınması.
2. **Faz 2 (`PkNet` + Deterministik Tetik):** Rastgele Bernoulli ateşinin `PkNet` destekli deterministik eşik/doktrin yapısına geçirilmesi (aynı `PkNet` C++ `projects/otopilot-cpp` tarafına da aktarılabilir).
3. **Faz 3 (Saf Ödül + Self-Play):** Ara ödüllerin kapatılıp ajanın kendi geçmiş kopyalarıyla dövüştüğü 8. aşamanın açılması.
4. **Faz 4 (Özgür AML Kontrolü + `sensors: true` + LSTM):** Hazır 10 kalıp manevradan çıkıp 3B yön/irtifa/gaz/G kontrolü, gerçek radar/RWR belirsizliği ve zamansal hafızayla tam otonom BVR pilotuna geçiş.
