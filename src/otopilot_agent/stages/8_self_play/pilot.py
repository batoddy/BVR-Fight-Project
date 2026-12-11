"""8. aşama, self-play: %70 olasılıkla havuzdaki (OTOPILOT_SELFPLAY_POOL) donmuş bir önceki modelle (ModelPilot),
%30 olasılıkla (ya da havuz boşsa) 7. aşamanın doktrinli kırmızısıyla (çapa) dövüşür."""
import json
import os
from pathlib import Path

from otopilot_agent.agent_pilots import ModelPilot
from otopilot_agent.settings import STAGES_DIRECTORY, load_common, load_pilot_module

NORMAL_ENEMY = load_pilot_module(STAGES_DIRECTORY / "7_normal_dusman_genel" / "pilot.py")   # çapa: 7. aşamanın kırmızısı

SELF_PLAY_SHARE = 0.70
FIRE_TIME_LIMIT_S = 600.0


def _load_pool_paths():
    pool_env = os.environ.get("OTOPILOT_SELFPLAY_POOL", "")
    if (not pool_env):
        return []
    pool_file = Path(pool_env)
    if (not pool_file.exists()):
        return []
    try:
        paths = json.loads(pool_file.read_text(encoding="utf-8"))
        return [p for p in paths if Path(p).exists()]
    except (OSError, ValueError):
        return []


def enemy_pilot(rng, exam_flight_index=None):
    pool_paths = _load_pool_paths()
    if (pool_paths and rng.random() < SELF_PLAY_SHARE):
        chosen = pool_paths[int(rng.integers(len(pool_paths)))]
        pilot = ModelPilot(chosen, load_common(), FIRE_TIME_LIMIT_S)
        chosen_path = Path(chosen)
        description = f"self-play ({chosen_path.parent.parent.name}/{chosen_path.stem})"
        return pilot, description
    pilot, description = NORMAL_ENEMY.normal_enemy(rng, exam_flight_index)
    return pilot, f"çapa-{description}"
