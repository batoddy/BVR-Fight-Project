"""Bölüm başlangıcı örnekleyici: config/scenario.yaml'ı temel alır, her bölümde rastgele seçilen değerleri üstüne yazar.
L0: yalnız rakibin atış menzili değişir. Açı, irtifa ve hız scenario.yaml'daki gibi kalır.
Bölüm start_range_nm'den başlar: rakip ajandan o kadar uzağa, tam kuzeyine konur; atıştan önceki uçuş da bölümün parçası.
Ayarlar config/agent.yaml → episode."""
import copy
import math
from dataclasses import dataclass

from otopilot_agent.bridge.geometry import EARTH_RADIUS_NM


@dataclass
class EpisodeSetup:
    scenario: dict          # sim biçiminde senaryo: EpisodeRunner'a gider
    fire_range_nm: float    # bu bölümde rakibin atış menzili: ShooterPilot'a gider


# Bir bölüm örnekler. rng: numpy Generator; ortam reset(seed) ile tohumlar, aynı tohum aynı bölümü verir.
# fire_range_nm verilirse (sınav uçuşu) rastgele seçilmez. Temel senaryo kopyalanır, kendisi bölümler arasında değişmez.
def sample_episode(base_scenario, episode_settings, rng, fire_range_nm=None):
    if (fire_range_nm is None):
        fire_range_nm = float(rng.uniform(*episode_settings.fire_range_band_nm))
    scenario = copy.deepcopy(base_scenario)
    agent_spawn = scenario["agents"][episode_settings.agent_id]["spawn"]
    enemy_spawn = scenario["agents"][episode_settings.enemy_id]["spawn"]
    start_range_deg = math.degrees(episode_settings.start_range_nm / EARTH_RADIUS_NM)   # aynı meridyende: 1 NM ≈ 1/60°
    enemy_spawn["lat"] = agent_spawn["lat"] + start_range_deg
    enemy_spawn["long"] = agent_spawn["long"]
    setup = EpisodeSetup(scenario, fire_range_nm)
    return setup
