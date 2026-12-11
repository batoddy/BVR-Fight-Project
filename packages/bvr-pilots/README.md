# bvr-pilots

Protokol v3 paketinden (`bvr-protocol`) çalışan Python pilot kütüphanesi. Simülatöre kontrolcü olarak bağlanır ya da bir RL
görevinin rakibi olur; RL'ye bağlı değildir.

```python
from bvr_pilots.controller import PilotController, new_picture
from bvr_pilots.pilots import NormalPilot

controller = PilotController("red", NormalPilot(...), new_picture(scenario))   # simulator.session.Session'a verilir
```

Simülatörde komut satırından: `python packages/bvr-sim/simulator/main.py --live --controller red=operator` (operatör,
`bvr_pilots.controller:operator_controller`) ya da `--controller red=python:<modül:fonksiyon>` (kendi fabrikanız).

İçerik ve modüller: `bvr_pilots/__init__.py`. Kırmızı pilotun davranışı: `projects/bvr-rl/otopilot_agent/KIRMIZI_PILOT.md`.
Manevraların C++'tan farkları: `bvr_pilots/maneuvers.py` başı.
