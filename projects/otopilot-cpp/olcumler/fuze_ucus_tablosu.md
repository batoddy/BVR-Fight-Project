# Füze uçuş modeli

Füzenin atıştan itibaren havada aldığı yol `x(t)` bir tablodan okunur. Boost dahildir, tablo füzenin bittiği anda (Mach 0.6 altı) biter. Tablo `model/profiles/missile_flight_table.hpp` içinde, profilin `flight_table` alanında tutulur.

| Alan | Anlam | AIM-120C |
|---|---|---|
| `step_s` | Değerler arası süre, s | 1 |
| `flight_end_s` | Füzenin bittiği an, s | 109.5 |
| `distance_nm` | `[i]`: atıştan i·step_s saniye sonra alınan yol, NM | 0 … 32.019 |

Kaynak: `olcumler/faz4_olcum/hiz_zaman.csv`, 10000 m satırları (`simulator/tools/menzil_tarama.py`, yeni sim, atan 300 m/s). 0.5 s'lik hızlar yamuk kuralıyla toplanıp 1 s'de bir değer alındı. Tek irtifa: daha alçakta füze daha kısa gider, hesaplar orada iyimser kalır (8 km'de 40. saniyede gerçek yol 16.84 NM, tablo 18.14 NM).

## Hesap

```text
önümüzdeki τ saniyede kapanan yol = x(t_f + τ) − x(t_f) + ek_hız · τ
    t_f    = füzenin uçuş süresi (havadaki füze: sim'in flight_time_s'i; atılmamış füze: 0)
    ek_hız = füzeyle aradaki mesafeyi füzeden başka kapatan hız
```

τ tablo adımıyla ilerler; aranan yol iki adım arasında aşılınca o aralıkta doğrusal ara değer alınır. Füze bitene kadar aşılmazsa sonuç yoktur.

## Fonksiyonlar

| Fonksiyon | Dosya | Kapatılacak yol | Ek hız |
|---|---|---|---|
| `flown_distance_nm` | `missile_geometry.cpp` | — | — |
| `time_to_close_s` | `missile_geometry.cpp` | parametre | parametre |
| `most_closed_nm` | `missile_geometry.cpp` | — (füze bitene kadar en büyük kapanan yol) | parametre |
| `pitbull_time_left_s` | `missile_geometry.cpp` | füze–hedef − pitbull | hedefin füzeye doğru hızı |
| `catch_time_left_s` | `missile_geometry.cpp` | füze–hedef − patlama yarıçapı | hedefin füzeye doğru hızı |
| `catch_margin_nm` | `missile_geometry.cpp` | `most_closed_nm` − (füze–hedef − patlama yarıçapı) | hedefin füzeye doğru hızı |
| `a_pole_nm` | `engagement.cpp` | menzil − pitbull; A-pole = menzil − kapanma·t − 1 NM | düşmanın bana doğru hızı |
| `f_pole_nm` | `engagement.cpp` | menzil; F-pole = menzil − kapanma·t − 1 NM | düşmanın bana doğru hızı |
| `tr_nm` | `engagement.cpp` | DOR + 1 NM − pitbull; TR = DOR + 1 NM + kapanma·t + 0.5 | − benim kapanmam (crank) |
| `msr_nm` | `engagement.cpp` | MAR + 1 NM − pitbull; MSR = MAR + 1 NM + kapanma·t + 0.5 | − benim kapanmam (crank) |

Hedefin füzeye doğru hızı = füze–hedef kapanması − füze TAS (füze hedefe dönük kabul). Hedefin hızı sabit kabul edilir.

TR'nin türetilmesi: füze pitbull olduğunda (t) iki koşul birlikte sağlanır.

```text
(1) füze–düşman: TR − x(t) − düşmanın_kapanması·t = pitbull
(2) ben–düşman:  TR − (benim_kapanmam + düşmanın_kapanması)·t = DOR + pay
(1) − (2):       x(t) − benim_kapanmam·t = DOR + pay − pitbull
```
