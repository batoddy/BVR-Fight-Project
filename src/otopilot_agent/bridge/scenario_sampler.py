"""Bölüm başlangıcı örnekleyici: config/scenario.yaml'ı temel alır, her bölümde rastgele seçilen değerleri üstüne yazar.
L0: yalnız kırmızının atış menzili değişir. Açı, irtifa ve hız scenario.yaml'daki gibi kalır.
Bölüm START_RANGE_NM'den başlar: kırmızı maviden o kadar uzağa, tam kuzeyine konur; atıştan önceki uçuş da bölümün parçası."""
import copy
import math
from dataclasses import dataclass

from otopilot_agent.bridge.geometry import EARTH_RADIUS_NM

FIRE_RANGE_BAND_NM = (10.0, 30.0)   # kırmızının atış menzili bu aralıkta düzgün dağılır
START_RANGE_NM = 35.0               # bölüm başı mesafe (~1170 kt yaklaşmayla atışa ~15-77 s); sim ayarı, veri değil


@dataclass
class EpisodeSetup:
    scenario: dict          # sim biçiminde senaryo: EpisodeRunner'a gider
    fire_range_nm: float    # bu bölümde kırmızının atış menzili: ShooterPilot'a gider


def sample_episode(base_scenario, rng):
    """rng: numpy Generator; ortam reset(seed) ile tohumlar, aynı tohum aynı bölümü verir."""
    fire_range_nm = float(rng.uniform(*FIRE_RANGE_BAND_NM))
    scenario = copy.deepcopy(base_scenario)                                  # temel senaryo bölümler arasında değişmez
    blue_spawn = scenario["agents"]["blue"]["spawn"]
    red_spawn = scenario["agents"]["red"]["spawn"]
    red_spawn["lat"] = blue_spawn["lat"] + math.degrees(START_RANGE_NM / EARTH_RADIUS_NM)   # aynı meridyende kuzeye: 1 NM ≈ 1/60°
    red_spawn["long"] = blue_spawn["long"]
    setup = EpisodeSetup(scenario, fire_range_nm)
    return setup
