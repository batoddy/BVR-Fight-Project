"""Ayarları okur: common.yaml (aşamalar arası sabit) ve stages/<aşama>/ (her aşamanın 4 dosyası).
Bir aşama klasörü:
  scenario.yaml  sim senaryosu (sim'in kendi biçimi: başlangıç konumları, mühimmat)
  episode.yaml   bölümün örneklenmesi, süre sınırı, sınav uçuşları, önceki aşamalardan karışım
  train.yaml     karar sayısı, paralel ortam, PPO ayarları, sınav aralığı
  pilot.py       kırmızının pilotu: enemy_pilot(rng) → (pilot, rapor için açıklama)"""
import functools
import importlib.util
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from simulator.scenario import load_scenario

PACKAGE_DIRECTORY = Path(__file__).resolve().parent
COMMON_PATH = PACKAGE_DIRECTORY / "common.yaml"
STAGES_DIRECTORY = PACKAGE_DIRECTORY / "stages"
STAGE_FILES = ("scenario.yaml", "episode.yaml", "train.yaml", "pilot.py")


@dataclass(frozen=True)
class RewardSettings:
    hit: float
    enemy_down: float
    no_kill: float
    miss: float
    launch: float
    aligned_launch: float
    misaligned_launch: float
    aligned_launch_ata_deg: float
    pitbull: float
    datalink: float
    datalink_lost: float
    retreat: float
    idle_step: float
    maneuver_switch: float


@dataclass(frozen=True)
class CommonSettings:
    agent_id: str
    enemy_id: str
    missile_slots: int
    decision_ticks: int
    fire_cooldown_s: float
    fire_confirm_steps: int
    gamma: float
    target_stage: str
    target_exam_flights: int
    test_exam_flights: int
    reward: RewardSettings
    action_set: str = "maneuvers"                # env/actions.py ACTION_SETS: maneuvers / turn_throttle
    episode_defaults: dict = field(default_factory=dict)
    training_defaults: dict = field(default_factory=dict)


# Bölümün örneklenmesi. Bant [en az, en çok]: her bölümde aralıktan düzgün seçilir; [x, x] sabit demek.
# İrtifa ve hız bandı verilmezse (None) scenario.yaml'daki değer kalır.
@dataclass(frozen=True)
class EpisodeSettings:
    start_range_nm: list                         # kırmızı mavinin tam kuzeyine bu menzilde konur
    fire_time_limit_s: float                     # bu süre dolunca (havada füze yoksa) bölüm biter
    exam_flights: int                            # aşama sınavının uçuş sayısı; başlangıç menzilleri banda eşit dağılır
    success_outcomes: list                       # başarı sayılan bölüm sonuçları, ör. [düşürdü] ya da [kaçtı, düşürdü]
    agent_heading_offset_deg: list = (0.0, 0.0)  # mavinin burnu kırmızıya bakan yönden bu kadar sapık başlar (+ sağa)
    enemy_heading_offset_deg: list = (0.0, 0.0)  # kırmızının burnu maviye bakan yönden bu kadar sapık başlar
    agent_altitude_ft: list | None = None
    enemy_altitude_ft: list | None = None
    agent_speed_kt: list | None = None
    enemy_speed_kt: list | None = None
    enemy_missiles: list | None = None           # kırmızının füze sayısı [en az, en çok] (tam sayı); None: scenario.yaml'daki
    mix: dict = field(default_factory=dict)      # {önceki aşama: oran}: eğitim bölümlerinin bu oranı o aşamadan gelir


@dataclass(frozen=True)
class TrainingSettings:
    total_timesteps: int
    n_envs: int
    seed: int
    learning_rate: float
    n_steps: int
    batch_size: int
    n_epochs: int
    ent_coef: float
    fire_entropy_scale: float                    # ateş kafasının entropi teşviki, manevranınkine göre (0: yok, 1: eşit)
    eval_interval_steps: int
    early_stop_success: float                    # aşama sınavında bu başarı oranı ve üstü geçer sayılır
    early_stop_exams: int                        # arka arkaya bu kadar geçen sınav (0. karar sınavı hariç) → aşama biter
    checkpoint_interval_steps: int
    record_exam_flights: bool                    # aşama sınavının uçuşları ucuslar/ altına kaydedilsin mi


@dataclass(frozen=True)
class Stage:
    name: str
    directory: Path
    scenario: dict                               # sim biçiminde senaryo (simulator.scenario.load_scenario)
    episode: EpisodeSettings
    training: TrainingSettings
    enemy_pilot: object                          # pilot.py → enemy_pilot(rng)


def load_common(path=COMMON_PATH):
    data = read_yaml(path)
    common = CommonSettings(**{**data, "reward": RewardSettings(**data["reward"])})
    return common


# Aşamayı klasöründen okur: common.yaml'daki varsayılanların üstüne aşamanın episode.yaml ve train.yaml alanlarını yazar.
# Aynı işlemde bir kez okunur (ortam her bölümde yeniden sormaz).
@functools.cache
def load_stage(stage_name):
    common = load_common()
    directory = STAGES_DIRECTORY / stage_name
    episode_data = {**common.episode_defaults, **(read_yaml(directory / "episode.yaml") or {})}
    training_data = {**common.training_defaults, **(read_yaml(directory / "train.yaml") or {})}
    stage = Stage(name=stage_name,
                  directory=directory,
                  scenario=load_scenario(directory / "scenario.yaml"),
                  episode=EpisodeSettings(**episode_data),
                  training=TrainingSettings(**training_data),
                  enemy_pilot=load_pilot_module(directory / "pilot.py").enemy_pilot)
    return stage


def read_yaml(path):
    with Path(path).open(encoding="utf-8") as file:
        data = yaml.safe_load(file)
    return data


# pilot.py'yi dosya yolundan modül olarak yükler (aşama klasör adları rakamla başladığı için import edilemez).
def load_pilot_module(path):
    spec = importlib.util.spec_from_file_location(f"stage_pilot_{path.parent.name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
