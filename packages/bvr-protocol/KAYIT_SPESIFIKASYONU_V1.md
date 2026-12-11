# Kayıt spesifikasyonu v1

Bir uçuş kaydı, neyi içerdiğini kendisi söyleyen bir klasördür. Görüntüleyici yalnız bu belgeyi bilir; dosya ya da sütun
adından tahmin yürütmez. Şemalar: `bvr_protocol/schemas/recording-v1/`.

## Klasör

```
<kayıt>/
  manifest.json              kayıt neyi içeriyor: biçim sürümü, senaryo, birimler, nesneler, kontrolcüler, kanallar
  objects/<nesne>.csv        uçak ve füze telemetrisi
  events.jsonl               olaylar (satır başına bir JSON)
  annotations/<uçak>.csv     o uçağın kontrolcüsünün kanal değerleri, karar anlarında
```

Dosya adları anlam taşımaz (`objects/blue.csv`, `objects/blue_missile_0.csv`). Bir nesnenin türü, takımı, görünen adı,
taşıyıcısı ve 3B modeli manifest'in `objects` listesindedir:

```json
{"id": "blue/missile/0", "kind": "missile", "name": "KZL-0", "team": "Blue", "type": "aim120c5",
 "model": "AIM-120 AMRAAM", "model_hint": "aim120", "carrier": "blue", "slot": 0,
 "file": "objects/blue_missile_0.csv", "columns": ["time_s", "lat_deg", "..."]}
```

`controllers`: uçak id → `{name, kind, version}` (ör. `{"name": "otopilot (C++ FSM)", "kind": "cpp"}`).

## Nesne dosyaları

İlk sütun `time_s`. Konum WGS84 jeodezik enlem/boylam, irtifa ft (`alt_ft`), hız kt; her sütunun birimi ve kaynağı
manifest'in `columns` alanında. Atılmamış füzenin dosyası yalnız başlık satırıdır.

## Kanallar (annotations)

Kontrolcü yazacağı bilgileri bir kez bildirir; manifest'te `annotations.<uçak>.channels` olarak durur:

```json
{"key": "nez_nm", "type": "ring", "unit": "NM", "center": "self", "style": "nez", "label": "NEZ", "group": "geometri"}
```

| Tür | Değer | Görüntüleyicide |
|---|---|---|
| `text` | metin | karar günlüğü, etiket |
| `number`, `percent`, `flag` | sayı / 0..1 / 0-1 | tablo, gösterge, rozet |
| `maneuver` | katalogdaki manevra adı (`catalog` alanı, ör. `bvr-maneuvers-1`) | manevra şeridi |
| `distribution` | seçenek başına olasılık; CSV'de her seçenek `<key>.<seçenek>` sütunu | çubuk grafik |
| `ring` | yarıçap (`unit`: NM, km, m, ft), merkez (`center: self` kanalın uçağı / `target` onun hedefi, `target_id` kanalı) | haritada halka |
| `cone`, `line` | sütunu yok; başka kanallardan çizilir (`range_key`, `half_angle_key`) | haritada koni / çizgi |
| `json` | serbest yapı | ham görünüm |

**Önerilen adlar.** Anahtarlar serbesttir; görüntüleyici her kanalı türünden gösterir. Görüntüleyicinin hazır BVR panelleri
şu adları tanır: `target_id`, `state`, `phase`, `decision` (karar günlüğü), `range_3d_nm`, `ata_deg`, `aspect_deg`, `bearing_deg`,
`rate_of_closure_kt`, `wez_max_range_nm`, `nez_nm`, `mar_nm`, `dor_nm` ... ("Hedefe göre" paneli). RL ajanı için: manevra
olasılıkları bir `distribution` kanalı, ateş olasılığı `olasılık` grubunda `percent`, beklenti `ajan` grubunda `number`,
ödül kalemleri `ödül` grubunda.

`annotations/<uçak>.csv`: `time_s` + bildirilen kanalların sütunları. Satırın zamanı, kararın dayandığı ölçümün zamanıdır.
Boş hücre: o karar anında gönderilmedi. Bilinmeyen tür ham değer olarak gösterilir.

## Olaylar

`events.jsonl` satırı: `{"seq", "sim_time_s", "agent", "type", ...}`. Türler protokol v3 şemasındaki olaylardır
(`launch_accepted`, `missile_pitbull`, `missile_hit`, ...); slotlu olaylarda `ammo` = slot.

## Eski kayıtlar

Bu belgeden önceki kayıtlar (nesne türü dosya adında, hesaplar tek `calculations.csv`'de) bir kez çevrilir:

```
python packages/bvr-viewer/kayit_donustur.py <eski kayıt ya da kök> <hedef kök>
```

Kaynak klasöre dokunulmaz; sayılar değişmeden taşınır.
