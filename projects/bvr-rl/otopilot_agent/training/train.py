"""Eğitim: müfredatın aşamalarını sırayla PPO ile eğitir. Giriş: run.py.

Eğitim döngüsü genel çerçevededir (packages/rl-kit, rl_kit.curriculum); bu projenin bildikleri BVR görevindedir
(otopilot_agent/task.py: ortam, aşamalar, tetik maskeli politika, sınavlar, rapor, self-play havuzu).

Deney klasörü recordings/agent/<deney>/: konsol.txt (terminal çıktısının kopyası), self_play_pool.json, rapor.html.
Aşama klasörü recordings/agent/<deney>/<aşama>/:
  ayarlar/            bu aşamanın 4 dosyası + common.yaml'ın kopyası (aynı ayarla tekrar edilebilsin)
  rapor.txt           her sınavın özeti (Not Defteri)
  rapor.html          grafikli rapor (tarayıcı; açıkken dakikada bir yenilenir). Deney klasöründeki rapor.html aşamaları bağlar
  degerlendirme.csv   sınav uçuşları tek tek (Excel)
  ucuslar/            kaydedilen sınav uçuşları (görüntüleyicide bu klasör seçilir)
  modeller/           best_model.zip (aşama sınavında en iyi), final_model.zip (son), ara/ (ara kopyalar)
  tensorboard/        öğrenme eğrileri. İzlemek için: .venv/Scripts/tensorboard --logdir recordings/agent"""
from otopilot_agent.task import BvrTask
from rl_kit import curriculum


# Müfredatın tamamı: aşamalar sırayla, her biri bir öncekinin modelinden başlar.
# start_model_path: ilk aşamanın başlangıç modeli (None: sıfırdan). next_stage_model: "final_model" ya da "best_model".
def run_curriculum(experiment_name, stage_names, start_model_path, next_stage_model):
    curriculum.run_curriculum(BvrTask(stage_names), experiment_name, stage_names, start_model_path, next_stage_model)
