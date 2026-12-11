# Rehber 3: RL görevi yaz

`rl-kit` müfredatlı PPO eğitim çerçevesidir (Stable-Baselines3). Simülatörü ya da görevi bilmez; bir **görev** ortamı,
aşamaları ve kancaları verir. İki örnek:

- Oyuncak görev: [examples/rl_kit_ornek.py](../../examples/rl_kit_ornek.py) (bir doğru üzerinde hedefe yürü, maskeli "zıpla").
- Bu projenin BVR görevi: [projects/bvr-rl/otopilot_agent/task.py](../../projects/bvr-rl/otopilot_agent/task.py).

```powershell
.venv\Scripts\python.exe examples\rl_kit_ornek.py deneme      # → recordings\rl_kit_ornek\deneme\kolay, zor
```

## Görev

```python
from rl_kit.curriculum import Task, run_curriculum

class MyTask(Task):
    experiments_directory = Path("recordings/benim")    # deney klasörlerinin kökü
    env_class = MyEnv                                    # gymnasium ortamı; ayrı işlemlerde env_kwargs(stage_name) ile kurulur
    policy_class = "MlpPolicy"                           # ya da maskeli politika (aşağıda)
    policy_kwargs = dict(net_arch=dict(pi=[64, 64], vf=[64, 64]))
    gamma = 0.99

    def load_stage(self, stage_name):                    # .name ve .training taşıyan nesne
        ...
    def env_kwargs(self, stage_name):
        return dict(...)

if __name__ == "__main__":                               # Windows: ortamlar ayrı işlemde, koruma şart
    run_curriculum(MyTask(), "deney_1", ["kolay", "zor"], start_model_path=None, next_stage_model="final_model")
```

`stage.training` alanları: `n_envs`, `seed`, `total_timesteps`, `learning_rate`, `n_steps`, `batch_size`, `n_epochs`,
`ent_coef`, `checkpoint_interval_steps`.

İsteğe bağlı kancalar (varsayılanları bir şey yapmaz):

| Kanca | Ne zaman | BVR görevinde |
|---|---|---|
| `stage_files(stage)` | aşama başında, `ayarlar/`'a kopyalanacak dosyalar | aşamanın 4 dosyası + common.yaml |
| `begin_experiment(klasör)` / `end_experiment()` | deney başı / sonu | sınav ortamları, karşılaştırma pilotu |
| `initialize_new_model(model)` | sıfırdan kurulan modele bir kez | ateş çıkışını düşük olasılıkla başlatma |
| `configure_model(model, stage)` | her aşamada | ateş entropi çarpanı |
| `stage_callbacks(stage, klasör, timer)` | eğitim sırasında | sınavlar, en iyi model, rapor, TensorBoard |
| `end_stage(stage, klasör, timer)` | aşama sonu | bağımsız test |
| `after_stage_model(stage, model_yolu)` | sonraki aşamaya geçmeden | self-play havuzu |

Çıktı: `<kök>/<deney>/konsol.txt` (terminalin kopyası), `<aşama>/ayarlar/`, `<aşama>/modeller/` (`final_model.zip`, `ara/`),
`<aşama>/tensorboard/`. Değerlendirme ve en iyi model seçimi görevin işidir.

## Eylem maskesi

Bir eylem seçeneği gözlemdeki bir girdiye göre kapatılabilir (BVR'de "at", tetik kilitliyken):

```python
from rl_kit.policy import MaskedMultiDiscretePolicy

class MyPolicy(MaskedMultiDiscretePolicy):
    masked_logit_index = 4         # çıkış sırasında seçenek (başlıkların seçenekleri art arda: [sol, dur, sağ] + [hayır, evet])
    mask_observation_index = 2     # bu girdi < 0.5 iken seçenek kapalı
```

SB3 politika sınıfının modül yolunu modele yazar: sınıfı başka bir modüle taşımak eski modellerin açılmasını bozar.

## BVR görevine aşama eklemek

`projects/bvr-rl/otopilot_agent/stages/<aşama>/`:

| Dosya | İçerik |
|---|---|
| `scenario.yaml` | simülatör senaryosu (uçaklar, füzeler) |
| `episode.yaml` | bölüm bantları: başlangıç menzili, yönler, irtifa/hız, süre sınırı, sınav uçuşu, başarı sonuçları |
| `train.yaml` | PPO ve sınav ayarları (ortak varsayılanlar `common.yaml`'da) |
| `pilot.py` | `enemy_pilot(rng, exam_flight_index=None) → (pilot, açıklama)`: kırmızının pilotu (`bvr-pilots` ya da `ModelPilot`) |

Aşama sırası ve başlangıç modeli `run.py`'de. Eylem biçimi `common.yaml`'da `action_set: maneuvers | turn_throttle`.

**Gözlem değişince:** `env/observation.py`'deki `OBSERVATION_VERSION`'ı değiştir. Eski sürümle eğitilmiş modeller açılsın
istiyorsan değiştirmeden önceki dosyayı `env/observation_versions/`'a ekle. Eğitim her aşamanın `modeller/` klasörüne
`model_bilgisi.json` yazar; model kontrolcüsü (`--controller red=model:<zip>`) modeli bununla açar.
