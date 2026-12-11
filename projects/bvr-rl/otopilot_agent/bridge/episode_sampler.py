"""Bölüm başlangıcı: aşamanın scenario.yaml'ını temel alır, episode.yaml'daki bantlardan seçilen değerleri üstüne yazar.
  menzil : kırmızı mavinin tam kuzeyine, start_range_nm kadar uzağa konur
  yön    : mavinin burnu kuzeye (kırmızıya), kırmızınınki güneye (maviye) bakar; ikisine de bandından sapma eklenir
  irtifa ve hız : bant verildiyse bandından, verilmediyse senaryodaki gibi
Kırmızının pilotu aşamanın pilot.py'sinden kurulur; pilot kendi ayarlarını aynı rastgele üreteçten seçer.
Sınav uçuşu sabit tohumla kurulur: her sınavda aynı uçuşlar, başlangıç menzilleri banda eşit dağılı."""
import copy
import math
from dataclasses import dataclass

import numpy as np

from bvr_pilots.geometry import EARTH_RADIUS_NM, METERS_PER_FOOT, METERS_PER_NM, SECONDS_PER_HOUR

EXAM_SEED = 1000                                         # doğrulama sınavı uçuşu i'nin tohumu EXAM_SEED + i
TEST_SEED = 5000                                         # bağımsız nihai test uçuşu i'nin tohumu TEST_SEED + i
METERS_PER_SECOND_PER_KT = METERS_PER_NM / SECONDS_PER_HOUR


@dataclass
class EpisodeSetup:
    stage_name: str
    scenario: dict            # sim biçiminde senaryo: EpisodeRunner'a gider
    enemy_pilot: object       # kırmızının pilotu
    start_range_nm: float
    enemy_description: str    # rapor: kırmızının bu bölümdeki ayarları


# Bir eğitim bölümü. rng: ortamın numpy Generator'ı. start_range_nm verilirse (sınav) menzil seçilmez.
# exam_flight_index: sınav uçuşunun sırası (eğitimde None); kırmızının pilotu profili dengelemek için kullanabilir.
def sample_episode(stage, common, rng, start_range_nm=None, exam_flight_index=None):
    episode = stage.episode
    if (start_range_nm is None):
        start_range_nm = float(rng.uniform(*episode.start_range_nm))
    scenario = copy.deepcopy(stage.scenario)
    agent_spawn = scenario["agents"][common.agent_id]["spawn"]
    enemy_spawn = scenario["agents"][common.enemy_id]["spawn"]
    enemy_spawn["lat"] = agent_spawn["lat"] + math.degrees(start_range_nm / EARTH_RADIUS_NM)   # aynı meridyende, kuzeyde
    enemy_spawn["long"] = agent_spawn["long"]
    agent_spawn["heading"] = (0.0 + rng.uniform(*episode.agent_heading_offset_deg)) % 360.0
    enemy_spawn["heading"] = (180.0 + rng.uniform(*episode.enemy_heading_offset_deg)) % 360.0
    set_from_band(agent_spawn, "alt", episode.agent_altitude_ft, METERS_PER_FOOT, rng)
    enemy_spawn["alt"] = agent_spawn["alt"]                                    # iki uçak her karşılaşmada eşit irtifada başlar
    set_from_band(agent_spawn, "vel", episode.agent_speed_kt, METERS_PER_SECOND_PER_KT, rng)
    set_from_band(enemy_spawn, "vel", episode.enemy_speed_kt, METERS_PER_SECOND_PER_KT, rng)
    enemy_pilot, enemy_description = stage.enemy_pilot(rng, exam_flight_index)
    if (episode.enemy_missiles is not None):
        enemy_ammo = scenario["agents"][common.enemy_id]["ammo"]
        missile_count = int(rng.integers(episode.enemy_missiles[0], episode.enemy_missiles[1] + 1))
        enemy_ammo[next(iter(enemy_ammo))] = missile_count                       # senaryodaki tek füze tipinin sayısı
        enemy_description = f"{enemy_description}, {missile_count} füze"
    setup = EpisodeSetup(stage.name, scenario, enemy_pilot, start_range_nm, enemy_description)
    return setup


# Sınav uçuşu flight_index / flight_count: sabit tohum, başlangıç menzili bandın iki ucu dahil eşit aralıklı.
# seed_base: doğrulama sınavı için EXAM_SEED (1000), bağımsız nihai test için TEST_SEED (5000).
def exam_episode(stage, common, flight_index, flight_count, seed_base=EXAM_SEED):
    low_nm, high_nm = stage.episode.start_range_nm
    position = flight_index / max(flight_count - 1, 1)
    rng = np.random.default_rng(seed_base + flight_index)
    setup = sample_episode(stage, common, rng, low_nm + (high_nm - low_nm) * position, flight_index)
    return setup


# Bant verildiyse spawn[key]'i bandından seçip sim birimine çevirir (ft → m, kt → m/s); verilmediyse dokunmaz.
def set_from_band(spawn, key, band, to_sim_unit, rng):
    if (band is not None):
        spawn[key] = float(rng.uniform(*band)) * to_sim_unit
