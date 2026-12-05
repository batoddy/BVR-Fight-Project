"""config/agent.yaml'ı okur. Deney ayarları tek yerde durur; diğer dosyalar bunları parametre olarak alır."""
from dataclasses import dataclass
from pathlib import Path

import yaml

CONFIG_DIRECTORY = Path(__file__).resolve().parent
SETTINGS_PATH = CONFIG_DIRECTORY / "agent.yaml"


# Bir bölümün kuruluşu ve bitişi (agent.yaml → episode).
@dataclass(frozen=True)
class EpisodeSettings:
    scenario_path: Path
    agent_id: str
    enemy_id: str
    max_missile_slots: int
    decision_ticks: int
    start_range_nm: float
    fire_range_band_nm: tuple
    fire_time_limit_s: float


# Bölüm sonu ödülleri (agent.yaml → reward).
@dataclass(frozen=True)
class RewardSettings:
    survived: float
    hit: float
    enemy_down: float


# PPO eğitimi ve izleme aralıkları (agent.yaml → training). Aralıklar toplam karar sayısıyla.
@dataclass(frozen=True)
class TrainingSettings:
    total_timesteps: int
    n_envs: int
    seed: int
    learning_rate: float
    n_steps: int
    batch_size: int
    n_epochs: int
    gamma: float
    ent_coef: float
    eval_interval_steps: int
    eval_episodes: int
    checkpoint_interval_steps: int
    exam_recorded_ranges_nm: tuple


@dataclass(frozen=True)
class AgentSettings:
    episode: EpisodeSettings
    reward: RewardSettings
    training: TrainingSettings


# Ayar dosyasını okur. Senaryo yolu config/ klasörüne göre çözülür.
def load_settings(path=SETTINGS_PATH):
    with Path(path).open(encoding="utf-8") as file:
        data = yaml.safe_load(file)
    episode = data["episode"]
    reward = data["reward"]
    training = data["training"]
    settings = AgentSettings(
        episode=EpisodeSettings(scenario_path=CONFIG_DIRECTORY / episode["scenario"],
                                agent_id=episode["agent_id"],
                                enemy_id=episode["enemy_id"],
                                max_missile_slots=int(episode["max_missile_slots"]),
                                decision_ticks=int(episode["decision_ticks"]),
                                start_range_nm=float(episode["start_range_nm"]),
                                fire_range_band_nm=tuple(float(value) for value in episode["fire_range_band_nm"]),
                                fire_time_limit_s=float(episode["fire_time_limit_s"])),
        reward=RewardSettings(survived=float(reward["survived"]),
                              hit=float(reward["hit"]),
                              enemy_down=float(reward["enemy_down"])),
        training=TrainingSettings(total_timesteps=int(training["total_timesteps"]),
                                  n_envs=int(training["n_envs"]),
                                  seed=int(training["seed"]),
                                  learning_rate=float(training["learning_rate"]),
                                  n_steps=int(training["n_steps"]),
                                  batch_size=int(training["batch_size"]),
                                  n_epochs=int(training["n_epochs"]),
                                  gamma=float(training["gamma"]),
                                  ent_coef=float(training["ent_coef"]),
                                  eval_interval_steps=int(training["eval_interval_steps"]),
                                  eval_episodes=int(training["eval_episodes"]),
                                  checkpoint_interval_steps=int(training["checkpoint_interval_steps"]),
                                  exam_recorded_ranges_nm=tuple(float(value) for value in training["exam_recorded_ranges_nm"])))
    return settings
