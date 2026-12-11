"""Sim'in main.py'sinin kullanabileceği RL projesine özgü kontrolcüler. Sim bu modülü yalnız adla ("modül:fonksiyon")
içe aktarır. Operatör kontrolcüsü pilot paketindedir: bvr_pilots.controller:operator_controller.

  stage_pilot_controller : bir eğitim aşamasının kırmızı pilotu (stages/<aşama>/pilot.py), tohumla; ayarlar: stage, seed
  model_controller       : eğitilmiş donmuş PPO modeli (ModelPilot); ayarlar: path, stage (gözlemdeki zaman payı için;
                           varsayılan common.yaml target_stage). Gözlem sürümü ve eylem biçimi modelin model_bilgisi.json'ından.
"""
from pathlib import Path

import numpy as np

from bvr_pilots.controller import PilotController, new_picture
from otopilot_agent.agent_pilots import ModelPilot, load_frozen_ppo, model_insight_columns
from otopilot_agent.env.actions import ACTION_COUNT, ACTION_SET, ACTION_SETS, FIRE_INDEX
from otopilot_agent.env.observation import observation_size
from otopilot_agent.env.observation_versions import observation_module, version_for_size
from otopilot_agent.model_info import MODEL_INFO_FILE, read_model_info
from otopilot_agent.recording.episode_recorder import agent_annotate, decision_channels
from otopilot_agent.settings import load_common, load_stage


def stage_pilot_controller(aircraft_id, scenario, stage="6_normal_dusman", seed=0):
    pilot, _ = load_stage(stage).enemy_pilot(np.random.default_rng(seed))
    controller = PilotController(aircraft_id, pilot, new_picture(scenario, load_common().missile_slots), is_recording=True)
    return controller


# Modelin gözlem sürümü ve eylem biçimi model_bilgisi.json'dan (aşamanın modeller/ klasörü); dosya yoksa (eski model) gözlem boyu
# bugünkü sürümle tutuyorsa bugünkü sürüm ve bugünkü action_set sayılır. Tetik maskesi de o sürümün indeksleriyle kurulur.
def model_controller(aircraft_id, scenario, path, stage=None):
    common = load_common()
    model_path = Path(path).resolve()
    if (not model_path.is_file()):
        raise ValueError(f"Model dosyası yok: {model_path}")
    model = load_frozen_ppo(str(model_path))
    model_size, model_action_count = model.observation_space.shape[0], int(model.action_space.nvec[0])
    info = read_model_info(model_path)
    if (info is None):
        version, action_set = version_for_size(model_size, model_action_count), ACTION_SET
        if (version is None):
            raise ValueError(f"Model {model_size} girdili ve yanında {MODEL_INFO_FILE} yok; bugünkü gözlem "
                             f"{observation_size(ACTION_COUNT)} girdili. Eski gözlem sürümü env/observation_versions/'a eklenmeli.")
        print(f"Model bilgisi yok ({model_path.name}): gözlem {version}, eylem biçimi {action_set} varsayıldı.", flush=True)
    else:
        version, action_set = info["observation_version"], info["action_set"]
    module = observation_module(version)
    actions = ACTION_SETS[action_set]()
    expected = (module.observation_size(len(actions)), len(actions))
    if ((model_size, model_action_count) != expected):
        raise ValueError(f"Model gözlem/eylem boyu {(model_size, model_action_count)}, {version} + {action_set} ise {expected}.")
    model.policy.masked_logit_index = len(actions) + FIRE_INDEX          # tetik maskesi bu sürümün düzeniyle
    model.policy.mask_observation_index = module.CAN_FIRE_INDEX
    fire_time_limit_s = load_stage(stage or common.target_stage).episode.fire_time_limit_s
    pilot = ModelPilot(model_path, common, fire_time_limit_s, state="MODEL", record_insight=True, actions=actions,
                       observation_module=module)
    columns = model_insight_columns([action_name for action_name, _ in actions])
    controller = PilotController(aircraft_id, pilot, new_picture(scenario, common.missile_slots),
                                 channels=decision_channels(columns), annotate=agent_annotate(columns),
                                 kind="rl", is_recording=True)
    return controller
