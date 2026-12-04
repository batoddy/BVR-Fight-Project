# FSM davranış sınaması — 2026-12-02

Blue hep yeni FSM (`main.exe`, 2 Aralık 13:06 derlemesinin kopyası). 12 uçuş: 1 FSM–FSM referansı, 9 programlı rakip, 2 elle uçuş. Kayıtlar `recordings/` altında. Başlangıç her uçuşta aynı: 72 NM, 10 000 m, burun buruna, iki tarafta 6 füze. `sensors: false`.

## Sonuç tablosu

| Kayıt | Red ne yaptı | Vurulan | Blue / red atış | Blue nasıl bitirdi |
|---|---|---|---|---|
| `sinama_01_fsm_fsm` | aynı FSM | yok | 3 / 4 | sürüyordu |
| `sinama_02_duz_ucan_hedef` | dümdüz, atış yok | red (195 s) | 1 / 0 | 177 s `ABORT`: MAR ihlali |
| `sinama_03_uzak_atis` | 42 NM'den atış, crank | yok | 2 / 6 | sürüyordu |
| `sinama_04_at_ve_kac` | TR'de at, desteksiz out | yok | 3 / 3 | sürüyordu |
| `sinama_05_silahsiz_baski` | hiç atmadan üstüne | red (195 s) | 1 / 0 | 177 s `ABORT`: MAR ihlali |
| `sinama_06_yakin_atis` | notch, 20 NM altında atacaktı | red (211 s) | 1 / 0 | 177 s `ABORT`: MAR ihlali |
| `sinama_07_beam` | 34 NM'den sonra hep beam | red (250 s) | 6 / 0 | 388 s `ABORT`: düşman vuruldu |
| `sinama_08_fuze_bitirme` | WEZ kenarı, atış gelince out | yok | 5 / 0 | sürüyordu |
| `sinama_09_salvo` | 3'lü atışlar | yok | 3 / 6 | 451 s `ABORT`: MAR ihlali |
| `sinama_10_bag_kopar` | 2 füze, hemen beam | yok | 6 / 2 | sürüyordu |
| `elle_01_opus` | elle, duraklatarak | yok | 4 / 6 | sürüyordu |
| `elle_02_kesintisiz_1x` | elle, 1×, duraklatmadan | yok | 6 / 4 | 556 s `ABORT`: atacak füzem kalmadı |

**Genel:** Blue 12 uçuşta hiç vurulmadı; 31 red füzesinin hiçbiri isabet etmedi (3 tanesi kayıt bittiğinde hâlâ havadaydı; en yakını `sinama_03` füze 0: 1,04 NM). Savunma tarafı güçlü. Eksikler hücum, angajmanı sürdürme ve cold düşman tarafında. Vurduğu dört rakibin hiçbiri ateş etmedi.

## Bulgular (önem sırasıyla)

### 1. Cold düşmanda döngü: karar yok, HOLD ile uçuyor
`REASSESS_MID_ENGAGEMENT → REASSESS_ENEMY_COLD → REASSESS_MID_ENGAGEMENT` her tick tekrar ediyor. Toplam süre: `sinama_08` 321 s, `elle_02` 62 s, `sinama_04` 55 s, `sinama_01` 16 s. Dört kayıtta da döngü boyunca manevra hep `HOLD`.
- Sebep: `step_reassess_enemy_cold` içinde `EnemyColdAction::Chase` seçilince `ReassessMidEngagement`'a gidiliyor, kayda ise `-> CHASE` yazılıyor. Düşman hâlâ cold olduğu için geri dönüyor.
- Sonucu: düşman kaçarken ne kovalıyor ne açılıyor. Düşman dönünce aynı yerden tekrar ateş ediyor (bulgu 2).

### 2. Füzesi kolayca bitiriliyor
`sinama_08`: red hiç atmadı, yalnız 31 NM'ye girip çıktı; blue 600 saniyede 5 füze harcadı, en yakın geçiş 7,1 NM (beşincisi hâlâ uçuyordu). `elle_02`: aynı oyunla 6 füzenin 6'sı boşa gitti, sonra sahadan çıktı.
- Blue her seferinde TR + 1 NM'ye girer girmez atıyor. Önceki füzelerin boşa gittiğini, kalan füze sayısını ve düşmanın az önce kaçtığını hesaba katmıyor.

### 3. Çift atış çoğu zaman çıkmadan MAR ihlaline dönüşüyor
`sinama_02`, `05`, `06`, `09`: `çift atış: … ikinciyi atıyorum` kararından 4,5–5 s sonra `ABORT (MAR ihlali)`.
- `sinama_05`: dönüşte MAR 20,5'ten 22,0 NM'ye büyüyor. `ABORT` anında ATA 16,4°, atış sınırı 15°. Yani 1,4° kala vazgeçiyor.
- Yavaş kapanan hedefte (`07`, `10`) çıkıyor, ama hemen ardından DOR sebebiyle out yapıp desteği bırakıyor; füze ataletle gidiyor.
- Önerilecek soru: ikinci atış kararı verilirken dönüş süresi ve dönüş sonundaki MAR hesaba katılmalı mı?

### 4. ABORT kalıcı ve erken
`sinama_02/05/06`: 5 füzesi varken angajmanı 177. saniyede kalıcı bırakıyor. Havadaki tek füzesi ıskalasaydı geri dönmeyecekti. `sinama_09`'da 3 füzesi vardı, rakibin hiç füzesi kalmamıştı.

### 5. Vurulmuş düşmana ateş etmeye devam ediyor
`sinama_07`: red 250. saniyede vuruldu; blue 282, 316 ve 349. saniyelerde 3 füze daha attı. Vurulma kontrolü yalnız `next_after_my_missile` ve `next_after_defence`'te var; `fire_timing` ve `recommit_or_leave`'de yok.

### 6. Güdümü kopmuş füzeyi tehdit saymıyor
Veri bağı kopan füze ataletle geliyor, blue onu yok sayıyor; pitbull olunca (10 NM) bir anda fark ediyor.
- `elle_01`, 466,9 s: üstüne iki füze gelirken `COMMIT`'e geçip burnunu çevirdi; 478 s'de kaçtı. Füzeler 1,35 ve 1,39 NM'ye kadar geldi, yani ıska payı azdı.
- `elle_01`, 643 s: kaçarken bağ kopunca "tehdit kalmadı" dedi, 658,6 s'de pitbull olunca yeniden kaçtı.

### 7. Savunma girişinde gidip gelme
`sinama_10`, 301,7–303,6 s: `COLD_DEFEND ↔ REASSESS_AFTER_DEFENCE` iki kez. İlk "tehdit kalmadı" (301,83 s) füze hâlâ veri bağındayken geldi. Koda göre giriş "hot dönersem yetişir mi", çıkış "crank'te yetişir mi" payına bakıyor; uyuşmazlığın bundan geldiğini düşünüyorum, ayrıca ölçmedim. İkinci çıkış (303,58 s) bağın koptuğu ana denk geliyor (bulgu 6).

### 8. Kayıt metni yanlış
- `REASSESS_AFTER_DEFENCE -> REASSESS_MID_ENGAGEMENT` yazıyor, gidilen durum `RECOMMIT`.
- `REASSESS_ENEMY_COLD -> CHASE` yazıyor, gidilen durum `REASSESS_MID_ENGAGEMENT`.

Karar günlüğünü okurken yanıltıyor.

## Uçuş yorumlarım (red'in gözünden)

- **Elle 01:** Uzaktan (26–33 NM) attığım her füzeden rahat kaçtı. Vurmaya en çok yaklaştığım an, 21,7 NM'de attığım çift füzeydi. Sert dönüşlerde hızım M0,54'e düştü; blue bunu bilerek sömürmüyor.
- **Elle 02:** Beam ve kısa out ile blue'yu ateş etmeye kışkırtmak kolaydı. Füzesi bitince maç bitti, çünkü `ABORT` ile M1'in üstünde uzaklaştı. Kazanmadım, ama blue da kazanamadı.
- Blue'nun güçlü yanı, pitbull anında tereddütsüz kaçması ve enerjisini geri toplayıp dönmesi.

## Sınırlar

- Elle uçuşlarda blue'nun FSM kodunu daha önce okumuştum; tarafsız rakip değildim. `elle_02`'deki çift füzede veri bağını kendim bıraktım (bulgu 6'dan yararlandım).
- `sinama_06`'da red ateş edemeden vuruldu, `sinama_10`'da botun 2. atışı planladığım menzilde değildi (31,5 NM). Bu ikisi amaçladığım şeyi tam sınamadı.
- Her davranış bir kez uçtu. Programlı rakipler gerçek zamana bağlı emir gönderdiği için aynı uçuş tekrarında saniyeler birkaç ondalık kayabilir.
- Yalnız tek irtifa ve tek başlangıç geometrisi denendi.

## Birlikte karar verilecekler

1. Cold düşman: kovala, bırak ya da açıl? (bulgu 1)
2. Atış disiplini: kalan füze ve önceki ıska kararı etkilesin mi? (bulgu 2)
3. Çift atış koşuluna dönüş payı eklensin mi? (bulgu 3)
4. `ABORT` kalıcı kalsın mı, MAR ihlali önce `OUT` mu olsun? (bulgu 4)
5. Ataletle gelen füze tehdit sayılsın mı? (bulgu 6)

---

# 2. tur — cold ve crank düzeltmesinden sonra (2 Aralık 15:32)

Aynı 10 deneme, aynı botlar, yeni kod. Kayıtlar: `sinama2_01_…` – `sinama2_10_…`. `otopilot_fsm.cpp` `main.exe`'den yeni olduğu için testler, kaynakların ayrı klasörde derlenmiş kopyasıyla uçtu. 1. turda 06–10 sırayla, 2. turda beşer beşer paralel uçtu; botlar gerçek zamanlı olduğu için ufak zaman kaymaları olabilir.

| Deneme | Ölçüm | 1. tur | 2. tur |
|---|---|---|---|
| `01_fsm_fsm` | cold döngüsü / karar değişimi | 16 s / 238 | 0 s / 34 |
| `04_at_ve_kac` | cold döngüsü / karar değişimi | 55 s / 704 | 0 s / 47 |
| `08_fuze_bitirme` | cold döngüsü / karar değişimi | 321 s / 3875 | 0 s / 37 |
| `08_fuze_bitirme` | en küçük menzil | 27,8 NM | 21,2 NM |
| `08_fuze_bitirme` | blue atışı / en yakın geçiş | 5 / 7,11 NM | 6 / 0,34 NM |
| `03_uzak_atis` | en uzun kesintisiz crank | 110 s | 75 s |
| `03_uzak_atis` | blue atışı | 2 | 4 |
| `02`, `05`, `06` | sonuç | 177 s MAR `ABORT` | aynı |
| `07_beam` | ölü düşmana atış | 3 | 3 |
| `09_salvo` | sonuç | 451 s MAR `ABORT` | 452 s MAR `ABORT` |
| `10_bag_kopar` | blue / red atışı | 6 / 2 | 5 / 3 |

## Düzelenler
- **Cold döngüsü (bulgu 1) kapandı.** Düşman cold olunca `REASSESS_MID_ENGAGEMENT -> COMMIT (düşman cold: baskı için yaklaşıyorum)`.
- **Uzun crank:** `03`'te 175. saniyede crank'te kalmak yerine atış için burun çeviriyor.
- **Kayıt metni (bulgu 8):** `REASSESS_AFTER_DEFENCE -> RECOMMIT` artık doğru yazıyor.

## Yeni görülenler
1. **Ateş edip bir tick sonra kaçıyor** (`03`, 180,00 s): `TRADE -> FIRE & SUPPORT_W_THREAT (istediğim menzildeyim: ateş)`, 180,08 s'de `-> COLD_DEFEND (füzem vaktinde pitbull olmuyor: kaç)`. Füze 37 s ataletle uçtu, 2,66 NM'den yakına gelmedi. Atış kararı ile destek kararı aynı soruya farklı cevap veriyor.
2. **Füzenin üstüne 37 s uçuyor** (`03`, 239–276 s): `COMMIT` ile pure pursuit; füze 12,3 NM'den 1,5 NM'ye geldi, savunma ancak 1,5 NM'de pitbull olunca başladı. Füze M0,8'e düştüğü için kurtuldu. Bulgu 6'nın (ataletle gelen füze) en net örneği.
3. **Baskıda da füze israfı sürüyor** (`08`): son dört atışta 2–8 s sonra `SUPPORT -> OUT (füzem DOR'dan önce pitbull olamıyor)`. Atış anında bilinebilecek bir şey, atıştan hemen sonra fark ediliyor. 6 füzesi 575. saniyede bitti ve `ABORT`.
4. **İlk atan üstün geliyor** (`01`, 446 s): blue 25,6 NM'de attı. Aynı FSM'i uçuran red bir sonraki tick'te `TRADE -> COLD_DEFEND (savunamıyorum: kaç)` dedi, karşı atış yapmadı. 536 s'de yine aynı karar.

## Değişmeyenler (bu turda dokunulmamış)
Çift atışta MAR ihlali (bulgu 3), kalıcı `ABORT` (4), ölü düşmana atış (5), ataletli füzeyi yok sayma (6).

---

# 3. tur — 19:07 derlemesi (2 Aralık 19:40)

Aynı 10 deneme, aynı botlar. Kayıtlar: `sinama3_01_…` – `sinama3_10_…`. `main.exe` kopyası, `seeker_field_deg: 135`. Beşer beşer paralel uçtu. Her deneme bir kez uçtu.

Toplam: blue 31 atış, 7 isabet (hepsi hiç atmayan ya da ilk isabetten önce atmamış rakiplere: `02`, `05`, `06`, `07`). Red 23 atış, 0 isabet.

## Bulgular
1. **`COLD_DEFEND` artık `OUT` değil `DRAG` uçuyor (gaz 1,0 → 0,5).** `04`, ilk kaçış: 30. saniyede M0,64 (2. tur M0,97). Füze 0 en yakın: 1,92 → 1,21 NM. `04`'ün diğer ikisi: 4,29 → 1,64 ve 4,45 → 2,50 NM. Füzeler M0,7–0,8'e düştüğü için yetişemedi.
2. **Bağı kopan füze hâlâ erken bırakılıyor.** "tehdit kalmadı / etkisiz" dedikten sonra aynı füzeden yeniden kaçış:

   | Kayıt | Bırakma | Yeniden kaçış |
   |---|---|---|
   | `01` | 453 s, 22,8 NM, M2,8 | 475 s, 9,4 NM |
   | `03` | 222 s, 10,4 NM, M1,7 | 224 s, 10,0 NM |
   | `04` | 161 / 345 / 528 s, 21–24 NM, M3,0–3,8 | 186 / 366 / 547 s, 9,2–9,5 NM |
   | `09` | 176 s, 14,6 NM, M2,8 | 185 s, 10,8 NM |
   | `10` | 278 s, 21,8 NM, M1,3 (motor yanıyor) | 310 s, 7,9 NM |

   Yedisinde de füze `inertial` kipteydi.
3. **`RECOMMIT` → `COMMIT` → hemen `OUT` döngüsü** (`02`, `05`: dörder kez). `02`, 212,7 s: R 21,9, MSR 19,1 iken dönüyor; 18,7 s'lik dönüş sonunda R 20,1, MSR 21,0. Menzil her turda kapanıyor (21,9 → 14,5 NM), sonunda `ABORT (MAR ihlali)`. Red bu sırada vurulmuştu ama bot üstüne gelmeyi sürdürüyordu.
4. **Vurulmuş düşmanla angajman sürüyor.** `06` 217 s ve `07` 364 s: ölü düşmana birer atış. `02` ve `05`: 250 s daha manevra.
5. **Atıştan hemen sonra vazgeçme.** `01`: 447,8 s ateş, 450,1 s "füzem vaktinde pitbull olmuyor: kaç". `10`: 488,5 s çift atış kararı, 491,3 s atmadan `OUT (MSR içindeyim)`.
6. **"Füzem düşmana yetişemiyor" yanlış çıktı** (`07`, 284,2 s): füze 1 M3,4 ile 22,7 NM'deydi; 343. saniyede vurdu. Bu karar ikinci bir füzeye (284 s) yol açtı.
7. **Füze israfı** (`08`): 4 füze ~30 NM'den, red her seferinde kaçtı; en yakın geçişler 12,2 / 12,0 / 12,2 / 9,1 NM. Atıştan 10–14 s sonra "yetişemiyor".

## Düzelenler
- 177. saniyedeki kalıcı MAR `ABORT`'u (`02`, `05`, `06`) yok: pitbull sonrası `OUT` yapıp dönüyor.
- `03`, 180 s: ateş edip bir tick sonra kaçma yok, 30 s destekliyor.
- `09`'da MAR `ABORT`'u yok. `07`'de 6 yerine 4 füze attı, ölü düşmana atış 3 → 1.

## Arayıcı (135°)
Pitbull sonrası kilit kaybı dokuz kayıtta 0. `07`'de 49 kez, yalnız 246,5–247,7 s arasında ve 0,2 NM'nin içinde (füze M0,8, hedefi 0,05 NM'den geçti).
