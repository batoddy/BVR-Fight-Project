# rl-kit

Müfredatlı PPO eğitim çerçevesi (Stable-Baselines3). Simülatörü ya da görevi bilmez: bir **görev** (`rl_kit.curriculum.Task`)
ortamı, aşamaları ve kancaları verir; rl-kit aşamaları sırayla eğitir, modeli bir aşamadan ötekine taşır, ara modelleri,
TensorBoard'u, süre dökümünü ve terminalin konsol kaydını yazar.

```python
from rl_kit.curriculum import Task, run_curriculum
from rl_kit.policy import MaskedMultiDiscretePolicy

class MyTask(Task):
    experiments_directory = Path("deneyler")
    env_class = MyEnv                       # gymnasium ortamı; env_kwargs(stage_name) ile kurulur
    policy_class = MaskedMultiDiscretePolicy
    def load_stage(self, name): ...         # .name ve .training (n_envs, seed, total_timesteps, PPO ayarları)

run_curriculum(MyTask(), "deney_1", ["kolay", "zor"])
```

Değerlendirme, rapor ve en iyi modelin seçimi görevin işidir (`stage_callbacks`, `end_stage`). Örnek görev:
`projects/bvr-rl/otopilot_agent/task.py` (BVR: sınavlar, rapor, karşılaştırma pilotu, self-play havuzu).

Eylem maskesi: `MaskedMultiDiscretePolicy` alt sınıfında `masked_logit_index` (çıkış sırasındaki seçenek) ve
`mask_observation_index` (seçeneği açan gözlem girdisi) verilir. SB3 politika sınıfının modül yolunu modele yazdığı için
görevin alt sınıfı taşınmamalıdır (eski modeller açılmaz).
