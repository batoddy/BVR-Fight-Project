# RL ajanı planı (2026-12-07)

Durum: uygulandı (2026-12-07). Karar sayıları ve süre sınırları ilk koşudan sonra ayarlanacak.

## 1. Hedef

**Son hedef:** mavi RL ajanı, gerçekçi uçan bir kırmızıya ("normal düşman") karşı 1v1 BVR angajmanını kararlı biçimde kazanır.

**Başarı ölçütü:** aynı sınavda kurallı bir karşılaştırma pilotundan daha yüksek başarı.

**Bu plandan sonra:**
- C++ FSM'e karşı uçmak;
- kendisine karşı uçmak (self-play);
- kırmızının da çok füzeli olması.

**Füze sayıları:** mavide 4, kırmızıda 1 (şimdilik).

## 2. Mimari

```
src/otopilot_agent/
  run.py                  koşu dosyası
  common.yaml             aşamalar arası sabit: ödül, gözlemi/eylemi belirleyenler, γ
  stages/
    1_atis/               her aşama aynı 4 dosya
      scenario.yaml       sim senaryosu: başlangıç konumları, mühimmat
      episode.yaml        örnekleme bantları, süre sınırı, sınav uçuşları, karışım
      train.yaml          karar sayısı, paralel ortam, PPO ayarları (γ hariç), sınav aralığı
      pilot.py            kırmızının pilotu
    2_atis_menzili/ ... 7_normal_dusman_genel/
  env/                    ortam, gözlem, eylemler, koşullar, ödül
  training/               PPO kurulumu, sınav, hedef sınavı, rapor
  bridge/                 sim bağlantısı, Picture, geometri, WEZ
  maneuvers.py            manevralar (C++ karşılıkları, değişmez)
  pilots.py               pilot yapı taşları, normal düşman, karşılaştırma pilotu
```

**`run.py`:**

```python
MODEL = None                        # None: sıfırdan; ya da .zip yolu: o modelden devam
NEXT_STAGE_MODEL = "final_model"    # sonraki aşamaya geçen model; "best_model" yazılabilir
STAGES = [                          # sırayla koşar; satır yoruma alınınca o aşama atlanır
    "1_atis",
    "2_atis_menzili",
    ...
]
```

- **Kullanım:** `python src\otopilot_agent\run.py <deney adı>`.
- **Çıktı:** `recordings/agent/<deney>/<aşama>/` altında rapor.txt, degerlendirme.csv, ucuslar/, modeller/, tensorboard/.
- **Aşama süresi:** her aşama `train.yaml`'daki karar sayısı kadar koşar; erken geçiş yok.
- **Hızlı deneme:** ayrı dosya yok; `train.yaml`'daki sayılar küçültülür.

## 3. Bölüm kuralları

**Karar adımı:** her 2 s'de bir. Ajan bir manevra ve bir ateş kararı seçer.

**Bölüm sonu:** bölüm şu durumlarda biter:
- mavi düştü; ya da
- havada füze yok, ve şunlardan biri doğru:
  - kırmızı düştü;
  - iki tarafın da füzesi bitti (rafta ve havada);
  - süre sınırı (`fire_time_limit_s`) doldu.

Kırmızı vurulduğunda havadaki füzesi beklenir.

**Kesme (truncation):** yalnız sim süresi dolarsa.

**Sonuçlar:**

| Sonuç | Koşul |
|---|---|
| vuruldu | mavi düştü (kırmızı da düşmüş olabilir) |
| düşürdü | kırmızı düştü, mavi sağ |
| kaçtı | kırmızı attı ama ıskaladı, ikisi de sağ |
| atış yok | kırmızı atmadı, süre doldu |

## 4. Eylemler

**10 manevra:** hold, pure pursuit, crank sol, crank sağ, notch sol, notch sağ, drag, out, recommit sol, recommit sağ.

**Ateş (0/1):** yalnız şu koşulların hepsi doğruyken gerçekleşir; değilse istek yok sayılır:
- rafta füze var;
- kırmızı görülüyor;
- kırmızı WEZ'de (1 NM < menzil ≤ Rmax);
- |ATA| ≤ radar gimbal'i (±60°).

**Başlangıç ateş olasılığı:** %10, yalnız sıfırdan kurulan modelde.

## 5. Gözlem (145 sayı)

| Parça | Sayı | İçerik |
|---|---|---|
| Kendim | 10 + 1 | bugünkü 10 sayı + **kalan süre** (geçen süre / süre sınırı) |
| Düşman uçak | 13 + 2 | bugünkü 13 sayı + **menzil / Rmax'ım** + **menzil / kırmızının Rmax'ı** |
| Düşman füzeleri | 17 × 4 | bugünkü gibi, 4 yuva |
| Kendi füzelerim | 10 × 4 | bugünkü gibi, 4 yuva |
| Son eylem | 10 + 1 | manevra one-hot + son ateş |

## 6. Ödül

Ödül her aşamada aynı (`common.yaml`).

| Olay | Değer | Ne zaman |
|---|---|---|
| vurulmak | −2 | bölüm sonu |
| kırmızıyı vurmak | +1 | olay anı |
| kırmızının füzesi ıskaladı | +0.2 | olay anı |
| füze atmak | −0.03 | atış adımı |
| ATA ±15° içinde atış / dışında | +0.01 / −0.05 | atış adımı (15° kaynaksız) |
| yakından atış | (1 − menzil / Rmax) × 0.01 | atış adımı |
| füzem pitbull'a girdi | +0.15 | füze başına bir kez |
| pitbull'a kadar datalink'te | +0.002 / adım | füze başına (toplam ≈ 0.05) |
| datalink koptu (pitbull'dan önce) | −0.3 | füze başına bir kez |
| radar kırmızıya bakmıyor | −0.003 / adım | yalnız havada füzem yokken ve kırmızının füzesi havada değilken |

**Kaldırılanlar:** potansiyel şekillendirme (saldırı, kaçış, güdüm, enerji, irtifa), adım başı pozitif radar ödülü, `bad_launch`, `no_engagement`, `no_launch`, füze olayları (±0.05), ıska yakınlığı.

**Örnek bölüm toplamları:**

| Bölüm | Toplam |
|---|---|
| iyi atış, vurdu | ≈ +1.18 |
| iyi atış, pitbull, ıska | ≈ +0.17 |
| hiç atmadı, kaçıp oyalandı (300 adım) | −0.9 |
| savundu, kaçtı | +0.2 |
| vuruldu | −2 |

## 7. Normal düşman (kırmızı pilotu)

**Davranış sırası:**
1. **Yaklaşma:** pure pursuit.
2. **Atış:** mavi, kırmızının Rmax'ının %f'sine girince atar (atış felsefesi, Dantas 2022).
3. **Destek:** crank, füzesi pitbull'a girene ya da bitene kadar.
4. **Savunma:** mavinin bir füzesinin çarpmaya kalan süresi T'nin altına inince notch ya da drag; ana tehdit, çarpmaya kalan süresi en kısa olan füze.
5. **Geri dönüş:** tehdit geçince recommit, sonra yeniden yaklaşma.

**Her bölümde rastgele seçilenler:** f (%50–90), T, savunma türü (notch/drag), crank tarafı. Bu aralıklar tasarım tercihi, kaynaklı değil.

**Kırmızının füzesi:** 1.

**Yeni manevra yok;** mevcut manevralar birleştiriliyor.

## 8. Müfredat

Mavide her aşamada 4 füze var.

| # | Aşama | Kırmızı (füze) | Başlangıç | Öğretilen | Başarı | Süre sınırı | Karar |
|---|---|---|---|---|---|---|---|
| 1 | atış | kovalar, savunmaz (0) | 15–45 NM, mavinin burnu ±40° sapık | burnu çevir, WEZ'de at, crank'le güdümle | düşürdü | 120 s | 100 bin |
| 2 | atış menzili | kovalar, mavinin füzesine notch/drag (0) | 25–60 NM | yakından at; kenardan atış boşa gider | düşürdü | 180 s | 150 bin |
| 3 | savunma | ilk saniyede atar, crank (1) | 15–55 NM | notch/drag/out; datalink'i bırakma kararı; karşı atış | kaçtı + düşürdü | 180 s | 150 bin |
| 4 | rastgele atan düşman | kovalar, 10–60 NM'de rastgele atar, crank (1) | 80 NM | atış ile savunmayı birleştirmek | kaçtı + düşürdü | 600 s | 300 bin |
| 5 | akıllı atan düşman | kendi Rmax'ının %f'sinde atar, crank (1) | 80 NM | kırmızının WEZ'ini okumak | kaçtı + düşürdü | 600 s | 300 bin |
| 6 | normal düşman | §7'nin tamamı (1) | 80 NM | tam angajman | kaçtı + düşürdü | 600 s | 300 bin |
| 7 | normal düşman, rastgele geometri | §7'nin tamamı (1) | 40–90 NM, yön ±60°, irtifa 15–40 bin ft, hız farkı | her başlangıçta genelleşme | kaçtı + düşürdü | 600 s | 400 bin |

- **Karar sayıları** ilk koşu için tahmin; 1. aşamanın raporuna göre ayarlanacak.
- **Toplam süre:** saatte yaklaşık 40 bin kararla ≈ 1.7 milyon karar, ≈ 43 saat.
- **Karışım:** 5. aşamadan itibaren bölümlerin %20'si önceki aşamalardan gelir. Oran ve kaynak aşamalar `episode.yaml`'da.

## 9. İzleme

- **Aşama sınavı:**
  - Aşamanın kendi bandında, eşit aralıklı, sabit uçuşlar; rastgelelik kapalı.
  - Sınav ortamı sayısı = sınav uçuşu sayısı (bugünkü hatanın düzeltmesi).
  - Aşama başında da bir sınav yapılır; kırmızının davranışı kayıttan hemen görülür.
- **Hedef sınavı:** her sınavda 7. aşamanın düşmanına karşı birkaç uçuş daha yapılır. Rapor, ajanın son hedefe ne kadar yaklaştığını her aşamada gösterir.
- **Karşılaştırma pilotu:**
  - Kurallı mavi pilot: Rmax'ın %70'inde at, crank, tehdit yaklaşınca notch, sonra recommit.
  - Hedef sınavını bir kez uçar; çıtayı bu belirler.
- **Rapor sütunları:**
  - sonuçlar ve başarı;
  - atış sayısı ve ortalama atış menzili (Rmax oranı);
  - pitbull oranı, vuruş oranı;
  - WEZ P(at);
  - en çok seçilen manevralar.

## 10. Uygulama sırası

1. **İskelet:** `run.py`, `common.yaml`, `stages/`, ayar okuyucu (`Dataclass(**yaml)`), aşamalar arası model geçişi.
2. **Eylemler, gözlem, ödül:** 10 eylem, 145 sayılık gözlem, yeni ödül.
3. **Bölüm kuralları:** genel "füzeler bitti" kuralı, süre sınırı.
4. **Pilotlar ve örnekleyici:**
   - normal düşman;
   - tehdit gelince savunan pilot;
   - karşılaştırma pilotu;
   - menzil, yön, irtifa ve hız bantları;
   - ana tehdit = en kısa süreli füze.
5. **İzleme:** sınav düzeltmesi, hedef sınavı, rapor sütunları.
6. **Aşama dosyaları:** 7 aşamanın yaml'ları ve pilotları.
7. **Doğrulama** (dış betiklerle):
   - sim'de mavinin 4 füzeyle uçuşu;
   - her aşamanın kırmızısının kayıtlı bir uçuşu (görüntüleyicide bakılır);
   - gözlem boyu 145;
   - ödül toplamlarının bölüm türlerine göre kontrolü;
   - her aşamanın küçük bir eğitimi.
8. **Eski dosyaların temizliği:** listeyi kullanıcı siler; Workspace içinde silme yapılmaz.
   - `main.py`, `bridge/trial_flight.py`;
   - `config/agent.yaml`, `config/agent_smoke.yaml`, `config/scenario.yaml`;
   - `bridge/scenario_sampler.py` (yerine yenisi gelirse);
   - kodun içindeki ölü parçalar: FlyHeading, Offset, KeepCoursePilot, EpisodeRunner.run zinciri.

Eski modeller yeni yapıda yüklenemez: gözlem ve eylem boyu değişiyor.

## 11. Sonraki planlar

8. **FSM'e karşı:** kırmızı C++ otopilot FSM'i. Önce FSM'in ajan simülasyonunda koşturulabilmesi gerekiyor.
9. **Self-play:** ajanın eski sürümlerinden oluşan bir havuza karşı.
10. **Kırmızıda çok füze:** atış doktrinleri (bak-at, salvo).
11. **Sensörlü gerçekçilik:** radar algılama, notch, iz yaşı (sim'de `sensors: true`).

## 12. Kararlar ve açık noktalar

- Iskalayan füzenin pitbull ödülü geri alınmaz: pitbull ve diğer ödüller olduğu gibi kalır (kullanıcı kararı).
- Rastgele aralıklar kullanıcı onaylı. Uygulamada seçilen ek değerler:
  - savunma zamanı T: 20–40 s;
  - 7. aşamada hız: 470–700 kt (583 kt ±%20).
- 1. aşamada sapma kırmızının değil **mavinin** burnunda. Kırmızı pure pursuit uçtuğu için kendi sapmasını birkaç saniyede kapatıyor; "burnu çevir" dersi için mavinin sapık başlaması gerekiyor.
- Karar sayıları ve süre sınırları: ilk koşudan sonra ayarlanacak.
