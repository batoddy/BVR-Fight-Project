"""Eğitim: PPO (Stable-Baselines3) ile L0 kaçış ajanını eğitir.

Akış:
  1. Ayarlar okunur (config/agent.yaml).
  2. Deney klasörü açılır: recordings/agent/<deney>/ (aynı ad varsa durur, üzerine yazmaz).
  3. Eğitim ortamları kurulur: n_envs tane EvasionEnv, her biri ayrı işlemde (çekirdekte) koşar.
  4. Sınav ortamları kurulur: eğitim sırasında belli aralıklarla ajan sabit bir sınav uçar (training/monitor.py).
  5. PPO modeli kurulur, model.learn() ile eğitilir.
     Ajan–ortam döngüsü (env.reset → ağ → env.step → ...) ve ağın güncellenmesi bu tek çağrının içinde döner.
  6. Son model kaydedilir.

Deney klasörü:
  agent.yaml          bu eğitimin ayarlarının kopyası (aynı ayarla tekrar edilebilsin)
  rapor.txt           her sınavın özeti (Not Defteri)
  degerlendirme.csv   sınav uçuşları tek tek (Excel)
  ucuslar/            kaydedilen sınav uçuşları (görüntüleyicide bu klasör seçilir)
  modeller/           best_model.zip (sınavda en iyi), final_model.zip (son), ara/ (ara kopyalar), evaluations.npz (SB3)
  tensorboard/        öğrenme eğrileri. İzlemek için: .venv/Scripts/tensorboard --logdir recordings/agent"""
import shutil

from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import CheckpointCallback
from stable_baselines3.common.env_util import make_vec_env
from stable_baselines3.common.vec_env import SubprocVecEnv

from otopilot_agent.config.settings import SETTINGS_PATH, load_settings
from otopilot_agent.env.evasion_env import EvasionEnv
from otopilot_agent.recording.episode_recorder import RECORDINGS_DIRECTORY
from otopilot_agent.training.monitor import ExamCallback

EXPERIMENTS_DIRECTORY = RECORDINGS_DIRECTORY / "agent"


# Eğitimin tamamı. Ortamlar ayrı işlemlerde koştuğu için iş bitince (hata olsa da) kapatılır.
def train(experiment_name, settings_path=SETTINGS_PATH):
    settings = load_settings(settings_path)
    training = settings.training
    experiment_directory = create_experiment_directory(experiment_name, settings_path)
    training_envs = make_parallel_envs(settings, training.seed)
    exam_envs = make_parallel_envs(settings, training.seed)          # sınav menzilleri sabit listeden: tohum sonucu etkilemez
    try:
        model = create_model(training_envs, training, experiment_directory)
        callbacks = [ExamCallback(exam_envs, settings, experiment_directory),
                     checkpoint_callback(training, experiment_directory)]
        print(f"Eğitim: {experiment_directory} | {training.total_timesteps} karar, {training.n_envs} paralel ortam")
        model.learn(total_timesteps=training.total_timesteps, callback=callbacks, tb_log_name="ppo")
        model.save(experiment_directory / "modeller" / "final_model")
    finally:
        training_envs.close()
        exam_envs.close()


# recordings/agent/<deney>/ klasörünü açar, ayar dosyasının kopyasını içine koyar.
# Klasör varsa hata verir: önceki deneyin sonuçları ezilmez.
def create_experiment_directory(experiment_name, settings_path):
    experiment_directory = EXPERIMENTS_DIRECTORY / experiment_name
    experiment_directory.mkdir(parents=True, exist_ok=False)
    shutil.copy(settings_path, experiment_directory / "agent.yaml")
    return experiment_directory


# n_envs tane ortam, her biri ayrı işlemde (SubprocVecEnv): çekirdekler aynı anda uçuş koşar.
# make_vec_env her ortamı Monitor'la sarar: bölüm ödülü, uzunluğu ve başarı oranı TensorBoard'a buradan gider.
# Ortam i'nin tohumu seed + i.
def make_parallel_envs(settings, seed):
    envs = make_vec_env(EvasionEnv, n_envs=settings.training.n_envs, seed=seed,
                        vec_env_cls=SubprocVecEnv, env_kwargs=dict(settings=settings))
    return envs


# PPO, çok katmanlı (MLP) ağla. Ağın giriş ve çıkış boyunu SB3 ortamdan okur (observation_space 204, action_space [19 manevra, 2 ateş]).
# MLP politikalarında CPU, GPU'dan hızlıdır (SB3 belgesi).
def create_model(envs, training, experiment_directory):
    model = PPO("MlpPolicy", envs,
                learning_rate=training.learning_rate,
                n_steps=training.n_steps,
                batch_size=training.batch_size,
                n_epochs=training.n_epochs,
                gamma=training.gamma,
                ent_coef=training.ent_coef,
                seed=training.seed,
                device="cpu",
                tensorboard_log=str(experiment_directory / "tensorboard"),
                verbose=1)
    return model


# Her checkpoint_interval_steps kararda bir modeli modeller/ara/ altına kaydeder: gelişim adım adım saklanır,
# uzun eğitim yarıda kalırsa da kaybolmaz.
def checkpoint_callback(training, experiment_directory):
    callback = CheckpointCallback(save_freq=max(training.checkpoint_interval_steps // training.n_envs, 1),
                                  save_path=str(experiment_directory / "modeller" / "ara"),
                                  name_prefix="ppo")
    return callback
