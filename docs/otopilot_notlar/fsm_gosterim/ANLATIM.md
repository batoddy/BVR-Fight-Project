# FSM gösterim koşusu — anlatım notu

Kayıt: `recordings/gosterim_fsm_3` (2 Aralık, 18:40 derlemesi). 734. saniyeden sonrası boş uçuş. Mavi (KZL) FSM ile, kırmızı (Hostile) `gosterim.py` ile uçuyor. Başlangıç 72 NM, burun buruna, iki tarafta 6'şar füze.

Bu kurgulanmış bir gösterimdir: kırmızının ne zaman ne yapacağı, mavinin bütün durumlarını göstermek için seçildi. Mavinin kararları FSM'indir, maviye emir verilmedi. Kırmızının finalde savunmaya giriş menzili (9 NM) önceki provalardan geliyor.

**İzleme:** görüntüleyicide kaydı aç, sol paneldeki karar listesinde Önceki/Sonraki ile ilerle. Ctrl+ok bir simülasyon adımı.

| Saniye | Kırmızı | Mavinin kararı | Ne anlatılır |
|---|---|---|---|
| 100–176 | 42 NM'den erken atar | `TRADE: CRANK` (76 s), "uzaktayım, crank tehdidi sönümlüyor" | Kaçmadan savunma: füze M1,0'a düşer |
| 176–181 | destekler | burnunu çevirir, "tehdit etkisiz kaldı", `COMMIT`, MAR destekli atış (181 s, 29 NM) | Füze sönünce angajmana döner |
| 187–230 | – | `OUT` → `REASSESS_AFTER_OUT` → `RECOMMIT` → `COMMIT` | "füzem MAR'dan önce pitbull olamıyor": çıkar, döner |
| 277 | üstüne gelir | `COMMIT` → `SUPPORT` (26 NM) | 2. angajman: önce mavi atar |
| 287 | 24,6 NM'de karşılık verir | `SUPPORT_W_THREAT` | Tehdit varken desteği sürdürür |
| 309–399 | kaçar, sonra döner | `REASSESS_MID_ENGAGEMENT` → `COMMIT` → `TRADE` → `COLD_DEFEND` → `REASSESS_AFTER_DEFENCE` → `RECOMMIT` | Tehdit pitbull olunca kaçar, MRR dışında döner |
| 440–524 | füzeyi görünce kaçar | "füzem düşmana yetişemiyor", "düşman cold: baskı için yaklaşıyorum" | Kaçan düşmana baskı |
| 524–584 | crank, sonra kaçar | `SUPPORT` → `REASSESS_MID_ENGAGEMENT` → `OUT` → `RECOMMIT` | DOR içinde out |
| 657–721 | 21 NM'de karşılık verir, crank ile destekler, 9 NM'de notch | `SUPPORT` → `SUPPORT_W_THREAT` → `COLD_DEFEND` | Mavi önce atar, kaçış anına kadar destekler. Kırmızı savunmaya geç kalır, notch'ta vurulur (721 s) |
| 734 | – | `ABORT`: "düşman vuruldu" | Angajman biter; mavi 5 füze attı, 1'i kaldı |

Mavi 11 durumdan geçer. `CHASE` ve `REASSESS_ENEMY_COLD` oluşmaz.

## Sorulabilecekler

- **181 s'de atıp 5,6 s sonra çıkması:** "füzem MAR'dan önce pitbull olamıyor" diyor. Bu füze 26 s ataletle uçtu ve yetişmedi.
- **684–689 s:** "tehdit kalmadı" deyip 5 s sonra yeniden kaçıyor: kırmızının bağı kopan füzesi pitbull olunca yeniden tehdit sayıldı.

## Yeniden üretmek

```
python src/simulator/main.py --live --name <ad> --duration 760
src/otopilot/main.exe --operator red
python docs/otopilot_notlar/fsm_gosterim/gosterim.py 6001 6 9 notch crank 4
```
Argümanlar: kontrol portu, hız, finalde savunmaya giriş (NM), finaldeki savunma, 4. sahnedeki manevra, finalde karşılık gecikmesi (s). FSM değişirse menziller ve finaldeki isabet yeniden ayar isteyebilir.

Önceki sürümler: `gosterim_fsm_2` (aynı senaryo, 17:28 derlemesi) ve `gosterim_fsm` (ilk angajmanda mavi önce atıyor; betiğin bu hali onu üretmez).
