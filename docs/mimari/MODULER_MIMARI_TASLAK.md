# Modüler mimari: simülatör, kontrolcüler, kayıt ve görüntüleyici (taslak)

Durum: **öneri, tartışma için** (2026-12-11). Kodda bir şey değişmedi.
Kapsam: **1v1, sensörsüz** (sensörler 2. etap). İki kullanım:

1. **Simülatör + RL** aynı süreçte (eğitim, sınav), görüntüleyiciden izlenir.
2. **Simülatör + C++** kurallı otopilot, TCP üzerinden (bugünkü gibi), görüntüleyiciden izlenir.

Hedef: parçaların birbirine sıkı bağlı olmaması. Simülatör yarın başka bir istemciyle, görüntüleyici başka bir projeyle,
RL çerçevesi başka bir görevle kullanılabilsin. Paketler açık kaynak paylaşılacak, yani belgeler ve sözleşmeler
dışarıdan birinin anlayacağı kadar açık olmalı.

---

## Şemalar

### A. Paketler ve bağımlılık yönü

Ok "kullanır" demek. Sözleşme paketinde mantık yok; C++ hiçbir Python paketine bağlı değil, yalnız şemaya uyar.

```mermaid
flowchart BT
    subgraph PAKETLER["Yeniden kullanılabilir paketler"]
        PROTO["<b>bvr-protocol</b><br/>sözleşme: mesaj ve kayıt şemaları,<br/>manevra kataloğu, örnekler, uyum testleri<br/><i>mantık yok</i>"]
        SIM["<b>bvr-sim</b><br/>Simulation çekirdeği, Session döngüsü,<br/>kontrolcü bağlantıları, kaydedici<br/><code>bvr-sim serve</code>"]
        VIEW["<b>bvr-viewer</b><br/>kaydı okur, panelleri<br/>bildirilen kanallardan kurar"]
        RLKIT["<b>rl-kit</b><br/>müfredat, PPO, sınav, rapor<br/><i>simülatörü bilmez</i>"]
        PILOTS["<b>bvr-pilots</b><br/>Picture, geometri, NEZ/MAR/DOR,<br/>manevralar, kurallı pilotlar"]
    end
    PILOTS --> PROTO
    BVRRL --> PILOTS
    subgraph PROJELER["Bu projenin parçaları"]
        BVRRL["<b>bvr-rl</b><br/>ortam, gözlem, ödül,<br/>kırmızı pilotlar, manevralar, aşamalar"]
        CPP["<b>otopilot-cpp</b><br/>C++ kurallı otopilot"]
    end
    SIM --> PROTO
    VIEW --> PROTO
    BVRRL --> SIM
    BVRRL --> RLKIT
    BVRRL --> PROTO
    CPP -. "yalnız şemaya uyar<br/>(TCP + JSON)" .-> PROTO
```

### B. Simülatör ve kontrolcüler (her uçağa bir kontrolcü)

Senaryo hangi uçağı kimin uçuracağını söyler. Simülatör kontrolcünün ne olduğunu bilmez: girdi (uçağın paketi) verir,
çıktı (uçuş komutu + atış + bilgi kanalları) alır.

```mermaid
flowchart LR
    subgraph SIMR["bvr-sim · Session"]
        CORE["Simulation<br/>(fizik, füzeler)"]
        LOOP["tick döngüsü<br/>paket → karar → step → kayıt"]
        REC["Kaydedici"]
        CORE <--> LOOP --> REC
    end

    subgraph AYNI["Aynı süreç (hızlı)"]
        PY["Python kurallı pilot"]
        MODEL["Donmuş RL modeli"]
        TRAIN["RL eğitimi<br/>(dışarıdan adımlanan)"]
    end
    subgraph UZAK["Ayrı süreç (TCP, protokol v3)"]
        CPPC["C++ otopilot"]
        OTHER["Başka dilde otopilot"]
    end
    OP["İnsan operatör<br/>(görüntüleyiciden)"]

    LOOP -- "paket" --> PY & MODEL & TRAIN
    PY & MODEL & TRAIN -- "komut + atış + kanallar" --> LOOP
    LOOP <-- "hello / hello_ack / state / command / end" --> CPPC & OTHER
    OP -- "emir (kontrol portu)" --> LOOP
```

Örnek eşleşmeler (senaryodaki `controllers:` alanı):

| Kullanım | blue | red |
|---|---|---|
| RL eğitimi | RL eğitimi | Python kurallı pilot |
| C++ ile koşu (bugünkü) | C++ | C++ |
| C++'ı RL modeline karşı denemek | C++ | RL modeli |
| Modele karşı oynamak | Operatör | RL modeli |

### C. Mesaj akışı (protokol v3, bir TCP istemcisi için)

```mermaid
sequenceDiagram
    participant S as bvr-sim (sunucu)
    participant C as Kontrolcü (C++ istemci)
    S->>C: hello {protocol 3.0, uçaklar, silahlar}
    C->>S: hello_ack {yönettiğim uçaklar, karar sıklığı, kanal şeması}
    loop her karar anı
        S->>C: state {yalnız yönettiği uçakların paketleri}
        C->>S: command {uçak başına: flight, launch, annotations}
        Note over S: step + kayıt (aradaki tick'lerde son komut sürer)
    end
    S->>C: end {outcome, reason}
```

### D. Kayıt ve görüntüleyici

```mermaid
flowchart LR
    subgraph KAYIT["Kayıt klasörü (kayıt spesifikasyonu v1)"]
        MAN["manifest.json<br/>sürümler · nesneler (tür, takım, model ipucu)<br/>kontrolcüler · kanal şemaları"]
        OBJ["objects/&lt;id&gt;.csv<br/>telemetri (sabit sütunlar)"]
        EVT["events.jsonl<br/>olaylar"]
        ANN["annotations/&lt;uçak&gt;.csv<br/>kontrolcünün kanalları"]
    end
    REC2["Kaydedici (bvr-sim)"] --> MAN & OBJ & EVT & ANN
    MAN -- "ne var, nasıl çizilir" --> GV
    OBJ & EVT & ANN --> GV
    subgraph GV["bvr-viewer"]
        GORUNUM["Görünüm sekmesi<br/>kanalları ve geometrileri aç/kapat"]
        PANEL["Paneller (kanal türünden)<br/>metin → karar günlüğü · maneuver → manevra şeridi<br/>distribution → çubuk · ring/cone → harita katmanı"]
        GORUNUM --> PANEL
    end
```

---

## 1. Bugünkü durum (bulgular)

İncelenen: bu daldaki (`rl_test`) simülatör, RL (`projects/bvr-rl/otopilot_agent`), görüntüleyici (`packages/bvr-viewer`);
`main` dalındaki C++ alıcı/verici dosyaları (`projects/otopilot-cpp/io/`); protokol belgesi `docs/mimari/MESAJ_PROTOKOLU_V2.md`.
C++'ın algoritmasına bakılmadı.

### İyi olanlar
- **Simülatör çekirdeği temiz.** `Simulation` sınıfı ağ ya da kayıt bilmiyor: `hello()`, `read_state()`, `step(komutlar, atışlar)`.
  Hiçbir şeyi içe aktarmıyor (RL'den, görüntüleyiciden bağımsız).
- **Protokol v2 iyi bir temel.** Uçak başına paket (`own`, `weapons`, `contacts`, `warnings`, `events`), SI birimler,
  olay listesi, `hello` el sıkışması belgeli.
- **RL simülatörü aynı süreçte kullanıyor** (hızlı) ve protokol v2 paketini okuyor (`bridge/picture.py`): yani RL de C++ ile
  aynı girdiyle çalışıyor.
- **Görüntüleyici Python'dan hiçbir şey içe aktarmıyor**; yalnız kayıt dosyalarını ve canlı bağlantıyı okuyor.

### Sıkı bağlılık ve sorunlar

| # | Sorun | Nerede | Etkisi |
|---|---|---|---|
| S1 | **Bir istemci iki uçağı birden yönetiyor.** C++ `World` içinde `fighter` ve `hostile` var; roller sabit (`roles.hpp`: blue/red). `command` iki uçağın komutunu birlikte taşıyor. | `io/roles.hpp`, `io/command_writer.cpp`, sim `main.py` | "Blue'yu C++, red'i Python ya da RL uçursun" yapılamıyor. Kimin hangi uçağı uçurduğu sözleşmede yok. |
| S2 | **Protokolde sürüm yok.** Dallar sessizce ayrışmış: `rl_test` paketinde `turn_rate_dps`, `longitudinal_accel_g`, `ground_impact` olayı var, `main`'de yok; bölüm bitiş kuralı ve ölü uçağın kaydı iki dalda farklı. | `simulation.py`, `recorder.py` (dallar arası) | Biri değişince öteki bozulur, kimse fark etmez. |
| S3 | **Kontrolcünün kayda yazdığı bilgiler şemasız.** C++ `calculations` içinde istediği anahtarları gönderiyor; RL `agent_prob_*`, `agent_*_text` sütunları yazıyor. Kaydedici ilk satırdaki anahtarları kilitliyor. | `io/calculation_writer.cpp`, `recorder.record_calculations`, `env/combat_env.py` | Neyin ne olduğu, birimi, nasıl çizileceği hiçbir yerde tanımlı değil. |
| S4 | **Görüntüleyici türleri addan tahmin ediyor.** `_id`/`_text` ile biten metin, `in_` ile başlayan bayrak, `pitbull_missile_slots` ve `missile_catch_times_s` özel JSON; geometriyi belirli anahtarlarla çiziyor (`radar_range_nm`, `radar_gimbal_deg`, `wez_max_range_nm`, `agent_fire_prob`...). | `recordings.py read_calculations`, `app.js`, `scene*.js` | Başka bir projede (ya da aynı projede başka adla) gelen bilgi görünmez ya da yanlış yorumlanır. |
| S5 | **Nesne türü, takımı ve 3B modeli dosya adından çıkarılıyor** (`KZL--blue--0`, `F-16`, `AIM-120`); kaydedici modeli sabit yazıyor (`AIRCRAFT_MODEL = "F-16"`). | `recorder.py`, `recordings.py` | Yeni uçak/füze tipi ya da isimlendirme görüntüleyiciyi bozar. |
| S6 | **Çalıştırma döngüsü iki kez yazılmış.** Sim `main.py` (senaryo + sim + TCP + kayıt + operatör) ile RL `bridge/session.py` + `episode_runner.py` + `episode_recorder.py` aynı işi ayrı ayrı yapıyor; RL sim'in iç sınıflarına (`Simulation`, `AMLController`, `Recorder`) doğrudan bağlı. | | Bir tarafa eklenen özellik (ör. ölü uçağın kaydı) öbürüne gelmiyor. |
| S7 | **Operatör kontrolü C++'a bağlı.** Operatör emri `state` mesajına konuyor, manevrayı C++ uyguluyor. | `main.py --live`, protokol v2.2 | C++ yokken (ör. RL'ye karşı) operatör uçamıyor. |
| S8 | **Manevra kütüphanesi iki dilde.** C++ manevraları ve Python kopyası (`otopilot_agent/maneuvers.py`), aradaki farklar elle belgeleniyor; eşleşme testi yok. | | Kabul edilebilir (RL hız için Python'a muhtaç), ama sözleşme dışı kalmalı. |
| S9 | **Lisans belirsizliği.** JSBSim F-16 modeli ve OPRF'ten alınan değerler (FlightGear: GPL), JSBSim (LGPL). | `jsbsim_data/`, `data/`, `KAYNAKLAR.md` | Açık kaynak paylaşımından önce kontrol edilmeli. |

---

## 2. İlkeler

1. **Sözleşme veridir, kod değil.** Mesajlar ve kayıt biçimi JSON Schema + örnek dosyalarla tanımlanır. Python ve C++
   (ve başka diller) yalnız bu şemaya uyar; hiçbir paket bir diğerinin kodunu içe aktarmaz.
2. **Her uçağı bir kontrolcü yönetir.** Kontrolcü: uçağı uçuran her şey (C++ kurallı otopilot, Python kurallı pilot,
   RL modeli, eğitimdeki RL ajanı, insan operatör). Simülatör kontrolcünün ne olduğunu bilmez; yalnız girdi verir, çıktı alır.
3. **Kendini tanıtan kayıt.** Kayıt neyi içerdiğini (nesneler, kontrolcüler, kontrolcülerin gönderdiği bilgi kanalları)
   manifest'te bildirir. Görüntüleyici tahmin yürütmez, bildirimi okur.
4. **Sürümlü sözleşme.** Her mesajda ve her kayıtta sözleşme sürümü var; uyumsuz sürüm açık bir hatayla durur.
5. **Hız için aynı süreç, dil bağımsızlığı için TCP.** İki yol da aynı mesajları taşır; tek fark taşıma.

---

## 3. Önerilen yapı

```
packages/
  bvr-protocol/   SÖZLEŞME: JSON Schema'lar (mesajlar, kayıt manifest'i, kanal tanımı), örnek mesajlar,
                  uyum testleri. Mantık yok. Python için ince doğrulayıcı/veri sınıfları (isteğe bağlı kullanım).
  bvr-sim/        SİMÜLATÖR: çekirdek (Simulation), oturum döngüsü (Session), kontrolcü bağlantıları
                  (aynı süreç / TCP), kaydedici. Komut satırı: `bvr-sim serve senaryo.yaml`.
                  bvr-protocol'e bağlı (yalnız şema ve sabitler).
  bvr-viewer/     GÖRÜNTÜLEYİCİ: kayıt spesifikasyonunu okur; panelleri bildirilen kanallardan kurar.
                  bvr-protocol'e bağlı (yalnız şema).
  rl-kit/         RL ÇERÇEVESİ: müfredat, PPO, sınav/test, rapor, konsol kaydı, önem analizi. Simülatörü bilmez;
                  bir "görev" arayüzüyle çalışır. Hiçbir pakete bağlı değil.
  bvr-pilots/     PYTHON PİLOT KÜTÜPHANESİ: Picture, geometri, NEZ/MAR/DOR, manevralar, kurallı pilotlar (NormalPilot...).
                  Yalnız paket biçimine (bvr-protocol) bağlı; RL'siz de kullanılır (§4.3).
projeler/
  bvr-rl/         Bu projenin RL görevi: ortam, gözlem, ödül, kırmızı pilotlar, manevralar, aşamalar.
                  bvr-sim + rl-kit + bvr-protocol'ü birleştirir. Tek dosyalık örnek eğitim betiği burada.
  otopilot-cpp/   C++ kurallı otopilot (bugünkü projects/otopilot-cpp): bvr-protocol'ün mesajlarını TCP'den konuşur.
docs/             Rehberler: "simülatörü kendi kontrolcünle kullan", "kaydını görüntüleyicide aç", "RL görevi yaz".
```

Bağımlılık yönü tek yönlü: `bvr-protocol` ← (`bvr-sim`, `bvr-viewer`); `rl-kit` bağımsız; projeler hepsini kullanır.
C++ hiçbir Python paketine bağlı değil, yalnız şemaya uyar.

---

## 4. Simülatör tarafı: oturum ve kontrolcüler

### 4.1 Kontrolcü arayüzü (dilden bağımsız tanım)

Her uçak için, her karar anında:

- **Girdi:** o uçağın paketi (protokol v2'deki `PACKET`: `own`, `weapons`, `contacts`, `warnings`, `events`) ve zaman.
- **Çıktı:**
  - `flight`: uçuş komutu (`mode: target` → `heading_deg`, `altitude_m`, `throttle`, `g_limit?`;
    `mode: direct` → `bank_deg`, `g`, `throttle`).
  - `launch`: atış emirleri (`target_id`, `request_id?`).
  - `annotations`: isteğe bağlı bilgi kanalları (bkz. §6). Simülatör uygulamaz, kayda yazar.
- **Karar sıklığı:** kontrolcü kendi sıklığını `hello_ack`'te bildirir (`decision_every_ticks`: C++ 1, RL 24).
  Simülatör aradaki tick'lerde son komutu sürdürür ve o tick'lerde kontrolcüyü beklemez.

Python'da bu bir sınıf:

```python
class Controller:                                   # bvr-sim'in tanımladığı arayüz
    def start(self, hello, aircraft_id) -> ControllerInfo: ...   # kanal şeması, karar sıklığı, ad
    def decide(self, time_s, packet) -> ControllerOutput: ...    # flight, launch, annotations
    def finish(self, outcome) -> None: ...
```

C++'ta aynı şey TCP mesajlarıyla (bkz. §5).

### 4.2 Oturum (Session)

Bugün `main.py` ve RL'nin `EpisodeRunner`'ı ayrı ayrı yazdığı döngü tek bir yerde olur:

```
Session(senaryo, kontrolcüler={"blue": ..., "red": ...}, kaydedici=Recorder(...))
  hello → her kontrolcüye start → [tick: paketler → kararı gelen kontrolcülerden çıktı → step → kayıt] → finish
```

Kontrolcü türleri (hepsi aynı arayüz):

| Tür | Nasıl | Örnek |
|---|---|---|
| Aynı süreç | Python nesnesi, `decide` doğrudan çağrılır | Python kurallı pilot, donmuş RL modeli |
| Uzak (TCP) | Mesajla; simülatör sunucu, kontrolcü istemci | C++ otopilot, başka dilde bir otopilot |
| Dışarıdan adımlanan | Karar `Session.step(dışarıdan çıktı)` ile gelir | RL eğitimi (gym ortamı Session'ı adım adım sürer) |
| Operatör | Görüntüleyicinin kontrol portundan emir; Python'da manevra uygular | İnsan, RL modeline karşı |

Senaryo dosyası hangi uçağı kimin yöneteceğini söyler (komut satırından da değişir):

```yaml
controllers:
  blue: {type: tcp}                                  # C++ bağlanacak
  red:  {type: python, class: bvr_rl.pilots:NormalPilot, args: {...}}
  # red:  {type: model, path: recordings/agent/deney/7_.../best_model.zip}
  # red:  {type: operator}
```

- **RL eğitimi** `Session`'ı aynı süreçte kullanır: blue "dışarıdan adımlanan", red Python pilotu. Bugünkü hız korunur.
- **C++ kullanımı:** `bvr-sim serve senaryo.yaml`; C++ bağlanır, `hello_ack`'te yönettiği uçakları bildirir.
  Bugünkü gibi iki uçağı birden de yönetebilir (geriye uyum).
- **Operatör** artık C++'a bağlı değil (S7): operatör emri simülatör tarafındaki bir Python kontrolcüsüne gider.
  Bu kontrolcü emri manevra kütüphanesiyle uygular. C++ operatör kipi bir seçenek olarak kalabilir.

### 4.3 Pilotlar nerede durur ve simülasyonla nasıl konuşur

**Ayrı bir Python pilot kütüphanesi: `bvr-pilots`.** Picture (paketten durum resmi), geometri ve NEZ/MAR/DOR hesapları,
manevralar ve kurallı pilotlar (NormalPilot, ReactingPilot, ShooterPilot...). Yalnız protokolün paket biçimine bağlı; RL'yi
ve simülatörün kodunu bilmez. Başka bir proje Python'da kurallı rakip istediğinde RL olmadan kullanır. `bvr-rl` pilotları
buradan alır. (Bugün bunlar `otopilot_agent` içinde: `bridge/picture.py`, `bridge/geometry.py`, `bridge/engagement.py`,
`maneuvers.py`, `pilots.py`.)

**Eğitimde bağlantılar** (hepsi aynı süreç):

```python
red = NormalPilot(rng, ...)                      # bvr-pilots; aşamanın pilot.py'si seçer
blue = AgentController(eylem_uyarlayıcısı)       # bvr-rl: ağın seçtiği eylemi uygular
session = Session(senaryo, controllers={"blue": blue, "red": red}, recorder=...)   # bvr-sim

# gym step(eylem):
blue.set_action(eylem)                           # ağ 2 s'de bir karar verir
for _ in range(24):                              # 24 tick = 2 s; her tick sim iki kontrolcüye paketini verir,
    session.tick()                               # çıktılarını alır, fiziği ilerletir
```

Kırmızıyı değiştirmek aşama ayarında tek satır (`ReactingPilot`, self-play için `ModelController("model.zip")`).
Aynı NormalPilot C++'a karşı: `controllers: {blue: tcp, red: python NormalPilot}`.

**Simülasyonla etkileşim:** sim her karar tick'inde kontrolcüye o uçağın paketini verir (aynı süreçte sözlük, TCP'de JSON;
içerik aynı), kontrolcü uçuş komutu döner. Sim'in anladığı tek komut alçak seviyelidir: hedef kipi (`yön, irtifa, gaz, g sınırı`;
sim'in otopilotu uçurur) ya da doğrudan kip (`yatış, g, gaz`). **Manevra sim'de değil, pilotun içindedir:**

```
paket ──► [ manevralı pilot: Crank/Out/Pursuit paketten hedef yönü hesaplar ]  ──► yön, irtifa, gaz, g ──► sim otopilotu
(her tick)[ manevrasız pilot: yön/itki/irtifayı kendisi seçer (RL ağı vb.)   ]
```

Manevrasız (yön + itki) RL için tek tasarım kararı yönün türü: **mutlak** (2 s boyunca sabit, düşman kaydıkça eskir) ya da
**düşmana göre** (eylem uyarlayıcısı "kerteriz + açı"yı her tick mutlak yöne çevirir; önerilen). İrtifa ilk etapta savaş
irtifasında sabit.

### 4.4 Bölüm sonu

Bitiş kuralı (süre, bir tarafın düşmesi, havada füze kalmaması) iki dalda farklılaştı (S2). Kural senaryoda tanımlanır
(`world.end_rules: [time, team_down_and_no_missiles]`) ve sonuç (`outcome`) `end` mesajıyla ve kayıtta bildirilir.

---

## 5. Protokol v3 (tek seferde geçiş)

v3'ün sebebi geriye uyum değil: kontrolcü başına uçak (S1), sürüm (S2) ve şemalı bilgi kanalları (S3) mesaj biçimini
değiştiriyor. C++ ve Python birlikte güncellendiği için v2 desteği tutulmaz; iki taraf aynı anda v3'e geçer.

Zarf aynı: satır başına bir JSON `{"kind", "tick", "data"}`.

| Değişiklik | Neden |
|---|---|
| `hello.data.protocol = "3.0"` (ve kayıtta) | S2: sürüm uyuşmazlığı açık hata olur |
| Yeni mesaj **`hello_ack`** (istemci → sim, bir kez): `{"protocol", "controller": {"name", "kind": "cpp"|"python"|..., "version"}, "aircraft": ["blue"], "decision_every_ticks": 1, "annotations": {"blue": KANAL_ŞEMASI}}` | S1, S3: kimin hangi uçağı yönettiği ve ne bilgi göndereceği baştan bilinir |
| Birden çok istemci: her biri yalnız `hello_ack`'teki uçakları yönetir; sim bir tick'te karar zamanı gelen bütün kontrolcülerin `command`'ını bekler | S1 |
| `state` her istemciye yalnız yönettiği uçakların paketlerini gönderir (bir bayrakla hepsi: hata ayıklama, değerlendirme) | Bugün her şey herkese gidiyor; sensörler gelince zorunlu olacak |
| `command.data.aircraft[]` öğesi: `{"id", "flight": {...}, "launch": [...], "annotations": {...}}` | Komut, atış ve bilgi aynı uçak altında; `calculations` kalkar (S3) |
| Paketteki ek alanlar (`turn_rate_dps`, `longitudinal_accel_g`) ve olaylar (`ground_impact`) şemaya resmen girer | S2: `rl_test`'te gayriresmî eklenmişti |
| `end.data`: `{"outcome": {...}, "reason"}` | §4.3 |

### 5.1 C++ tarafı: kimlik, düşman ve süreç başına bir otopilot

Bugün (`main` dalı): `io/roles.hpp` `FIGHTER_ID = "blue"`, `HOSTILE_ID = "red"` sabitleri; `World` içinde `fighter` ve `hostile`;
`World::update` düşmanı `fighter.enemy_id = hostile.id` diye atıyor ve bazı değerleri düşmanın kendi hesabından alıyor
(`me_in_enemy_wez = hostile.weapons.enemy_in_wez`, `r_cold_nm`). Yani C++ düşmanın tam paketini okuyor.

v3'te:

- **Kimlik ilklendirmeden gelir:** sim `hello`'da istemciye yönettiği uçağı söyler (senaryodaki `controllers:`) ya da istemci
  `main.exe --aircraft blue` ile seçip `hello_ack`'te bildirir. `roles.hpp` kalkar; alıcı/verici `world.fighter.id` / `world.hostile.id` kullanır.
- **Düşman `hello`'daki listeden seçilir** (1v1: takımı farklı olan uçak); `World::update`'teki atama satırının yerine geçer.
  Algoritmaya dokunulmaz.
- **Düşmanın bilgisi, ilk etap:** istemci `hello_ack`'te `truth: "all"` ister; sim bütün paketleri gönderir, C++ `hostile`'ı
  bugünkü gibi düşmanın paketinden doldurur. **Sensörlü etapta** yalnız kendi paketi gelir; `hostile` temaslardan, uyarılardan
  ve `hello`'dan doldurulur (alıcı tarafında iş).
- **Bir C++ süreci = bir otopilot (bir uçak).** C++'ı C++'a karşı savaştırmak: iki süreç aynı sime bağlanır
  (`controllers: {blue: tcp, red: tcp}`, `main.exe --aircraft blue` ve `main.exe --aircraft red`). Sim her tick ikisinin de
  komutunu bekler. Blue C++, red Python/RL/operatör ise yalnız senaryo ayarı değişir.
- C++'ın bugünkü `--operator red` kipi ilk etapta seçenek olarak kalabilir; hedef, operatörün simülatör tarafında bir
  kontrolcü olması (S7).

Geçiş: sim ve C++ aynı adımda v3'e geçer; v2 istemcisi `hello_ack` göndermediği için sim açık bir sürüm hatasıyla durur.
Geriye uyum yalnız **eski kayıtlar** için gerekir (bkz. §7: bir kerelik dönüştürücü).

---

## 6. Kayıt biçimi standardı (kayıt spesifikasyonu v1)

### 6.1 Klasör

```
<kayıt>/
  manifest.json              kayıt neyi içeriyor: sürümler, senaryo, nesneler, kontrolcüler, kanal şemaları, birimler
  objects/<nesne_id>.csv     her nesnenin telemetrisi (uçak, füze): sabit sütunlar (şemada)
  events.jsonl               olaylar: şemadaki türler + kontrolcünün özel olayları (`custom.<ad>`)
  annotations/<uçak_id>.csv  o uçağın kontrolcüsünün gönderdiği kanallar, karar anlarında
  console.txt (isteğe bağlı) çalıştıranın terminal çıktısı
```

Dosya adları artık anlam taşımaz (S5): `objects/blue.csv`, `objects/blue_m0.csv`. Bir nesnenin türü, takımı, görünen adı
ve **3B model ipucu** manifest'tedir:

```json
"objects": [
  {"id": "blue", "kind": "aircraft", "team": "Blue", "name": "KZL", "type": "F16", "model_hint": "f16", "file": "objects/blue.csv"},
  {"id": "blue/missile/0", "kind": "missile", "carrier": "blue", "type": "aim120c5", "model_hint": "aim120", "file": "objects/blue_m0.csv"}
],
"controllers": {"blue": {"name": "otopilot FSM", "kind": "cpp", "version": "..."}, "red": {"name": "NormalPilot", "kind": "python"}}
```

### 6.2 Kanal şeması (kontrolcünün kayda yazdığı bilgiler)

Kontrolcü bir kez bildirir (`hello_ack.annotations` ya da Python'da `start` dönüşü), kayıt manifest'e yazar:

```json
"annotations": {"blue": {"channels": [
  {"key": "state",     "type": "text",         "group": "karar",   "label": "Durum"},
  {"key": "maneuver",  "type": "maneuver",     "group": "karar",   "label": "Manevra", "catalog": "bvr-maneuvers/1"},
  {"key": "reason",    "type": "text",         "group": "karar",   "label": "Sebep"},
  {"key": "p_maneuver","type": "distribution", "group": "olasılık","label": "Manevra olasılıkları", "options_from": "maneuver"},
  {"key": "p_fire",    "type": "percent",      "group": "olasılık","label": "P(at)"},
  {"key": "value",     "type": "number",       "group": "ajan",    "label": "Beklenti"},
  {"key": "wez_max",   "type": "ring",         "group": "geometri","label": "WEZ", "unit": "m", "center": "self", "style": "wez"},
  {"key": "radar",     "type": "cone",         "group": "geometri","label": "Radar", "range_key": "radar_range", "half_angle_key": "radar_gimbal"}
]}}
```

Kanal türleri ve görüntüleyicide karşılıkları:

| Tür | Değer | Görüntüleyici |
|---|---|---|
| `text` | metin | karar günlüğü / etiket |
| `number`, `percent`, `flag` | sayı / 0..1 / 0-1 | tablo, gösterge, rozet, zaman grafiği |
| `maneuver` | katalogdaki manevra adı (+ isteğe bağlı parametreler) | manevra şeridi, karar günlüğü |
| `distribution` | seçenek başına olasılık | çubuk grafik |
| `ring`, `cone`, `line` | geometri (merkez, yarıçap/açı, birim) | haritada katman |
| `json` | serbest yapı | yalnız ham görünüm |

**Manevra kataloğu** (sorduğunuz "manevra slotu"): manevra adları ve parametreleri bir katalogda tanımlanır
(`bvr-protocol/catalogs/bvr-maneuvers-1.json`: `hold`, `pursuit{mode}`, `crank{side}`, `notch{side}`, `drag`, `out`,
`recommit{side}`, `beam{side}`, `flank{angle_deg}`, `turn{side}`...). C++ ve Python aynı adları kullanır; kayıtta
`maneuver` kanalı katalogdan bir ad taşır. Manevrası olmayan bir kontrolcü (ör. yön + itki ile uçan RL) bu kanalı bildirmez;
görüntüleyici o paneli göstermez. Yeni bir proje kendi kataloğunu bildirebilir.

`annotations/<uçak>.csv`: `time_s` + bildirilen anahtarlar (dağılımlar `p_maneuver.hold`, `p_maneuver.crank_left` gibi
seçenek başına sütun). Boş hücre = o karar anında gönderilmedi.

### 6.3 Bugünkü alanların karşılığı

| Bugün | Standartta |
|---|---|
| C++ `calculations`: `phase`, `state`, `decision` | `maneuver`, `state`, `reason` kanalları |
| C++ `nez_nm`, `mar_nm`, `dor_nm`, `wez_max_range_nm`, `radar_*` | `ring` / `cone` kanalları (birimli, merkezli) |
| C++ `pitbull_missile_slots` (özel JSON) | gereksiz: füze telemetrisinde `is_pitbull` zaten var |
| RL `agent_prob_<manevra>`, `agent_fire_prob`, `agent_value`, `agent_*_inputs_text`, `agent_reward_*` | `p_maneuver` (dağılım), `p_fire`, `value`, `inputs_*` (text), `reward.*` (number) |

---

## 7. Görüntüleyici

- Bütün paneller **bildirilen kanallardan** kurulur; koddaki anahtar adları (`radar_range_nm`, `agent_fire_prob`...) kalkar (S4).
- **Görünüm sekmesi** (ayarlar içinde): kayıttaki kanalları grupları ve kontrolcüleriyle listeler; kullanıcı her kanalı ve
  geometriyi açar/kapar. Varsayılan: hepsi açık. Seçim proje başına bir görünüm dosyasında saklanabilir
  (`<kayıt klasörü>/../viewer_view.json`) ve tarayıcıda hatırlanır.
- Bilinmeyen kanal türü ham değer olarak gösterilir (eski görüntüleyici yeni kaydı açabilir).
- Eski kayıtlar (`calculations.csv`, isimden tür) bir kez **dönüştürücüyle** (`kayit_donustur.py`) v1'e çevrilir;
  görüntüleyici yalnız v1 okur, eski kaydı açınca dönüştürücüyü söyleyen bir hata verir. BVRGym Tacview desteği kalkar.
- Canlı izleme aynı dosyaları sonundan okumaya devam eder; sözleşme değişmez.

---

## 8. Tek dosyada çalıştırma (örnek, rehberde ayrıntılı)

**Aynı süreçte sim + Python kontrolcüler + kayıt** (eğitim dışı, ör. bir modeli kırmızıya karşı denemek):

```python
from bvr_sim import Session, load_scenario, Recorder
from bvr_sim.controllers import ModelController, PythonController
from bvr_rl.pilots import NormalPilot

scenario = load_scenario("senaryolar/bvr_80nm.yaml")
session = Session(scenario,
                  controllers={"blue": ModelController("best_model.zip", observation=..., actions=...),
                               "red": PythonController(NormalPilot(...))},
                  recorder=Recorder("recordings/deneme"))
outcome = session.run()
```

**RL eğitimi:** `bvr_rl` görevi, gym ortamının içinde `Session`'ı "blue dışarıdan adımlanan" olarak kurar; `rl_kit`
müfredatı bu görevi çalıştırır. Kullanıcı tarafı bugünkü `run.py` kadar kısa kalır.

**C++ ile:** `bvr-sim serve senaryo.yaml` + `otopilot.exe` (bugünkü akış).

### 8.1 Müfredatlı eğitim (bugünkü `run.py` + `stages/` düzeni korunur)

```python
# projeler/bvr-rl/run.py
from rl_kit import Curriculum
from bvr_rl import BvrTask

task = BvrTask(common="common.yaml", actions="maneuvers")       # ya da "turn_throttle" (dönüş hızı + itki)
Curriculum(task,
           stages=["1_atis", "3_savunma", "4_bvr_temel", "6_normal_dusman", "7_normal_dusman_genel", "8_self_play"],
           start_model=None, next_stage_model="best_model").run("main_test_6")   # → recordings/agent/main_test_6/
```

Aşama klasörü aynı (`scenario.yaml`, `episode.yaml`, `train.yaml`, `pilot.py`); `pilot.py` kırmızının kontrolcüsünü döndürür:

```python
from bvr_pilots import NormalPilot, WarningDefense
def enemy_controller(rng, exam_flight_index=None):
    return NormalPilot(rng, doctrines=..., warning_defense=WarningDefense(...)), "açıklama"   # self-play: ModelController(...)
```

Görev (`bvr-rl`, bir kez yazılır) `rl-kit`'in bilmediğini verir:

```python
class BvrTask(rl_kit.Task):
    def make_env(self, stage): ...               # gym ortamı; içinde Session(blue=AgentController(uyarlayıcı), red=pilot.py)
    def exam_flight(self, stage, index, seed): ...   # sabit tohumlu sınav uçuşu
    observation_spec = ...                       # isimli girdiler; tetik maskesi isimle
    outcomes = ["düşürdü", "kaçtı", "vuruldu", "atış yok"]
    def episode_metrics(self, info): ...          # rapor ölçüleri: atış, Rmax oranı, pitbull, vuruş, P(at) grupları
```

| İş | Nerede |
|---|---|
| Aşama sırası, model aktarımı, erken durdurma, en iyi model; PPO, paralel ortamlar, tetik maskesi; sınav, bağımsız test, rapor, TensorBoard, konsol kaydı, önem analizi | `rl-kit` |
| Ortam (gözlem, ödül, sonuç), eylem uyarlayıcısı (manevra / yön + itki), sınav uçuşu kurulumu | `bvr-rl` |
| Kırmızı pilotlar, manevralar, NEZ/MAR/DOR | `bvr-pilots` |
| Fizik, füzeler, Session, kayıt | `bvr-sim` |

Kullanıcı için fark: komut ve çıktılar aynı; `actions=` ile aynı müfredat yön + itki ile koşulur; rapordaki BVR sütunları
`monitor.py`'de sabit değil, görevin `episode_metrics`'inden gelir.

---

## 9. Sürümleme, uyum ve açık kaynak

- `bvr-protocol` sürümü (anlamsal sürüm): mesaj şeması ve kayıt spesifikasyonu. Her paket desteklediği aralığı bildirir.
- **Uyum testleri:** `bvr-protocol/examples/` altındaki altın mesajlar ve kayıtlar; Python ve C++ testleri bunları okur/üretir.
  Dallar arası sessiz ayrışma (S2) bu testlerde yakalanır.
- **Eşleşme testleri** (S8): aynı girdiyle C++ ve Python manevralarının ürettiği komut karşılaştırılır (isteğe bağlı).
- Belgeler: her paket için README + üç rehber (§3 `docs/`). Dış kullanıcı için İngilizce sürüm.
- **Lisans kontrolü** (S9): JSBSim (LGPL) ve FlightGear/OPRF kaynaklı model ve veriler (GPL) paketlerin lisansını belirler;
  paylaşımdan önce netleşmeli.

---

## 10. Geçiş sırası

Her adımda sistem çalışır ve bugünkü eğitim aynı sonucu verir (karakterizasyon testleriyle doğrulanır).
**v2 için ayrıca bir şey yazılmaz** (2026-12-11 kullanıcı kararı): protokol doğrudan v3 olarak tanımlanır, sim ve C++ aynı
adımda geçer. v2'nin tek kalıntısı eski kayıtları çeviren dönüştürücüdeki "eski hesap anahtarları" bilgisidir.

| Adım | İş | Durum / bozulma riski |
|---|---|---|
| 0 | Karakterizasyon testleri: sabit tohumla bir C++ koşusu ve RL bölümlerinin mesaj/kayıt çıktısı saklanır | **yapıldı** |
| 1 | `bvr-protocol`: kayıt spesifikasyonu v1 (manifest + kanal şeması), manevra kataloğu, v3 mesaj şeması, uyum testi | **yapıldı** (v2 şeması kaldırıldı) |
| 2 | Kayıt spesifikasyonu v1'in uygulanması: sim ve RL kaydedicisi v1 yazar, görüntüleyici yalnız v1 okur, eski kayıtlar bir kerelik **dönüştürücüyle** çevrilir | **yapıldı** (eski başvuru → dönüştürücü = yeni kaydedici, birebir) |
| 3 | **Session + kontrolcü arayüzü + protokol v3 birlikte**: tek oturum döngüsü (sim `main.py` ve RL `EpisodeRunner` buna geçer); `hello`/`hello_ack`, kontrolcü başına uçak, `flight`/`launch`/`annotations`, `end.outcome`; C++'ta yalnız alıcı/verici, `main.cpp --aircraft`, `World::update` düşman ataması (algoritmaya dokunulmaz) | **yapıldı**: iki C++ süreci v3'le eski tek süreçli koşuyla bit düzeyinde aynı uçuşu, RL aynı gözlem/ödülü üretir. C++ `--operator` kipi 5. adıma kadar devre dışı |
| 4 | Görüntüleyici: Görünüm sekmesi, paneller kanal türlerinden; koddaki sabit anahtar adları kalkar | **yapıldı**: Ayarlar → Görünüm · kanallar, genel Kanallar paneli, ajan kartı ve haritadaki halka/koni kanal türünden; "Hedefe göre" ve karar günlüğü önerilen adlarla (yoksa gizli) |
| 5 | Operatör kontrolcüsü Python'da (S7) | **yapıldı**: `otopilot_agent/operator_pilot.py` (offset, fly_heading eklendi); sim `--controller uçak=tcp|operator|stage:<aşama>|python:<modül:fonksiyon>`; operatör C++'a ya da kurallı pilota karşı uçar |
| 6 | `bvr-pilots` / `rl-kit` / `bvr-rl` ayrımı; eylem uyarlayıcıları (manevra, yön + itki) | 6a **yapıldı**: `packages/bvr-pilots` (Picture, geometri, engagement, profiller, manevralar, kurallı pilotlar, operatör, PilotController); kontrolcü tipleri `bvr_protocol.controller`; RL'de `agent_pilots.py`. 6b **yapıldı**: `common.yaml action_set: maneuvers | turn_throttle` (düz / sol-sağ × 1,5-3-4 g × seyir/askeri, irtifa sabit; manevralar varsayılan). 6c **yapıldı**: `packages/rl-kit` (Task arayüzü, run_curriculum, maskeli politika, süre/ilerleme, konsol kaydı); BVR görevi `otopilot_agent/task.py` (sınav, rapor, karşılaştırma pilotu, bağımsız test, self-play havuzu kancalarda); eski modeller aynı çıktıyla açılır. Kalan: sınav/rapor kodunun (monitor.py, report_html.py) genelleşmesi |
| 7a | Model kontrolcüsü: `--controller uçak=model:<yol.zip>` (donmuş RL modeli bir uçağı uçurur; kayıtta ajanın olasılıkları) | **yapıldı**: `otopilot_agent/bridge/controllers.py:model_controller`; modelin gözlem/eylem boyu action_set ile denetlenir; C++'a, kurallı pilota ve operatöre karşı uçar |
| 7a2 | Gözlem sürümleri: `env/observation.py` OBSERVATION_VERSION (bugün `bvr-gozlem-1`, 114 girdi); eğitim `modeller/model_bilgisi.json` yazar (gözlem sürümü, boyu, action_set, eylem adları); `env/observation_versions/` sürüm kaydı; model kontrolcüsü gözlemi, eylem listesini ve tetik maskesini modelin sürümüyle kurar | **yapıldı** (kullanıcı kararı 2026-12-11) |
| 7b | Simülatör ve görüntüleyici kurulabilir paket (`pyproject`), kökte README | **yapıldı**: düzen `packages/` (bvr-protocol, bvr-sim, bvr-viewer, bvr-pilots, rl-kit) + `projects/` (bvr-rl, otopilot-cpp); bvr-sim ve bvr-rl pyproject; içe aktarma adları aynı (`simulator`, `otopilot_agent`: modeller bu yola bağlı); kayıt kökü `recordings/` ya da `BVR_RECORDINGS`; görüntüleyici uygulama klasörü (pip paketi değil) |
| 7c | Rehberler ve tek dosyalık örnekler: simülatörü kendi kontrolcünle kullan, kaydını görüntüleyicide aç, RL görevi yaz | **yapıldı**: `docs/rehberler/01-03`, `examples/` (kendi_kontrolcum, tcp_istemci, kendi_kaydim, rl_kit_ornek; dördü de çalıştırılarak doğrulandı) |
| 7d | Eski belgelerin temizliği (`MESAJ_PROTOKOLU_V2.md`, `mesaj_sablonlari/`) | **yapıldı**: eski mimari belgelerine "tarihsel" notu, `mesaj_sablonlari/` ve BVRGym örnek betiği kaldırıldı, görüntüleyici belgeleri v1'e göre, kırık bağlantılar düz metin |
| sonra | İsteğe bağlı: sınav/rapor genelleşmesi, C++ uyum testi, operatör manevra listesinin katalogdan gelmesi. Lisans kontrolünü kullanıcı ayrıca yapar | |

Kapsam dışı (sonraki etaplar): sensörler (radar, RWR; protokolde alanlar hazır), 2v2 ve üstü.

---

## 11. Bugünden ne değişecek (dosya düzeyinde)

### RL (`projects/bvr-rl/otopilot_agent`)

| Bugün | Değişince |
|---|---|
| `bridge/session.py`, `bridge/episode_runner.py`, `recording/episode_recorder.py`: kendi tick döngüsü ve kaydı (sim `main.py`'nin kopyası) | Kalkar; `bvr-sim`'in `Session`'ı kullanılır: blue "dışarıdan adımlanan" (eğitimdeki ajan), red Python kontrolcüsü. Aynı süreç, hız aynı. |
| `pilots.py`: `decide(picture) → PilotDecision(komut, atış, state, phase, decision, insight)` | Pilotlar ve mantık aynı; ince bir kontrolcü sarmalayıcısı paketi alır, Picture'ı günceller, pilotu çağırır, sonucu `flight` + `launch` + `annotations` döner. |
| `ModelPilot` (self-play): gözlemi kendi kuruyor | Model kontrolcüsü: aynı ortamın gözlem kodunu kullanır; "operatör RL modeline karşı" da bununla. |
| `combat_env.py` `INSIGHT_COLUMNS` (`agent_prob_*`, `agent_fire_prob`, `agent_value`, `agent_reward_*`, `agent_*_inputs_text`) → `calculations` | Kanal şeması bir kez bildirilir (`p_maneuver` dağılım, `p_fire` yüzde, `value`, `reward.*`, `inputs.*`); değerler `annotations`'a. |
| Kayıtta `state` / `phase` / `decision`; manevra Türkçe eylem adı (`crank sol`) | `state`, `maneuver`, `reason` kanalları; manevra katalog adıyla (`crank`, `side: left`), Türkçe ad etiket. |
| Manifest'te "hesap kaynağı" metni | Manifest'te kontrolcüler (blue: RL modeli / aşama; red: NormalPilot + açıklama). |
| `env/conditions.py`, `reward.py`: iki uçağın Picture'ını koşucudan okuyor | Aynı bilgiyi `Session`'dan okur; mantık aynı. |

Aynı kalan: gözlem, ödül, eylemler, manevralar, aşamalar, eğitim, sınav, rapor, `run.py` kullanımı. `rl-kit` ayrımı ayrı adım (§10/7).
Etkilenen: `calculations.csv` okuyan analiz betikleri (kayıt biçimine uyarlanır). `degerlendirme.csv` / `rapor.txt` eğitimden üretildiği için değişmez.

### Görüntüleyici (`packages/bvr-viewer`)

| Dosya | Bugün | Değişince |
|---|---|---|
| `recordings.py` | Tür/takım/model dosya adından; `read_calculations` türü addan tahmin, iki özel alan | Nesneler `manifest.json`'dan, dosyalar `objects/`; kanallar `annotations/<uçak>.csv` ve şemadan; tahmin ve özel alanlar kalkar |
| `web/app.js`, `scene.js`, `scene2d.js` | Sabit anahtarlar: `radar_range`, `radar_gimbal`, `wez_max_range`, `enemy_in_my_wez`, `threat_*`, `agent_prob_`, `agent_fire_prob` | Çizim kodu kalır, neyi çizeceğini şemadan alır: `cone` → radar konisi, `ring` → WEZ/NEZ/MAR halkası; ajan paneli `distribution` / `percent` / `number` kanallarından |
| `web/decision-log.js` | `phase`, `state`, `decision` sabit | `text` ve `maneuver` kanallarından; manevrasız kontrolcüde o sütun yok |
| Ayarlar (`index.html`) | Birimler, "kayıttan geometri hesapla" | + **Görünüm** sekmesi: kanallar grup ve kontrolcüyle listelenir, aç/kapa, seçim hatırlanır |
| Operatör paneli | Manevra listesi kodda; emir C++'a | Liste katalogdan; emir sim'deki operatör kontrolcüsüne |
| 3B model | Ada göre `f16` / `aim120` / `generic` | Manifest `model_hint` |
| Canlı izleme | Kayıt dosyalarının sonunu okur | Aynı, yeni dosya adlarıyla |
| Eski kayıtlar | — | Bir kerelik dönüştürücü (`kayit_donustur.py`) |

Aynı kalan: harita, 3B sahne, zaman çubuğu, cetvel, birim ayarları, "kayıttan geometri hesapla", genel görünüm.

### Simülatör (bu ikisini etkileyen kısım)

`recorder.py` yeni düzende yazar (`objects/`, `annotations/`, manifest'te nesneler/kontrolcüler/şemalar); `main.py` `Session`
üzerine kurulur (birden çok kontrolcü); protokol v3 (`hello_ack`, `annotations`, sürüm). Fizik, füze, uçuş kontrolü değişmez.
