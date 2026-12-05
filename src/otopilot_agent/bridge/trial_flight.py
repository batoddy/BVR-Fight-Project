"""Deneme uçuşu: mavi düz uçar; kırmızı maviyi kovalar, örnekleyicinin seçtiği menzilde atar ve crank'le datalink'i sürer.
Füze bitince ya da süre içinde atış olmazsa bölüm biter.
Uçuş recordings/agent_trial_<tarih>/ altına görüntüleyicinin açacağı biçimde kaydedilir.
Başka bir uçuş için pilots sözlüğünü değiştirmek yeter."""
from datetime import datetime
from pathlib import Path

import numpy as np

from otopilot_agent.bridge.episode_runner import EpisodeRunner, evasion_episode_is_over
from otopilot_agent.bridge.scenario_sampler import sample_episode
from otopilot_agent.maneuvers import Crank, Pursuit
from otopilot_agent.pilots import KeepCoursePilot, ManeuverPilot, ShooterPilot
from simulator.scenario import load_scenario

SCENARIO_PATH = Path(__file__).resolve().parents[1] / "config" / "scenario.yaml"
MAX_MISSILE_SLOTS = 6     # füze yuvası sayısı (sim senaryosundaki F-16 yükü); sonra config'e taşınır


def run_trial_flight():
    base_scenario = load_scenario(SCENARIO_PATH)                        # sim'in kendi okuyucusu: biçim aynı
    setup = sample_episode(base_scenario, np.random.default_rng())      # tohumsuz: her denemede başka menzil
    print(f"Atış menzili: {setup.fire_range_nm:.1f} NM")
    pilots = {"blue": KeepCoursePilot(),
              "red": ShooterPilot(setup.fire_range_nm, before_fire=ManeuverPilot(Pursuit("pure")),   # mavi kaçsa da peşinden gelir
                                  after_fire=ManeuverPilot(Crank()))}
    recording_name = f"agent_trial_{datetime.now():%Y%m%d_%H%M%S}"   # görüntüleyici listesinde agent_ önekiyle görünür
    with EpisodeRunner(setup.scenario, pilots, MAX_MISSILE_SLOTS, recording_name) as runner:
        result = runner.run(stop_when=evasion_episode_is_over)
    print("Kayıt:", result.recording_directory)
    for time_s, aircraft_id, event in result.events:
        print(f"{time_s:6.1f} s | {aircraft_id} | {event['type']}")
    print(f"BİTTİ {result.duration_s:6.1f} s | sağlık {result.health}")
