# Durum değerlendirmesi ve senaryo hesapları — taslak

Durum: **fikir taslağı, kodlanmadı** (2026-11-30). Commit, Reassess_Mid ve Trade kararlarının ortak altyapısı olarak düşünüldü.

---

## 1. Neden

Bugünkü kararlar tek tek eşiklere bakıyor (TR'ye girdim mi, füzem pitbull mu) ve hesapların bir kısmı **o anki heading'e** bağlı:

- **Kendi heading'im bir seçim, veri değil.** Anlık kapanmamla hesap yaparsam kendi manevram kendi kararımı değiştirir (crank'e dönerim → kapanma düşer → karar döner). Trade'deki pursuit ↔ crank gidip gelme riski buradan.
- **Düşmanın heading'i niyet işareti ama anlık.** Crank'e dönerken bir an beam'e geçmesi "kaçıyor" demek değildir.
- **Kapanma gürültülü.** Her dönüşte yüzlerce knot oynar; eşiğe yakın kararlar gidip gelir.

Hedef: karar, anlık geometriye değil **angajmanın durumuna** ve **sabit manevra senaryolarına** baksın.

---

## 2. Genel yapı

```
 World::update
   ├─ Katman 1: Durum değerlendirmesi   (yavaş değişen, bantlı özet)
   └─ Katman 2: Senaryo hesapları       (sabit manevralarla "ben X, o Y yaparsa")
                     │
 Karar fonksiyonları (her state kendi kararını verir, birbirini çağırmaz; ortak olan yalnız picture)
   1. Kapılar        → yasak seçenekleri ele
   2. Paylar         → kalan seçenek × düşman cevabı için fiziksel paylar
   3. Sıralı seçim   → güvenlik > isabet > süre
```

Sonuç deterministiktir: aynı girdi her zaman aynı kararı verir. Ama karar elle yazılmış uzun bir kural ağacı değil, bir değerlendirmedir.

---

## 3. Katman 1 — Durum değerlendirmesi

Her adımda hesaplanır, yavaş değişir. Kararlar ham sayılar yerine buna bakar.

### 3.1 Menzil merdiveni (iki taraf için)

| Basamak | Ben → düşman | Düşman → ben | Bugün var mı | Kanonik geometri |
|---|---|---|---|---|
| WEZ (R_max) | `in_wez(own, enemy)` | `me_in_enemy_wez` | var | — |
| NEZ / Rne (kaçamaz) | `in_nez(own, enemy)` | `picture.nez_nm` | var | hedef şimdi out yapar |
| TR | `tr_nm` | — | yalnız benim için | ben crank'le desteklerim |
| DOR | `picture.dor_nm` | — | yalnız benim için | — |
| MAR | `picture.mar_nm` | — | yalnız benim için | — |

- Düşmanın basamakları, onun profili ve füze tablosuyla **aynı fonksiyonlardan** çıkar (onu kendi yerine koyarak).
- Çıktı bir **menzil bandı**. Örnekler:
  - ikimizin de WEZ'i dışında
  - ben onun WEZ'indeyim, o benimkinde değil (kötü)
  - o benim NEZ'imde, ben onun WEZ'inde değilim (çok iyi)
  - TR'mi geçtim

### 3.2 Düşmanın niyeti

- Aspect bandı (`Aspect`: Hot / Flank / Beam / Cold) **ve o bantta kaç saniyedir kaldığı**.
- "Cold'a döndü" demek için süreklilik aranır. Süreklilik eşiği **kaynaksız** olacak, işaretlenmeli.

### 3.3 Silah durumu

- Kalan füzelerim; havadaki füzelerim ve her birinin durumu: destekleniyor / pitbull / yetişemiyor / vurdu (`MissileOutcome::Hit`).
- Bana gelen füzeler ve durumları (`picture.threats`, `picture.threat`).
- Düşmanın kalan füze sayısı: gerçekte bilinmez. Simde biliniyorsa kullanılıp kullanılmayacağı **açık soru**.

### 3.4 Enerji

- Hız ve irtifa farkı. Yüksek/hızlı olanın füzesi daha uzağa gider, kaçışı kolaydır.
- Uçuş tablosu yalnız 10 km irtifa için. Şimdilik **sayısal etkisi hesaplanamaz**, yalnız "üstünlük var/yok" bilgisi tutulur.

### 3.5 Özet: taktik konum ve inisiyatif

| Konum | Ne demek |
|---|---|
| Saldırıda | Füzem havada ve yetişiyor, ya da düşmanı onun beni alabileceğinden önce alabiliyorum |
| Denge | İkimiz de birbirimizin WEZ'i dışındayız, atışma payı belirsiz |
| Savunmada | Onun füzesi geliyor, ya da ben atamadan o atabilir |

İnisiyatif: ilk atışı kim yaptı ya da kim yapabilir.

---

## 4. Katman 2 — Senaryo hesapları

"Ben şunu yaparsam, o bunu yaparsa" hesapları hep **sabit manevralarla** yapılır. O anki heading yalnız **dönüş süresi** olarak girer.

### 4.1 Kanonik manevralar

| Manevra | Kapanma payı | Bugün |
|---|---|---|
| Hot / pursuit | TAS | — |
| Crank | TAS·cos(crank ATA) | `crank_own_closure_kt` |
| Beam / notch | ≈ 0 | — |
| Out / cold | −TAS, önce out dönüşü | `out_plan` (dönüş süresi, kaçış hızı, yaklaşma) |

Düşmanın cevapları için aynı tablo, onun hızıyla.

**Dönüş maliyeti:** Örnek: crank'e dönmem 4 s sürecek. Hesap "4 s dönüş, sonra crank kapanması" diye ilerler. Şu anki pursuit kapanmamla hesap yapılmaz. Böylece crank'e döndüğüm an TR değişmez.

### 4.2 Bugün senaryo olan ve anlık olan hesaplar

| Hesap | Durum |
|---|---|
| TR, MSR (`tr_nm`, `msr_nm`) | Senaryo: ben crank. **Ama düşman payı anlık** (`enemy_closure_kt`) |
| `crank_closure_kt` | Benim payım senaryo, **düşman payı anlık** |
| `TradePicture` alanları | Senaryo (ben crank / ikimiz crank) |
| `latest_break_time_left_s` | Senaryo: crank → out dönüşü → kaçış |
| `missile.target.pitbull_time_left_s`, `catch_margin_nm` | **Anlık**: füzenin bugünkü kapanması |
| NEZ, MAR, DOR | Out dönüşü o anki ATA'dan. Bu doğru kullanım: dönüş maliyeti |
| `enemy_aspect` | Bantlı, **süreklilik yok** |

Kanonik hale getirilecekler: düşman payı (hot / crank / cold senaryoları), aspect sürekliliği.

---

## 5. Karar yöntemi: kapılar + paylar + sıralı seçim

Saf kural ağacı ve saf puanlama yerine ikisinin arası.

- **Kural ağacı** bu kadar parametreyle patlar; gözden kaçan kombinasyonlar varsayılana düşer.
- **Ağırlıklı puanlama** kaynaksız katsayı ister ("risk × 0.4 + isabet × 0.6"), farklı birimleri toplar.

### 5.1 Kapılar (sert kurallar)

Fizik ya da doktrin gereği yasak seçenekleri eler. Az sayıda ve net:

- MAR ihlali → yalnız Abort.
- Kaçış anı geçti / tehdit pitbull → yalnız kaç.
- Atacak füzem yok → atış seçenekleri elenir.
- WEZ dışında → atış elenir.
- TR içinde → atış elenir. (Bugünkü TR + ofset kuralı burada kapı olarak kalır.)

### 5.2 Paylar (fiziksel birimle)

Kalan her seçenek × düşman cevabı için senaryo hesabı şu payları üretir:

| Pay | Birim | Anlamı |
|---|---|---|
| Güvenlik payı | s | kaçmam gereken son an − füzemin pitbull anı. Artıysa atışmayı ben kazanıyorum |
| Yetişme payı | NM | düşman kaçsa bile füzem yetişiyor mu. İsabet şansı ölçümü olmadığı için onun yerine |
| Süre | s | sonuca ne kadar sürede varıyorum |

Tehdit yokken "kaçmam gereken son an" düşmanın **tahmini** atışından ya da DOR'dan gelir.

### 5.3 Sıralı seçim (katsayı yok)

1. Düşmanın **en kötü cevabında** güvenlik payı ≥ 0 olan seçenekler kalır (maximin).
2. Onların içinden yetişme payı en büyük olan seçilir.
3. Eşitlikte süresi kısa olan seçilir.

Öncelik sırası (güvenlik > isabet > süre) bir **politika**. Görev konsepti gelince sıra ya da eşikler göreve göre değişebilir (örn. agresif görevde güvenlik payı ≥ −2 s kabul).

### 5.4 Stabilite

- **Histerezis:** seçim ancak yeni seçeneğin payı belirgin şekilde iyiyse değişir. Eşik kaynaksız olacak.
- Düşmanın niyetinde süreklilik (3.2).
- Senaryo hesaplarında kanonik geometri (4).

### 5.5 Sebep metni

Arayüzde karar ve dayanağı görünür. Örnek: `TRADE: CRANK — en kötü cevapta (düşman crank) pay +6 s, yetişme +1.2 NM`

---

## 6. State'lere uygulanışı

| State | Seçenekler | Düşman cevapları | "Kaçmam gereken an" kaynağı |
|---|---|---|---|
| Commit | şimdi at / pursuit ile yaklaş / crank ile yaklaş / bekle / açıl | hot gelir / kendi noktasında atar / crank / cold | düşmanın tahmini atışı, yoksa DOR |
| Reassess_Mid | tekrar at / izle (füzem pitbull'sa) / Out ile yeniden kur / kovala / bırak | aynı | aynı |
| Trade | at / pursuit / crank / kaç | hot / crank / kaç | havadaki gerçek tehdit (`latest_break_time_left_s`) |
| Support_w_Threat | desteğe devam / kaç | crank / kaç | havadaki gerçek tehdit |

- **Trade de bu yapıyı kullanır.** Bugünkü `trade_decision` zaten bu yapının elle yazılmış hali: kapılar (tehdit pitbull, kaçış anı) + iki senaryo (ben crank, ikimiz crank). `TradePicture` senaryo katmanının bir parçası olur.
- Kararlar yine birbirinden bağımsız kalır. Ortak olan yalnız picture'daki durum ve senaryo sonuçları.

Commit örneği:

1. Durum: denge, ikimiz de WEZ dışında, düşman 6 s'dir hot.
2. Kapı: WEZ dışında → "şimdi at" elenir.
3. Kalanlar: pursuit / crank / bekle; her biri düşmanın hot / atar / cold cevabıyla hesaplanır.
4. Seçim: en kötü cevapta pursuit −3 s, crank +2 s → crank. Sebep satırında bu görünür.

---

## 7. Kaynak durumu

| Değer | Durum |
|---|---|
| Uçuş tablosu (AIM-120C, 10 km) | Kaynaklı: `olcumler/faz4_olcum/hiz_zaman.csv` |
| R_cold tablosu (NEZ'in dayanağı) | Profilde (`AIM120C_R_COLD`). NEZ bugün uçuş tablosunu değil bunu kullanıyor: **tutarlılık bakılacak** |
| Out planı (dönüş süresi, kaçış hızı) | Profil + hesap |
| Crank gimbal payı 3° | Kaynaksız, geçici |
| Aspect süreklilik eşiği | Kaynaksız, yeni |
| Histerezis eşiği | Kaynaksız, yeni |
| Düşmanın atış noktası | **Varsayım** (bizim doktrin: TR; temkinli: WEZ'e girer girmez) |
| İsabet şansı (Pk) | Ölçüm yok; yetişme payı vekil |
| İrtifa etkisi | Tablo tek irtifalı; alçakta iyimser |

---

## 8. Açık sorular

1. Düşmanın atış noktası varsayımı: TR mi, WEZ girişi mi?
2. Düşmanın kalan füze sayısı simden kullanılsın mı?
3. Vurulan düşman simde kayboluyor mu, uçmaya devam mı ediyor? ("Vurdu → Abort" buna bağlı.)
4. Füzem pitbull olunca izlerken hangi manevra: crank mi, hold mu?
5. Senaryo hesapları her adımda mı, birkaç adımda bir mi? (Maliyet: seçenek × cevap × tablo döngüsü.)
6. Bu yapı `calculations/` altına girecek. Yeni dosya mı (örn. `calculations/situation`), `trade` genişletilerek mi?

---

## 9. Önerilen sıra

1. Bu notun netleşmesi (açık sorular).
2. Kanonik senaryo hesapları: mevcut `trade::` fonksiyonlarından türetilir, düşman payı kanonik olur. Trade de onları kullanır.
3. Durum değerlendirmesi: menzil merdiveni (iki taraf), aspect sürekliliği, taktik konum.
4. Reassess_Mid bu yapıyla (seçenek sayısı az, eksikliği en çok hissedilen yer).
5. Commit.
6. Trade'in kurallarını aynı kapı + pay + seçim düzenine taşımak; histerezis.
