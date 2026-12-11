"""BVR RL görevi: rl-kit'in (paketler/rl-kit) müfredat koşucusuna bu projenin bildiklerini verir.
  ortam            : env/combat_env.py CombatEnv (gözlem, ödül, sonuç, kırmızı pilot)
  aşamalar         : stages/<aşama>/ (scenario, episode, train, pilot) + common.yaml
  politika         : tetik maskeli PPO (training/policy.py)
  deney başı       : sınav ortamları, karşılaştırma pilotunun hedef sınavı, self-play havuzu
  aşama boyunca    : sınavlar, en iyi model, rapor.txt / rapor.html / degerlendirme.csv, TensorBoard (training/monitor.py)
  aşama sonu       : bağımsız test, süre dökümünün rapor.txt'ye eklenmesi; self-play aşamalarının modeli havuza girer
"""
import math
import os
import time

import torch
from stable_baselines3 import PPO

from otopilot_agent.env.actions import ACTION_COUNT, FIRE_INDEX
from otopilot_agent.env.combat_env import CombatEnv
from otopilot_agent.model_info import write_model_info
from otopilot_agent.recording.episode_recorder import RECORDINGS_DIRECTORY
from otopilot_agent.settings import COMMON_PATH, STAGE_FILES, load_common, load_stage
from otopilot_agent.training.monitor import (ExamCallback, TrainingStatsCallback, append_self_play_pool, exam_flights,
                                             exam_summary, percent_text, run_exam, run_independent_test)
from otopilot_agent.training.policy import MaskedActorCriticPolicy
from rl_kit.curriculum import Task, make_parallel_envs

EXPERIMENTS_DIRECTORY = RECORDINGS_DIRECTORY / "agent"
FIRE_START_PROBABILITY = 0.45   # tetik açıkken başlangıç "at" olasılığı: 0. karar sınavında kör atışla erken bitirmez (< %50),
                                # eğitimde 2'li onayla ortalama ~7 kararda (~14 s) atıp vuruş ödülünü ilk güncellemede görür
POLICY_NET_ARCH = dict(pi=[256, 256], vf=[256, 256])
EXAM_SEED = 0
SELF_PLAY_POOL_STAGES = ("7_normal_dusman_genel", "8_self_play")   # havuza yalnız bunların modelleri girer (erkenler zayıf rakip)
SELF_PLAY_POOL_ENV = "OTOPILOT_SELFPLAY_POOL"                     # 8. aşamanın pilot.py'si havuzu bu yoldan okur
TORCH_THREADS = 1                   # ana işlemde torch iş parçacığı: ağ küçük, çok iş parçacığı hızlandırmıyor,
                                    # çekirdekleri simülasyon işçilerinden çalıyor (14'te adım başı 11.8 ms, 1'de 0.8 ms)


class BvrTask(Task):
    experiments_directory = EXPERIMENTS_DIRECTORY
    env_class = CombatEnv
    policy_class = MaskedActorCriticPolicy
    policy_kwargs = dict(net_arch=POLICY_NET_ARCH)
    torch_threads = TORCH_THREADS

    def __init__(self, stage_names):
        self.common = load_common()
        self.gamma = self.common.gamma
        self.stage_names = list(stage_names)
        self.exam_envs = None
        self.baseline_summary = None
        self.self_play_pool_path = None
        self.exam_callback = None

    def load_stage(self, stage_name):
        return load_stage(stage_name)

    def env_kwargs(self, stage_name):
        return dict(common=self.common, stage_name=stage_name)

    def stage_files(self, stage):
        return [stage.directory / file_name for file_name in STAGE_FILES] + [COMMON_PATH]

    # Sınav ortamları (bütün aşamalarda ortak) ve karşılaştırma pilotunun hedef sınavı; self-play havuzunun yolu.
    def begin_experiment(self, experiment_directory):
        self.self_play_pool_path = experiment_directory / "self_play_pool.json"
        os.environ[SELF_PLAY_POOL_ENV] = str(self.self_play_pool_path.resolve())
        self.exam_envs = self.make_exam_envs()
        baseline_flights = exam_flights(self.common.target_stage, self.common.target_exam_flights, is_baseline=True)
        self.baseline_summary = exam_summary(run_exam(self.exam_envs, baseline_flights, self.common)[0])
        print(f"Karşılaştırma pilotu hedef sınavında: başarı {percent_text(self.baseline_summary['success_rate'])}")

    def end_experiment(self):
        if (self.exam_envs is not None):
            self.exam_envs.close()
            self.exam_envs = None

    # Sınav ortamları: en kalabalık sınav kadar (aşama sınavları ve hedef sınavı), en çok eğitimdeki paralel ortam sayısı kadar.
    # Her sınav uçuşu ayrı ortamda koşar; uçuş ortamdan fazlaysa partiler hâlinde (run_exam).
    def make_exam_envs(self):
        flight_count = max([self.common.target_exam_flights]
                           + [load_stage(stage_name).episode.exam_flights for stage_name in self.stage_names])
        env_count = min(flight_count, self.common.training_defaults["n_envs"])
        envs = make_parallel_envs(self, self.common.target_stage, env_count, EXAM_SEED)
        return envs

    # Ağın ateş çıkışını düşük olasılıkla başlatır: SB3 son katmanı sıfıra yakın kurduğu için başta P(at) = %50 olur.
    # "At" puanına ln(p / (1 − p)) eklenince P(at) = p. Çıkış sırası: manevra puanları, sonra [atma, at]. Yalnız başlangıçtır.
    def initialize_new_model(self, model):
        fire_logit_index = ACTION_COUNT + FIRE_INDEX
        fire_bias = math.log(FIRE_START_PROBABILITY / (1.0 - FIRE_START_PROBABILITY))
        with torch.no_grad():
            model.policy.action_net.bias[fire_logit_index] += fire_bias

    def configure_model(self, model, stage):
        model.policy.fire_entropy_scale = stage.training.fire_entropy_scale

    def stage_callbacks(self, stage, stage_directory, timer):
        write_model_info(stage_directory / "modeller")      # model kontrolcüsü gözlem sürümünü ve eylem biçimini buradan okur
        self.exam_callback = ExamCallback(self.exam_envs, self.common, stage, stage_directory, self.baseline_summary, timer,
                                          self.self_play_pool_path)
        return [self.exam_callback, TrainingStatsCallback()]

    # Bağımsız test (best_model, farklı tohumlu uçuşlar) ve süre dökümünün rapor.txt'nin sonuna eklenmesi.
    def end_stage(self, stage, stage_directory, timer):
        best_model_zip = stage_directory / "modeller" / "best_model.zip"
        if (best_model_zip.exists() and self.common.test_exam_flights > 0):
            test_start_time = time.perf_counter()
            best_model = PPO.load(best_model_zip, device="cpu")
            run_independent_test(self.exam_envs, self.common, stage, stage_directory, best_model,
                                 self.exam_callback.best_model_timestep or 0)
            timer.exam_s += time.perf_counter() - test_start_time
        with (stage_directory / "rapor.txt").open("a", encoding="utf-8") as file:
            file.write(f"\nAşama {stage.name} bitti: {timer.summary_text()}\n")

    def after_stage_model(self, stage, model_path):
        if (stage.name in SELF_PLAY_POOL_STAGES):
            append_self_play_pool(self.self_play_pool_path, model_path)
