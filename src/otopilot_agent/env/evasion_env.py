"""L0 kaçış ortamı (Gymnasium).
  Mavi = ajan. Kırmızı = maviyi kovalar, örnekleyicinin seçtiği menzilde atar, crank'le füzenin güdümünü sürer.
  Bir adım = DECISION_TICKS tick (2 s): ajan bir manevra seçer, o süre boyunca uçar; bölüm biterse adım erken kapanır.
Bölüm sonu:
  terminated: füze bitti (isabet ya da kaçış) ya da ajan düştü
  truncated : süre içinde atış olmadı ya da sim süresi doldu"""
from pathlib import Path

import gymnasium as gym
import numpy as np

from otopilot_agent.bridge.episode_runner import EpisodeRunner, fire_time_limit_passed, fired_missiles_are_over
from otopilot_agent.bridge.scenario_sampler import sample_episode
from otopilot_agent.env.actions import ACTION_COUNT, build_actions
from otopilot_agent.env.observation import build_observation, observation_size
from otopilot_agent.env.reward import step_reward
from otopilot_agent.maneuvers import Crank, Pursuit
from otopilot_agent.pilots import AgentPilot, ManeuverPilot, ShooterPilot
from simulator.scenario import load_scenario

SCENARIO_PATH = Path(__file__).resolve().parents[1] / "config" / "scenario.yaml"
AGENT_ID = "blue"
ENEMY_ID = "red"
DECISION_TICKS = 24        # 24 × 1/12 s = 2 s: sabit karar aralığı
MAX_MISSILE_SLOTS = 6      # gözlemdeki düşman füze yuvası sayısı (F-16 yükü)


class EvasionEnv(gym.Env):
    metadata = {"render_modes": []}

    def __init__(self, recording_prefix=None):
        """recording_prefix verilirse her bölüm recordings/<önek>_<bölüm no>/ altına kaydedilir (değerlendirme).
        Eğitimde None: kayıt yok."""
        self.base_scenario = load_scenario(SCENARIO_PATH)
        self.action_space = gym.spaces.Discrete(ACTION_COUNT)
        self.observation_space = gym.spaces.Box(-np.inf, np.inf, dtype=np.float32,
                                                shape=(observation_size(MAX_MISSILE_SLOTS, ACTION_COUNT),))
        self.recording_prefix = recording_prefix
        self.episode_index = 0
        self.runner = None
        self.agent_pilot = None
        self.last_action = None

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)                          # self.np_random tohumlanır: aynı tohum aynı bölümleri verir
        self.close()                                      # önceki bölümün kaydı kapanır
        setup = sample_episode(self.base_scenario, self.np_random)
        self.agent_pilot = AgentPilot(build_actions())
        pilots = {AGENT_ID: self.agent_pilot,
                  ENEMY_ID: enemy_pilot(setup.fire_range_nm)}
        self.runner = EpisodeRunner(setup.scenario, pilots, MAX_MISSILE_SLOTS, self.next_recording_name())
        self.last_action = None
        info = dict(fire_range_nm=setup.fire_range_nm)
        return self.observation(), info

    def step(self, action):
        self.last_action = int(action)
        self.agent_pilot.select(self.last_action)
        self.fly_decision_interval()
        is_terminated = self.is_terminated()
        is_truncated = (not is_terminated and self.is_truncated())
        reward = step_reward(is_terminated, self.is_agent_down())
        info = dict(time_s=self.runner.session.time_s)
        return self.observation(), reward, is_terminated, is_truncated, info

    def close(self):
        if (self.runner is not None):
            self.runner.close()

    def fly_decision_interval(self):
        """Seçilen manevrayla DECISION_TICKS tick uç; bölüm biterse erken dur."""
        tick_count = 0
        while not (tick_count >= DECISION_TICKS or self.is_terminated() or self.is_truncated()):
            self.runner.tick()
            tick_count += 1

    def observation(self):
        agent_picture = self.runner.pictures[AGENT_ID]
        observation = build_observation(agent_picture, self.last_action, ACTION_COUNT)
        return observation

    def next_recording_name(self):
        recording_name = None                             # eğitim: kayıt yok
        if (self.recording_prefix is not None):
            recording_name = f"{self.recording_prefix}_{self.episode_index:03d}"
        self.episode_index += 1
        return recording_name

    def is_agent_down(self):
        is_down = (self.runner.pictures[AGENT_ID].health <= 0)
        return is_down

    def is_terminated(self):
        is_terminated = (fired_missiles_are_over(self.runner) or self.is_agent_down())
        return is_terminated

    def is_truncated(self):
        is_truncated = (fire_time_limit_passed(self.runner) or self.runner.is_over)
        return is_truncated


def enemy_pilot(fire_range_nm):
    """Kırmızı: atışa kadar maviyi kovalar (mavi kaçsa da peşinden gelir), atınca crank'le datalink'i sürer."""
    pilot = ShooterPilot(fire_range_nm,
                         before_fire=ManeuverPilot(Pursuit("pure")),
                         after_fire=ManeuverPilot(Crank()))
    return pilot
