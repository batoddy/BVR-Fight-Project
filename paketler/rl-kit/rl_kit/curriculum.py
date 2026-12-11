"""Müfredatlı PPO eğitimi (Stable-Baselines3): aşamaları sırayla eğitir, her aşama bir öncekinin modelinden başlar.
Simülatörü ya da görevi bilmez; görevin (Task) verdiği ortamla, ayarlarla ve kancalarla çalışır.

Akış (run_curriculum):
  1. Deney klasörü açılır: <task.experiments_directory>/<deney>/ (aynı ad varsa durur, üzerine yazmaz); terminal çıktısı
     konsol kaydına da yazılır (eğitim yarıda kesilse de kalır, hata da yazılır).
  2. task.begin_experiment: görevin deney başı işi (ör. değerlendirme ortamları, karşılaştırma koşusu).
  3. Her aşama (train_stage): eğitim ortamları kurulur, model sıfırdan kurulur ya da önceki aşamanın modeli yüklenir,
     model.learn() ile eğitilir, final_model kaydedilir, task.end_stage çağrılır. Sonraki aşama next_stage_model'den başlar.
  4. task.end_experiment: ortamları kapatma vb. (hata olsa da çağrılır).

Aşama klasörü <deney>/<aşama>/: ayarlar/ (task.stage_files kopyası), modeller/ (best_model, final_model, ara/), tensorboard/;
görev aynı klasöre kendi raporlarını yazar.
"""
import datetime
import shutil
import sys
import time
import traceback
from pathlib import Path

import torch
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import CheckpointCallback
from stable_baselines3.common.env_util import make_vec_env
from stable_baselines3.common.vec_env import SubprocVecEnv

from rl_kit.console import ConsoleTee
from rl_kit.text import count_text, duration_text
from rl_kit.timing import ProgressCallback, StageTimer


class Task:
    """rl-kit'in bilmediği her şey. Bir görev bu sınıftan türer ve gerekenleri doldurur.

    Zorunlu:
      experiments_directory : deneylerin kök klasörü (Path)
      env_class             : gymnasium ortamı sınıfı; env_kwargs(stage_name) ile kurulur (ayrı işlemlerde)
      policy_class          : PPO politikası (ör. rl_kit.policy.MaskedMultiDiscretePolicy'nin alt sınıfı)
      load_stage(name)      : .name ve .training (n_envs, seed, total_timesteps, learning_rate, n_steps, batch_size,
                              n_epochs, ent_coef, checkpoint_interval_steps) taşıyan aşama nesnesi
      gamma                 : indirim
    İsteğe bağlı kancalar (varsayılanları bir şey yapmaz):
      policy_kwargs, console_log_name, torch_threads, stage_files(stage) → [kopyalanacak ayar dosyaları],
      begin_experiment(experiment_directory), end_experiment(),
      initialize_new_model(model), configure_model(model, stage),
      stage_callbacks(stage, stage_directory, timer) → [SB3 callback], end_stage(stage, stage_directory, timer),
      after_stage_model(stage, model_path)
    """
    experiments_directory = None
    env_class = None
    policy_class = None
    policy_kwargs = {}
    gamma = 0.99
    console_log_name = "konsol.txt"
    torch_threads = 1

    def load_stage(self, stage_name):
        raise NotImplementedError

    def env_kwargs(self, stage_name):
        return {}

    def stage_files(self, stage):
        return []

    def begin_experiment(self, experiment_directory):
        pass

    def end_experiment(self):
        pass

    def initialize_new_model(self, model):
        pass

    def configure_model(self, model, stage):
        pass

    def stage_callbacks(self, stage, stage_directory, timer):
        return []

    def end_stage(self, stage, stage_directory, timer):
        pass

    def after_stage_model(self, stage, model_path):
        pass


# Müfredatın tamamı. start_model_path: ilk aşamanın başlangıç modeli (None: sıfırdan).
# next_stage_model: sonraki aşamaya geçen model, "final_model" ya da "best_model" (görev kaydediyorsa).
def run_curriculum(task, experiment_name, stage_names, start_model_path=None, next_stage_model="final_model"):
    torch.set_num_threads(task.torch_threads)
    experiment_directory = Path(task.experiments_directory) / experiment_name
    experiment_directory.mkdir(parents=True, exist_ok=False)
    console_file = (experiment_directory / task.console_log_name).open("w", encoding="utf-8")
    original_stdout, original_stderr = sys.stdout, sys.stderr
    sys.stdout = ConsoleTee(original_stdout, console_file)
    sys.stderr = ConsoleTee(original_stderr, console_file)
    print(f"Komut: {' '.join(sys.argv)}  |  başlangıç {datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    experiment_start_time = time.perf_counter()
    try:
        task.begin_experiment(experiment_directory)
        model_path = start_model_path
        for stage_name in stage_names:
            stage = task.load_stage(stage_name)
            model_directory = train_stage(task, stage, experiment_directory, model_path)
            model_path = model_directory / f"{next_stage_model}.zip"
            task.after_stage_model(stage, model_path)
        print(f"Deney {experiment_name} bitti: {duration_text(time.perf_counter() - experiment_start_time)}")
    except BaseException:
        console_file.write(traceback.format_exc())   # hata ekrana Python'dan bir kez basılır; sebebi konsol kaydında da kalsın
        raise
    finally:
        task.end_experiment()
        sys.stdout, sys.stderr = original_stdout, original_stderr
        console_file.close()


# Bir aşamanın eğitimi. Dönüş: aşamanın modeller/ klasörü.
def train_stage(task, stage, experiment_directory, start_model_path):
    timer = StageTimer()
    training = stage.training
    stage_directory = create_stage_directory(task, experiment_directory, stage)
    training_envs = make_parallel_envs(task, stage.name, training.n_envs, training.seed)
    try:
        model = create_model(task, training_envs, stage, stage_directory, start_model_path)
        callbacks = ([ProgressCallback(timer, stage.name, training.total_timesteps)]   # görev callback'lerinden önce (süre dökümü)
                     + list(task.stage_callbacks(stage, stage_directory, timer))
                     + [checkpoint_callback(training, stage_directory)])
        start_text = "sıfırdan" if (start_model_path is None) else str(start_model_path)
        print(f"Aşama {stage.name}: {count_text(training.total_timesteps)} karar, {training.n_envs} paralel ortam,"
              f" başlangıç {start_text}", flush=True)
        model.learn(total_timesteps=training.total_timesteps, callback=callbacks, tb_log_name="ppo")
        model.save(stage_directory / "modeller" / "final_model")
        task.end_stage(stage, stage_directory, timer)
        print(f"Aşama {stage.name} bitti: {timer.summary_text()}", flush=True)
    finally:
        training_envs.close()
    model_directory = stage_directory / "modeller"
    return model_directory


# <deney>/<aşama>/ klasörünü açar, görevin ayar dosyalarını ayarlar/ altına kopyalar (aynı ayarla tekrar edilebilsin).
def create_stage_directory(task, experiment_directory, stage):
    stage_directory = experiment_directory / stage.name
    settings_copy_directory = stage_directory / "ayarlar"
    settings_copy_directory.mkdir(parents=True, exist_ok=False)
    for path in task.stage_files(stage):
        shutil.copy(path, settings_copy_directory / Path(path).name)
    return stage_directory


# env_count tane ortam, her biri ayrı işlemde (SubprocVecEnv). make_vec_env her ortamı Monitor'la sarar.
def make_parallel_envs(task, stage_name, env_count, seed):
    envs = make_vec_env(task.env_class, n_envs=env_count, seed=seed, vec_env_cls=SubprocVecEnv,
                        env_kwargs=task.env_kwargs(stage_name))
    return envs


# PPO, MLP ağla (MLP politikalarında CPU, GPU'dan hızlıdır: SB3 belgesi). start_model_path None: sıfırdan kurulur,
# görev ilk ayarı yapar (initialize_new_model). Verilirse model yüklenir; PPO ayarları bu aşamanın ayarlarından gelir.
def create_model(task, envs, stage, stage_directory, start_model_path):
    training = stage.training
    ppo_settings = dict(learning_rate=training.learning_rate, n_steps=training.n_steps, batch_size=training.batch_size,
                        n_epochs=training.n_epochs, gamma=task.gamma, ent_coef=training.ent_coef)
    tensorboard_directory = str(stage_directory / "tensorboard")
    if (start_model_path is None):
        model = PPO(task.policy_class, envs, seed=training.seed, device="cpu", policy_kwargs=dict(task.policy_kwargs),
                    tensorboard_log=tensorboard_directory, verbose=0, **ppo_settings)
        task.initialize_new_model(model)
    else:
        model = PPO.load(Path(start_model_path), env=envs, device="cpu", custom_objects=ppo_settings,
                         tensorboard_log=tensorboard_directory, verbose=0)   # SB3 tablosu kapalı: ilerleme ProgressCallback'te
        model.set_random_seed(training.seed)
    task.configure_model(model, stage)
    return model


# Her checkpoint_interval_steps kararda bir model modeller/ara/ altına kaydedilir.
def checkpoint_callback(training, stage_directory):
    callback = CheckpointCallback(save_freq=max(training.checkpoint_interval_steps // training.n_envs, 1),
                                  save_path=str(stage_directory / "modeller" / "ara"), name_prefix="ppo")
    return callback
