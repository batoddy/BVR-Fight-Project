# otopilot_fsm — karar önerileri

Her kararı birlikte konuşmak için taslak. Kod yazılmadı. Kurallar `fsm_kararlar.txt` ve şu anki veriler
(`picture`, `weapons`, füze `target` bilgileri, `condition::`) üzerine kuruldu.

**Eşik değerleri:** hiçbir değer uydurulmadı. Bir eşik gerekiyorsa üç durumdan biri yazıldı:
- profilden geliyor;
- 2026-11-07'de "başlangıç değeri, testte ayarlanır" diye konuşulmuştu (eski tasarım);
- kaynak gerekiyor.

**Rakip:** genel rakip varsayıldı. Bizim algoritmamızı kullandığı varsayılmadı. Yalnızca yeteneği biliniyor (MAR, R_cold, NEZ); niyeti bilinmiyor.

---

## A. Kararlardan önce çözülmesi gereken ortak konular

Bunlar birden fazla kararı etkiliyor. Önce bunlara karar vermek, kararları yazmayı kolaylaştırır.

1. **"Tehlikeli füze" tek bir tanım olmalı.**
   - Bu tanımı dört yer kullanıyor: `check_threat` (has_active_threat), Defend'in EndDefense'i, Out'un "tehdit var mı" kontrolü ve Support_w_Threat.
   - Tanımlar farklı olursa döngü çıkar: Defend ↔ ReassessAfterDefence, ya da Defend → Out → Defend.
   - Öneri: `is_dangerous_threat` şöyle olsun: güdümlü **ve** yetişebiliyor (`catch_margin_nm > −tolerans`) **ve** benden hızlı. Bütün kararlar bu tek tanımı kullansın.
   - `catch_margin_nm` zaten var. Destekte kullanılan 0.5 NM tolerans burada da kullanılabilir.

2. **Füze modelinin doğruluğu.**
   - `catch_margin_nm`, `pitbull_time_left_s`, TR, A-pole ve F-pole sabit yavaşlamayla (−18.5 kt/s) hesaplanıyor.
   - Kayıtlarda ölçülen yavaşlama hıza bağlı (konuşulacaklar #1): yeni atılmış füzede iyimser, havadaki füzede kötümser.
   - Aşağıdaki kararların çoğu bu sayılara dayanıyor; model düzelmezse kararlar da kayar. Kararları yazmak model düzelmesini beklemek zorunda değil, ama bu bilinmeli.

3. **FSM'in hafızası ve zamanı yok.**
   - Karar fonksiyonları her adım sıfırdan karar veriyor.
   - İki şey zaman ve hafıza istiyor:
     - Trade'deki "x sn sonra atmalıyım, süre gelince at" durumu.
     - Genel histerezis: bir state'te en az şu kadar kal, ya da kararı yalnızca kötüye doğru değiştir.
   - `world.sim_time_s` var ama `Aircraft`'a ulaşmıyor. `OtopilotFSM::step(own)` zamanı göremiyor.
   - Öneri: zamanı `step`'e parametre olarak ver, ya da `Aircraft`'a bir alan ekle. Trade'in planladığı atış anı (`planned_fire_time_s_`) ve state'e giriş zamanı FSM üyesi olarak tutulsun.

4. **Hangi füzemi destekliyorum?**
   - `active_missile()`, en son atılan güdümlü füzeyi veriyor. Havada iki füzem varsa karar yanlış füzeye bakabilir. Bu senin TODO'n.
   - Öneri: atış anında FSM, füzenin `fire_order`'ını bir üye değişkende saklasın (`supported_fire_order_`). Kararlar o füzeye baksın.

5. **Atış tekrarı.**
   - Trade'deki `FireNow` her adım seçilirse her adım bir füze atılır.
   - Öneri: atış seçen her karar önce şu iki koşula baksın; ikisi de yoksa atabilsin:
     - `launch_pending()`
     - "havada desteklediğim füze var"
   - Bu kontrol `can_fire` gibi tek bir yardımcı fonksiyonda toplanabilir.

6. **Atış açısı limiti.**
   - Txt'deki "|ATA| ≤ atış limiti" için bir kaynak var: profildeki `radar_gimbal_deg`.
   - Destek için düşmanın radar açımda kalması gerekiyor. Limit gimbal'ın kendisi ya da gimbal eksi bir pay olabilir; payın kaynağı gerekiyor.

7. **(Kapandı, 2026-11-26)** Support'taki "düşman cold" çıkışı kaldırıldı; başka bir şey eklenmedi.

8. **(Kapandı, 2026-11-26)** Defend txt'e göre yeniden kuruldu: hot defend = crank, cold defend = Out. Out dönüşü bitmişse Defend'in içinde out uçulur. Drag/Notch seçenek olarak duruyor, Beam kalktı. Bkz. B.6.

---

## B. Karar karar öneriler

Her kararda verilen sıra if / else if zinciri olarak düşünüldü: ilk tutan kural kazanır.

### 1. `fire_timing` — Commit (yazıldı, 2026-11-26)

| Sıra | Koşul | Seçim |
|---|---|---|
| 1 | `missiles_left() == 0` | ReassessMidEngagement |
| 2 | düşman Cold, R_cold içinde, \|ATA\| ≤ `radar_gimbal_deg` | FireAndSupport (tail WEZ) |
| 3 | düşman Hot/Flank/Beam, WEZ'de, menzil ≤ TR + 1 NM (`FIRE_OFFSET_NM`), \|ATA\| ≤ `radar_gimbal_deg` | FireAndSupport |
| 4 | yoksa | HoldFire + PurePursuit |

- Düşman cold olsa da Commit'te kalınır.
- Erken atış (düşmanın WEZ'ine girince) ve NEZ'de atış yok. Havada füze kontrolü yok.
- Açık: yaklaşma yolu (şimdilik hep PurePursuit); TR çözümsüzse Hot/Flank/Beam'de atış olmaz.

### 2. `when_to_stop_support` — Support (yazılı)
Yalnızca A.7 (düşman cold sırası) ve A.4 (hangi füze) önerileri var.

### 3. `when_to_stop_support_with_threat` — Support_w_Threat

Txt: üst kurallar sağlanmadıysa desteğe devam; pitbull ya da lost ise Reassess; değilse Defend.
"Üst kural" = Trade'deki ölçütün her adım yeniden kontrol edilmesi.

| Sıra | Koşul | Seçim |
|---|---|---|
| 1 | desteklediğim füze yok (lost / bitti) | ReassessMidEngagement |
| 2 | füzem pitbull | ReassessMidEngagement |
| 3 | `t_pb_ben + pay > t_kritik` | Defend |
| 4 | yoksa | KeepSupporting |

- **Formül:** `t_kritik = tehdidin catch_time_left_s − (out.turn.time_s + savunma payı)`.
  - Tehdidin yetişme süresini `catch_time_left_s` veriyor, out dönüş süresini `picture.out.turn.time_s` veriyor; ikisi de var.
  - Savunma payı için 2026-11-07'de 10 s başlangıç değeri konuşulmuştu.
- **Not:** 1 ve 2'den sonra Reassess'e gidiliyor, tehdit de hâlâ geliyor. Reassess'te `check_threat` çalışıp uçağı Trade'e ya da Defend'e götürür. Bu doğru davranış.

### 4. `trade_or_defend` — tehdit kesintisi

| Sıra | Koşul | Seçim |
|---|---|---|
| 1 | tehdit çok yakın: `catch_time_left ≤ out dönüşü + pay` | Defend |
| 2 | desteklediğim füze havada ve pitbull değil | Trade (txt: "füzem var" dalı) |
| 3 | desteklediğim füze pitbull | Defend |
| 4 | füzem yok ama atabilirim (`can_fire`, WEZ) | Trade (txt: "füzem yok" dalı karar verir) |
| 5 | yoksa | Defend |

### 5. `trade_break_point` — Trade

**Havada füzem var.** Txt'deki iki durum, düşman füzesinden önce pitbull olmak ve vurulmadan önce pitbull olmak, tek bir ölçüte iniyor:

| Sıra | Koşul | Seçim |
|---|---|---|
| 1 | füzem pitbull | Defend |
| 2 | `t_pb_ben + pay ≤ t_kritik` | SupportWithThreat |
| 3 | yoksa | Defend |

**Havada füzem yok** (K1 / K2 / K3, konuşulacaklar #3):

| Sıra | Koşul | Seçim |
|---|---|---|
| 1 | `launch_pending` | tekrar atma, bekle |
| 2 | K1: şimdi atarsam pitbull süresi + pay ≤ t_kritik | FireAndSupportWithThreat |
| 3 | K2: TR'ye t_kritik'ten önce varırım | WaitToFire + yaklaşma (method), planlanan an FSM'de |
| 4 | K3: yoksa | Defend |

- **Eksik hesap:** "şimdi atarsam pitbull süresi" (atılmamış bir füze için). Mevcut fonksiyonlarla türetilebilir:
  - A-pole mesafesinden füzenin alacağı yol hesaplanır;
  - sonra `missile_geometry::time_at_distance_s` ile o yolun süresi bulunur.
- **K2 için gerekenler:** zaman (A.3) ve "TR'ye varış süresi = (menzil − TR) / kapanma".
- **FireNow:** 2026-11-26'da silindi. K1 tutunca FireAndSupportWithThreat seçiliyor; tutmuyorsa WaitToFire ile her adım yeniden bakılıyor, sayaç yok.

### 6. `defense_type` — Defend

Kullanıcının anlattığı mantık (2026-11-26): düşmana yaklaşırken o ateş eder, Trade'e girilir. Şimdi atarsam vuramam ama düşmana füze atmak istiyorum, bu yüzden crank ile savunurum; füze etkisiz olunca Reassess. Crank ile savunamıyorsam Out. Defend'e Trade dışından da (üst_kural_tehdit) girilebilir.

| Sıra | Koşul | Seçim |
|---|---|---|
| 1 | füze etkisiz (A.1 ile aynı tanım) | EndDefense → Reassess_After_Defence |
| 2 | `want_to_fire_at_enemy` ve crank ile savunabiliyorum, füze etkisiz olmadan trade'i kazanır hale geldim | FireAndSupportWithThreat |
| 3 | `want_to_fire_at_enemy` ve crank ile savunabiliyorum | HotDefend: crank |
| 4 | yoksa | ColdDefend: Out (dönüş bitmişse Defend içinde out) |

- **Drag / Notch:** şimdilik seçenek olarak duruyor, kural yok.
- **Açık:** "crank ile savunabiliyorum" ölçüsü; "trade'i kazanır hale geldim" Trade'deki K1 hesabıyla aynı olmalı; `want_to_fire_at_enemy`'nin kuralları.

### 7. `next_after_my_missile` — ReassessMidEngagement (yarım)

| Sıra | Koşul | Seçim |
|---|---|---|
| 1 | füze kalmadı | Abort (yazılı) |
| 2 | DOR'dayım | Out |
| 3 | yoksa | Reengage → Commit (2. atış) |

Düşman cold ise burada ayrı bir kural gerekmiyor: Commit bir adım sonra ReassessEnemyCold'a yönlendirir.

### 8. `recommit_or_leave` — ReassessAfterOut

| Sıra | Koşul | Seçim |
|---|---|---|
| 1 | füze kalmadı (havada da yok) | Abort |
| 2 | yoksa | Recommit |

Görev yokken angajmanı bırakmak için başka bir neden yok. Yakıt verisi de yok. Görev gelince örneğin "Püskürt + düşman cold → bırak" kuralı buraya eklenir.

### 9. `recommit_timing` — Recommit

| Sıra | Koşul | Seçim |
|---|---|---|
| 1 | kovalamayı bıraktım ve düşman hâlâ cold | Wait (kaçanı bıraktık, dönmüyoruz) |
| 2 | MRR'nin içindeyim | Wait (`beyond_mrr` hazır) |
| 3 | yoksa | Recommit |

- **`gave_up_chase_` ne zaman sıfırlansın?** Şu an Commit'e dönerken sıfırlanıyor. Bir de düşman hot'a dönünce sıfırlansın mı? Eski tasarımda öyleydi.
- **Düşman beni kovalıyorsa:** MRR'ye açılamam, beklerim. Bu durumu MAR → Abort ve `check_threat` → Defend kuralları karşılıyor. Eski tasarımla aynı.
- **"Nasıl recommit":** taraf otomatik seçiliyor (kısa taraf). Hız ve irtifa method'u sonraki iş.

### 10. `next_after_defence` — ReassessAfterDefence

| Sıra | Koşul | Seçim |
|---|---|---|
| 1 | füze kalmadı (havada da yok) | Abort |
| 2 | DOR'dayım | Out |
| 3 | yoksa | Reengage → Commit |

Havada zararsız bir tehdit varken Reengage seçmek sorun değil: tehdit A.1'deki tanıma göre tehlikeli değil.

### 11. `chase_or_let_go` — ReassessEnemyCold

| Sıra | Koşul | Seçim |
|---|---|---|
| 1 | füze kalmadı | Abort |
| 2 | düşman R_cold'umun içinde (`enemy_in_my_r_cold`) | Chase: füzem kaçana yetişir |
| 3 | kapanabiliyorum (`closure_kt > 0`) | Chase |
| 4 | yoksa | LetGo |

Görev gelince "Püskürt → LetGo" kuralı buraya eklenir.

### 12. `keep_chasing` — Chase

| Sıra | Koşul | Seçim |
|---|---|---|
| 1 | düşman hot'a döndü (`enemy_hot`) | EnemyTurnedHot → Commit |
| 2 | R_cold'umun içinde ve `can_fire` ve burun limiti tutuyor | FireAndSupport |
| 3 | burnum düşmanda ama `closure_kt ≤ 0` (yetişemiyorum) | GiveUp |
| 4 | yoksa | KeepChasing + yaklaşma yolu |

- **Yaklaşma:** Lead ya da Collision pursuit kapanmayı en hızlı artırır. Eski tasarımda pure pursuit vardı.
- **Burun limiti:** 2026-11-07'de "kovalamada |ATA| ≤ 30°" başlangıç değeri konuşulmuştu.

### 13. `is_abort_needed` — yazılı (MAR)

---

## C. Önerilen sıra

1. **Ortak konular, kod yazmadan önce karar ver:** A.1 (tehlikeli füze tanımı), A.3 (zaman ve hafıza), A.4 (desteklenen füze), A.7 (Support'ta düşman cold) ve A.8 (Defend'deki Out).
2. **Hiç ek hesap istemeyen kararları yaz:** 7, 8, 10, 11, 12 ve 1'in TR'ye göre atan ilk sürümü. Bunlar yazılınca FSM uçtan uca çalışır hale gelir ve sim'de denenebilir. Şu an boş kararlar değer döndürmediği için çalıştırılamıyor.
3. **Zaman isteyen kararları yaz:** 9, 3, 4 ve 5.
4. **Füze modeli işiyle birlikte:** 6 (kaçış payı) ve 5'teki K1 hesabı.
