# Rehber 1: Simülatörü kendi kontrolcünle kullan

Simülatördeki her uçağı bir **kontrolcü** uçurur: C++ otopilot, Python pilotu, RL modeli, insan operatör ya da senin
yazdığın bir şey. Simülatör kontrolcünün ne olduğunu bilmez; her karar anında uçağın paketini verir, karşılığında uçuş
komutu, atış emri ve kayda yazılacak bilgileri alır. İki yol var:

| Yol | Ne zaman | Örnek |
|---|---|---|
| **Aynı süreç** (Python sınıfı) | Hız gerekiyorsa (RL eğitimi, toplu deneme) | [examples/kendi_kontrolcum.py](../../examples/kendi_kontrolcum.py) |
| **TCP** (protokol v3, satır başına JSON) | Başka bir dil, ayrı bir süreç ya da makine | [examples/tcp_istemci.py](../../examples/tcp_istemci.py) |

İki yol da aynı girdiyi ve çıktıyı kullanır; fark yalnız taşımadadır.

## Girdi: uçağın paketi

Her uçak için (şema: [bvr-protocol v3](../../packages/bvr-protocol/bvr_protocol/schemas/v3/message.schema.json)):

| Alan | İçerik |
|---|---|
| `own` | kimlik, takım, sağlık, `kinematics` (lat/lon/alt_m, yaw/pitch/roll, tas_mps, mach, velocity_ned_mps), g, dönüş hızı, yakıt, son uygulanan komut |
| `weapons` | bütün füze slotları: durum (`ready` / `in_flight` / `ended`), güdüm kipi, pitbull, kinematik, sonuç |
| `contacts` | gördüğü uçaklar (sensörler kapalıyken hepsi, gerçek konumla) |
| `warnings` | ona gelen düşman füzeleri |
| `events` | bu adımda olanlar: `launch_accepted`, `missile_pitbull`, `missile_hit`, `hit_received` ... |

## Çıktı

```python
ControllerOutput(
    flight=dict(mode="target", heading_deg=45.0, altitude_m=9000.0, throttle=0.5, g_limit=4.0),   # ya da
           # dict(mode="direct", bank_deg=60.0, g=4.0, throttle=0.5)
    launch=[dict(target_id="red")],              # atış emri; sim ilk hazır füzeyi atar
    annotations=dict(state="ATEŞ", range_nm=18.2),   # kayda yazılır, görüntüleyici gösterir
)
```

Gaz 0..0,5 normal güç, 0,5..1 art yakıcı. `g_limit` 1,5..9.

## Aynı süreçte: Python kontrolcüsü

```python
from bvr_protocol.controller import Controller, ControllerInfo, ControllerOutput

class Kontrolcum(Controller):
    def __init__(self, aircraft_id):
        self.aircraft_ids = (aircraft_id,)

    def start(self, hello, packets):                 # oturum başında bir kez
        return ControllerInfo(name="Kontrolcum", kind="python", decision_every_ticks=12,   # 1 tick = 1/12 s
                              channels={self.aircraft_ids[0]: [dict(key="state", type="text", label="Durum", group="karar")]})

    def decide(self, tick, time_s, packets):         # karar anlarında: {uçak id: paket} → {uçak id: ControllerOutput}
        ...

    def observe(self, tick, time_s, packets):        # isteğe bağlı: her fizik adımından sonra yeni paketler
        ...
```

Çalıştırmak (örnekte tam hâli):

```python
from simulator.session import Session
from simulator.recorder import Recorder
from simulator.scenario import RECORDINGS_DIRECTORY, load_scenario

scenario = load_scenario()                           # ya da kendi senaryo dosyan: load_scenario("benim.yaml")
with Recorder(RECORDINGS_DIRECTORY, scenario=scenario, name="deneme") as recorder:
    result = Session(scenario, {"blue": Kontrolcum("blue"), "red": ...}, recorder=recorder).run()
```

`decision_every_ticks`: aradaki tick'lerde son uçuş komutu sürer, kontrolcü çağrılmaz.

**Hazır Python pilotları** (`bvr-pilots`): kurallı pilotlar ve manevralar paketten Picture kurar; `PilotController` onları
kontrolcüye çevirir:

```python
from bvr_pilots.controller import PilotController, new_picture
from bvr_pilots.maneuvers import Pursuit
from bvr_pilots.pilots import ManeuverPilot
red = PilotController("red", ManeuverPilot(Pursuit("pure")), new_picture(scenario), is_recording=True)
```

**Komut satırından** (simülatörün `main.py`'si): `--controller <uçak>=<tür>`

| Tür | Kontrolcü |
|---|---|
| `tcp` | TCP'den bağlanan istemci (varsayılan) |
| `operator` | görüntüleyiciden uçurulan operatör (`--live` ile) |
| `stage:<aşama>` | RL projesinin bir aşamasının kırmızı pilotu |
| `model:<yol.zip>` | eğitilmiş RL modeli |
| `python:<modül:fonksiyon>` | kendi fabrikan: `fonksiyon(aircraft_id, scenario, **ayarlar) → Controller` (modül içe aktarılabilir olmalı: kurulu ya da `PYTHONPATH`'te) |

## TCP: başka bir dilden

Simülatör sunucudur (`--port`, varsayılan 6000). Satır başına bir JSON: `{"kind", "tick", "data"}`.

```
sim → istemci   hello      {protocol: "3.0", physics_dt_s, tick_s, aircraft: [...], available: [boştaki uçaklar]}
istemci → sim   hello_ack  {protocol: "3.0", controller: {name, kind, version}, aircraft: ["blue"],
                            decision_every_ticks: 1, truth: "all" | "own", annotations: {blue: {channels: [...]}}}
sim → istemci   state      {time_s, aircraft: {id: paket}}          karar anında
istemci → sim   command    {aircraft: [{id, flight, launch, annotations}]}   aynı tick ile
sim → istemci   end        {outcome: {alive: {...}}, reason: "time" | "team_down"}
```

- Bir istemci bir ya da birkaç uçak alabilir; senaryodaki TCP uçaklarının hepsi sahiplenilene kadar sim yeni istemci bekler.
- `truth: "all"`: bütün uçakların paketi gelir; `"own"`: yalnız kendi uçaklarının.
- C++ başvuru uygulaması: [projects/otopilot-cpp/io](../../projects/otopilot-cpp/io) (`main.exe --aircraft blue`).
- Mesajları doğrulamak: `from bvr_protocol import message_errors`.
