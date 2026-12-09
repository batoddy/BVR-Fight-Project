"""Eğitim: müfredatın aşamalarını sırayla PPO (Stable-Baselines3) ile eğitir. Giriş: run.py.

Akış (run_curriculum):
  1. Deney klasörü açılır: recordings/agent/<deney>/ (aynı ad varsa durur, üzerine yazmaz).
  2. Sınav ortamları kurulur (bütün aşamalarda ortak); karşılaştırma pilotu hedef sınavını bir kez uçar.
  3. Her aşama (train_stage): eğitim ortamları kurulur, model sıfırdan kurulur ya da önceki aşamanın modeli yüklenir,
     model.learn() ile eğitilir, son model kaydedilir. Sonraki aşama bu aşamanın modelinden başlar (run.py → NEXT_STAGE_MODEL).

Aşama klasörü recordings/agent/<deney>/<aşama>/:
  ayarlar/            bu aşamanın 4 dosyası + common.yaml'ın kopyası (aynı ayarla tekrar edilebilsin)
  rapor.txt           her sınavın özeti (Not Defteri)
  rapor.html          grafikli rapor (tarayıcı; açıkken dakikada bir yenilenir). Deney klasöründeki rapor.html aşamaları bağlar
  degerlendirme.csv   sınav uçuşları tek tek (Excel)
  ucuslar/            kaydedilen sınav uçuşları (görüntüleyicide bu klasör seçilir)
  modeller/           best_model.zip (aşama sınavında en iyi), final_model.zip (son), ara/ (ara kopyalar)
  tensorboard/        öğrenme eğrileri. İzlemek için: .venv/Scripts/tensorboard --logdir recordings/agent"""
import math
import shutil
from pathlib import Path

import torch
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import CheckpointCallback
from stable_baselines3.common.env_util import make_vec_env
from stable_baselines3.common.vec_env import SubprocVecEnv

from otopilot_agent.env.actions import ACTION_COUNT, FIRE_INDEX
from otopilot_agent.env.combat_env import CombatEnv
from otopilot_agent.recording.episode_recorder import RECORDINGS_DIRECTORY
from otopilot_agent.settings import COMMON_PATH, STAGE_FILES, load_common, load_stage
from otopilot_agent.training.monitor import (ExamCallback, TrainingStatsCallback, exam_flights, exam_summary, percent_text,
                                             run_exam)
from otopilot_agent.training.policy import MaskedActorCriticPolicy

EXPERIMENTS_DIRECTORY = RECORDINGS_DIRECTORY / "agent"
FIRE_START_PROBABILITY = 0.45   # tetik açıkken başlangıç "at" olasılığı: 0. karar sınavında kör atışla erken bitirmez (< %50),
                                # eğitimde 2'li onayla ortalama ~7 kararda (~14 s) atıp vuruş ödülünü ilk güncellemede görür
POLICY_NET_ARCH = dict(pi=[128, 128], vf=[128, 128])
EXAM_SEED = 0


# Müfredatın tamamı: aşamalar sırayla, her biri bir öncekinin modelinden başlar.
# start_model_path: ilk aşamanın başlangıç modeli (None: sıfırdan). next_stage_model: "final_model" ya da "best_model".
# Ortamlar ayrı işlemlerde koştuğu için iş bitince (hata olsa da) kapatılır.
def run_curriculum(experiment_name, stage_names, start_model_path, next_stage_model):
    common = load_common()
    experiment_directory = EXPERIMENTS_DIRECTORY / experiment_name
    experiment_directory.mkdir(parents=True, exist_ok=False)
    exam_envs = make_exam_envs(common, stage_names)
    try:
        baseline_summary = exam_summary(run_exam(exam_envs, exam_flights(common.target_stage, common.target_exam_flights,
                                                                         is_baseline=True), common)[0])
        print(f"Karşılaştırma pilotu hedef sınavında: başarı {percent_text(baseline_summary['success_rate'])}")
        model_path = start_model_path
        for stage_name in stage_names:
            model_directory = train_stage(stage_name, common, experiment_directory, model_path, exam_envs, baseline_summary)
            model_path = model_directory / f"{next_stage_model}.zip"
    finally:
        exam_envs.close()


# Bir aşamanın eğitimi. Dönüş: aşamanın modeller/ klasörü.
def train_stage(stage_name, common, experiment_directory, start_model_path, exam_envs, baseline_summary):
    stage = load_stage(stage_name)
    training = stage.training
    stage_directory = create_stage_directory(experiment_directory, stage)
    training_envs = make_parallel_envs(common, stage_name, training.n_envs, training.seed)
    try:
        model = create_model(training_envs, common, training, stage_directory, start_model_path)
        callbacks = [ExamCallback(exam_envs, common, stage, stage_directory, baseline_summary),
                     TrainingStatsCallback(),
                     checkpoint_callback(training, stage_directory)]
        start_text = "sıfırdan" if (start_model_path is None) else str(start_model_path)
        print(f"Aşama {stage_name}: {training.total_timesteps} karar, {training.n_envs} paralel ortam, başlangıç {start_text}")
        model.learn(total_timesteps=training.total_timesteps, callback=callbacks, tb_log_name="ppo")
        model.save(stage_directory / "modeller" / "final_model")
    finally:
        training_envs.close()
    model_directory = stage_directory / "modeller"
    return model_directory


# recordings/agent/<deney>/<aşama>/ klasörünü açar, aşamanın dosyalarını ve common.yaml'ı ayarlar/ altına kopyalar.
def create_stage_directory(experiment_directory, stage):
    stage_directory = experiment_directory / stage.name
    settings_copy_directory = stage_directory / "ayarlar"
    settings_copy_directory.mkdir(parents=True, exist_ok=False)
    for file_name in STAGE_FILES:
        shutil.copy(stage.directory / file_name, settings_copy_directory / file_name)
    shutil.copy(COMMON_PATH, settings_copy_directory / COMMON_PATH.name)
    return stage_directory


# env_count tane ortam, her biri ayrı işlemde (SubprocVecEnv): çekirdekler aynı anda uçuş koşar.
# make_vec_env her ortamı Monitor'la sarar: bölüm ödülü, uzunluğu ve başarı oranı TensorBoard'a buradan gider.
def make_parallel_envs(common, stage_name, env_count, seed):
    envs = make_vec_env(CombatEnv, n_envs=env_count, seed=seed, vec_env_cls=SubprocVecEnv,
                        env_kwargs=dict(common=common, stage_name=stage_name))
    return envs


# Sınav ortamları: en kalabalık sınav kadar (aşama sınavları ve hedef sınavı). Her sınav uçuşu ayrı ortamda koşar.
def make_exam_envs(common, stage_names):
    env_count = max([common.target_exam_flights] + [load_stage(stage_name).episode.exam_flights for stage_name in stage_names])
    envs = make_parallel_envs(common, common.target_stage, env_count, EXAM_SEED)
    return envs


# PPO, çok katmanlı (MLP) ağla. MLP politikalarında CPU, GPU'dan hızlıdır (SB3 belgesi).
# start_model_path None: sıfırdan kurulur, ateş çıkışı düşük olasılıkla başlatılır.
# Verilirse model yüklenir: ağın ağırlıkları korunur, PPO ayarları bu aşamanın train.yaml'ından gelir.
def create_model(envs, common, training, stage_directory, start_model_path):
    ppo_settings = dict(learning_rate=training.learning_rate, n_steps=training.n_steps, batch_size=training.batch_size,
                        n_epochs=training.n_epochs, gamma=common.gamma, ent_coef=training.ent_coef)
    tensorboard_directory = str(stage_directory / "tensorboard")
    if (start_model_path is None):
        model = PPO(MaskedActorCriticPolicy, envs, seed=training.seed, device="cpu",
                    policy_kwargs=dict(net_arch=POLICY_NET_ARCH), tensorboard_log=tensorboard_directory, verbose=1,
                    **ppo_settings)
        lower_fire_start_probability(model)
    else:
        model = PPO.load(Path(start_model_path), env=envs, device="cpu", custom_objects=ppo_settings,
                         tensorboard_log=tensorboard_directory, verbose=1)
        model.set_random_seed(training.seed)
    model.policy.fire_entropy_scale = training.fire_entropy_scale
    return model


# Ağın ateş çıkışını düşük olasılıkla başlatır: SB3 son katmanı sıfıra yakın kurduğu için başta P(at) = %50 olur.
# "At" puanına ln(p / (1 − p)) eklenince P(at) = p. Çıkış sırası: manevra puanları, sonra [atma, at].
# Yalnız başlangıçtır, ağ eğitimde değiştirir.
def lower_fire_start_probability(model):
    fire_logit_index = ACTION_COUNT + FIRE_INDEX
    fire_bias = math.log(FIRE_START_PROBABILITY / (1.0 - FIRE_START_PROBABILITY))
    with torch.no_grad():
        model.policy.action_net.bias[fire_logit_index] += fire_bias


# Her checkpoint_interval_steps kararda bir modeli modeller/ara/ altına kaydeder: gelişim adım adım saklanır,
# uzun eğitim yarıda kalırsa da kaybolmaz.
def checkpoint_callback(training, stage_directory):
    callback = CheckpointCallback(save_freq=max(training.checkpoint_interval_steps // training.n_envs, 1),
                                  save_path=str(stage_directory / "modeller" / "ara"),
                                  name_prefix="ppo")
    return callback
