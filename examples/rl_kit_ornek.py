"""Örnek: rl-kit ile müfredatlı eğitim, BVR'den bağımsız bir oyuncak görevle. Rehber: docs/rehberler/03_rl_gorevi.md

Görev: ajan bir doğru üzerinde hedefe yürür (sol / dur / sağ). İkinci eylem başlığı "zıpla": yalnız hedefe 1 birimden
yakınken açık (gözlemdeki 2. girdi); açıkken zıplarsa bölüm başarıyla biter. Maskeli politika kapalıyken zıplamayı hiç seçmez.
Müfredat: "kolay" (hedef 3 birim uzakta) → "zor" (hedef 8 birim uzakta); ikinci aşama birincinin modelinden başlar.

    .venv\\Scripts\\python.exe examples\\rl_kit_ornek.py          → recordings\\rl_kit_ornek\\<deney>\\
"""
import sys
from dataclasses import dataclass
from types import SimpleNamespace

import gymnasium as gym
import numpy as np

from rl_kit.curriculum import Task, run_curriculum
from rl_kit.policy import MaskedMultiDiscretePolicy
from simulator.scenario import RECORDINGS_DIRECTORY

STAGE_DISTANCES = {"kolay": 3.0, "zor": 8.0}
MAX_STEPS = 40


class LineEnv(gym.Env):
    """Gözlem: [hedefe uzaklık (işaretli, /10), adım payı, zıplama açık mı (0/1)]. Eylem: [hareket 0 sol/1 dur/2 sağ, zıpla 0/1]."""

    def __init__(self, distance):
        self.distance = distance
        self.observation_space = gym.spaces.Box(-np.inf, np.inf, shape=(3,), dtype=np.float32)
        self.action_space = gym.spaces.MultiDiscrete([3, 2])
        self.position = 0.0
        self.steps = 0

    def observation(self):
        offset = self.distance - self.position
        return np.array([offset / 10.0, self.steps / MAX_STEPS, float(abs(offset) < 1.0)], dtype=np.float32)

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        self.position, self.steps = 0.0, 0
        return self.observation(), {}

    def step(self, action):
        self.position += float(action[0]) - 1.0
        self.steps += 1
        can_jump = (abs(self.distance - self.position) < 1.0)
        is_success = (can_jump and int(action[1]) == 1)
        reward = 1.0 if (is_success) else -0.01
        return self.observation(), reward, is_success, self.steps >= MAX_STEPS, dict(is_success=is_success)


class JumpMaskedPolicy(MaskedMultiDiscretePolicy):
    masked_logit_index = 3 + 1        # çıkış sırası: [sol, dur, sağ] + [zıplama, zıpla] → "zıpla" 4.
    mask_observation_index = 2        # gözlemdeki "zıplama açık mı"


@dataclass
class TrainingSettings:
    n_envs: int = 2
    seed: int = 0
    total_timesteps: int = 8192
    learning_rate: float = 3e-4
    n_steps: int = 256
    batch_size: int = 64
    n_epochs: int = 5
    ent_coef: float = 0.01
    checkpoint_interval_steps: int = 4096


class LineTask(Task):
    experiments_directory = RECORDINGS_DIRECTORY / "rl_kit_ornek"
    env_class = LineEnv
    policy_class = JumpMaskedPolicy
    policy_kwargs = dict(net_arch=dict(pi=[32], vf=[32]))
    gamma = 0.99

    def load_stage(self, stage_name):
        return SimpleNamespace(name=stage_name, training=TrainingSettings())

    def env_kwargs(self, stage_name):
        return dict(distance=STAGE_DISTANCES[stage_name])

    # Aşama sonu değerlendirmesi: modelin deterministik kararlarıyla 20 bölümde başarı oranı.
    def end_stage(self, stage, stage_directory, timer):
        from stable_baselines3 import PPO
        model = PPO.load(stage_directory / "modeller" / "final_model.zip", device="cpu")
        environment = LineEnv(STAGE_DISTANCES[stage.name])
        successes = 0
        for episode in range(20):
            observation, _ = environment.reset(seed=episode)
            is_done = False
            info = {}
            while (not is_done):
                action, _ = model.predict(observation, deterministic=True)
                observation, _, terminated, truncated, info = environment.step(action)
                is_done = (terminated or truncated)
            successes += int(info.get("is_success", False))
        print(f"Aşama {stage.name}: değerlendirmede başarı {successes}/20")


if __name__ == "__main__":
    experiment = sys.argv[1] if (len(sys.argv) > 1) else "deneme"
    run_curriculum(LineTask(), experiment, ["kolay", "zor"])
