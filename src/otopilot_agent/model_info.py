"""Model bilgisi: eğitilen modellerin yanına (aşamanın modeller/ klasörü) yazılan model_bilgisi.json. Model kontrolcüsü
modeli açarken hangi gözlem sürümüyle ve hangi eylem biçimiyle besleneceğini buradan okur.
  {observation_version, observation_size, action_set, action_names}
"""
import json
from pathlib import Path

from otopilot_agent.env.actions import ACTION_NAMES, ACTION_SET
from otopilot_agent.env.observation import OBSERVATION_VERSION, observation_size

MODEL_INFO_FILE = "model_bilgisi.json"


def write_model_info(model_directory):
    model_directory = Path(model_directory)
    model_directory.mkdir(parents=True, exist_ok=True)
    info = dict(observation_version=OBSERVATION_VERSION, observation_size=observation_size(len(ACTION_NAMES)),
                action_set=ACTION_SET, action_names=list(ACTION_NAMES))
    (model_directory / MODEL_INFO_FILE).write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    return info


# Modelin klasöründeki bilgi (yoksa None: bu özellikten önce eğitilmiş model). Ara modeller (modeller/ara/) bir üst klasöre bakar.
def read_model_info(model_path):
    model_path = Path(model_path)
    candidates = [model_path.parent / MODEL_INFO_FILE, model_path.parent.parent / MODEL_INFO_FILE]
    found = next((path for path in candidates if (path.is_file())), None)
    info = json.loads(found.read_text(encoding="utf-8")) if (found is not None) else None
    return info
