"""Deneme uçuşu: mavi düz uçar; kırmızı maviyi kovalar, örnekleyicinin seçtiği menzilde atar ve crank'le datalink'i sürer.
Füze bitince ya da süre içinde atış olmazsa bölüm biter. Ayarlar config/agent.yaml → episode.
Uçuş recordings/agent_trial_<tarih>/ altına görüntüleyicinin açacağı biçimde kaydedilir.
Başka bir uçuş için pilots sözlüğünü değiştirmek yeter."""
from datetime import datetime

import numpy as np

from otopilot_agent.bridge.episode_runner import EpisodeRunner, evasion_episode_is_over
from otopilot_agent.bridge.scenario_sampler import sample_episode
from otopilot_agent.config.settings import load_settings
from otopilot_agent.maneuvers import Crank, Pursuit
from otopilot_agent.pilots import KeepCoursePilot, ManeuverPilot, ShooterPilot
from otopilot_agent.recording.episode_recorder import RECORDINGS_DIRECTORY
from simulator.scenario import load_scenario


def run_trial_flight():
    episode_settings = load_settings().episode
    base_scenario = load_scenario(episode_settings.scenario_path)                    # sim'in kendi okuyucusu: biçim aynı
    setup = sample_episode(base_scenario, episode_settings, np.random.default_rng())  # tohumsuz: her denemede başka menzil
    print(f"Atış menzili: {setup.fire_range_nm:.1f} NM")
    pilots = {episode_settings.agent_id: KeepCoursePilot(),
              episode_settings.enemy_id: ShooterPilot(setup.fire_range_nm,
                                                      before_fire=ManeuverPilot(Pursuit("pure")),   # mavi kaçsa da peşinden gelir
                                                      after_fire=ManeuverPilot(Crank()))}
    recording_path = RECORDINGS_DIRECTORY / f"agent_trial_{datetime.now():%Y%m%d_%H%M%S}"   # görüntüleyici listesinde agent_ önekiyle
    with EpisodeRunner(setup.scenario, pilots, episode_settings.max_missile_slots, recording_path) as runner:
        result = runner.run(stop_when=lambda runner: evasion_episode_is_over(runner, episode_settings.fire_time_limit_s))
    print("Kayıt:", result.recording_directory)
    for time_s, aircraft_id, event in result.events:
        print(f"{time_s:6.1f} s | {aircraft_id} | {event['type']}")
    print(f"BİTTİ {result.duration_s:6.1f} s | sağlık {result.health}")
