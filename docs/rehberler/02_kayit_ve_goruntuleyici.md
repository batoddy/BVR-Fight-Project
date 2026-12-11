# Rehber 2: Kaydını görüntüleyicide aç

Görüntüleyici simülatöre bağlı değildir; **kayıt spesifikasyonu v1**'e uyan her klasörü açar. Simülatörün kaydedicisi bu
biçimi yazar; başka bir proje de kendi verisinden yazabilir. Tam örnek: [examples/kendi_kaydim.py](../../examples/kendi_kaydim.py).
Spesifikasyon: [KAYIT_SPESIFIKASYONU_V1.md](../../packages/bvr-protocol/KAYIT_SPESIFIKASYONU_V1.md).

```powershell
.venv\Scripts\python.exe examples\kendi_kaydim.py
.venv\Scripts\python.exe packages\bvr-viewer\viewer.py --recording recordings\ornek_kendi_kaydim     # http://127.0.0.1:8765
```

## Klasör

```
<kayıt>/
  manifest.json           neyin kayıtta olduğu: nesneler, kontrolcüler, kanallar, birimler
  objects/<nesne>.csv     uçak ve füze telemetrisi
  events.jsonl            olaylar (satır başına bir JSON)
  annotations/<uçak>.csv  kontrolcünün kanal değerleri
```

Dosya adları anlam taşımaz; her şey manifest'tedir. Yardımcılar: `bvr_protocol.recording` (`object_file`, `annotation_file`,
`channel_columns`, `manifest_errors`).

## Nesneler

Manifest'in `objects` listesinde her nesne: `id`, `kind` (`aircraft` / `missile`), `name`, `team`, `type`, `model`,
`model_hint` (3B model: `f16`, `aim120`, yoksa `generic`), füzede `carrier` ve `slot`, `file`, `columns`.

Nesne dosyası: ilk sütun `time_s`; gerekli `lat_deg`, `lon_deg` (WGS84 jeodezik), `alt_ft`; isteğe bağlı `roll_deg`,
`pitch_deg`, `yaw_deg`, `mach`, `tas_kt`, `vel_north_kt` / `vel_east_kt` / `vel_down_kt`, `load_factor_g`. Hız sütunu yoksa
görüntüleyici konumdan türetir.

## Kanallar: kontrolcünün bilgileri

Kontrolcü yazacağı bilgileri bir kez bildirir (`annotations.<uçak>.channels`); görüntüleyici paneli türünden kurar:

| Tür | Değer | Görüntüleyicide |
|---|---|---|
| `text` | metin | Kanallar paneli, karar metni |
| `number`, `percent`, `flag` | sayı (`unit` ile) / 0..1 / 0-1 | Kanallar paneli |
| `distribution` | seçenek başına olasılık (`options`; CSV'de `<key>.<seçenek>` sütunları) | Ajan kartında çubuklar |
| `ring` | yarıçap (`unit`: NM, km, m, ft), `center`: `self` ya da `target` | haritada halka |
| `cone` | sütunsuz; `range_key` ve `half_angle_key` kanallarından | haritada koni (radar) |
| `json` | serbest yapı | ham değer |

`annotations/<uçak>.csv`: `time_s` + kanal sütunları; boş hücre "bu anda gönderilmedi". Ayarlar → **Görünüm · kanallar**
her kanalı açıp kapatır. C++ otopilotun ve RL ajanının kullandığı önerilen adlar (`phase`, `state`, `decision`,
`range_3d_nm`, `nez_nm` ...) "Hedefe göre" panelini ve karar günlüğünü de doldurur; bu adlar yoksa o paneller gizlenir.

## Olaylar

`events.jsonl`: `{"seq", "sim_time_s", "agent", "type", ...}`; türler protokol v3'teki olaylardır (`launch_accepted`,
`missile_hit`, `hit_received` ...). Füzenin sonucu (vurdu / ıskaladı) yalnız buradan öğrenilir.

## Canlı izleme

Görüntüleyici yazılmakta olan bir kaydı sonundan okur. Bunun için manifest, nesneler ve kanallar belli olur olmaz
(ilk ölçümden sonra) yazılmış olmalıdır; simülatörün kaydedicisi böyle yapar.

## Eski kayıtlar

Bu biçimden önceki kayıtlar bir kez çevrilir; kaynak klasöre dokunulmaz:

```powershell
.venv\Scripts\python.exe packages\bvr-viewer\kayit_donustur.py <eski kayıt ya da kök> <hedef kök>
```
