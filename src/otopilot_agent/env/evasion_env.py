"""L0 kaçış ortamı (Gymnasium).
  Mavi = ajan, tek füzesi var. Kırmızı = maviyi kovalar, örnekleyicinin seçtiği menzilde atar, crank'le füzenin güdümünü sürer.
  Bir adım = decision_ticks tick (2 s, config/agent.yaml): ajan bir manevra ve bir ateş kararı seçer, o süre boyunca uçar;
  bölüm biterse adım erken kapanır.
Bölüm sonu ve sonucu: env/conditions.py. Ödül: env/reward.py.

Ajan ile ortam nasıl konuşur:
  Ortam ajanı çağırmaz; ajanı (sinir ağını) eğitim kütüphanesi (Stable-Baselines3, training/train.py) tutar ve ortamı o çağırır.
  Gözlem ajana reset() ve step()'in DÖNÜŞ DEĞERİ olarak gider; ajanın kararı ortama step()'in action PARAMETRESİYLE gelir.

    gözlem = env.reset()
    döngü:
        eylem = ağ(gözlem)                                   # ağ iki sayı seçer: [manevra 0..18, ateş 0/1]
        gözlem, ödül, bitti, kesildi, _ = env.step(eylem)    # ortam o manevrayı 2 s uçar, ateş emri varsa atar
        kütüphane bunları biriktirir, belli aralıklarla ağı günceller (öğrenme)
        bitti ya da kesildiyse: gözlem = env.reset()

  Ağın girişi observation_space (204 sayı), çıkışı action_space ([19 manevra, 2 ateş seçeneği]) boyundadır;
  kütüphane ağı bu ikisinden kurar."""
import collections

import gymnasium as gym
import numpy as np

from otopilot_agent.bridge.episode_runner import EpisodeRunner
from otopilot_agent.bridge.scenario_sampler import sample_episode
from otopilot_agent.config.settings import load_settings
from otopilot_agent.env import conditions
from otopilot_agent.env.actions import ACTION_COUNT, ACTION_NAMES, FIRE_CHOICE_COUNT, build_actions
from otopilot_agent.env.observation import build_observation, observation_size
from otopilot_agent.env.reward import step_reward
from otopilot_agent.maneuvers import Crank, Pursuit
from otopilot_agent.pilots import AgentPilot, ManeuverPilot, ShooterPilot
from simulator.scenario import load_scenario


class EvasionEnv(gym.Env):
    metadata = {"render_modes": []}

    # Ağın giriş ve çıkış boyu burada tanımlanır:
    #   action_space      → [manevra 0..18 (env/actions.py), ateş 0 atma / 1 at]
    #   observation_space → 204 sayılık vektör (env/observation.py)
    # settings: config/agent.yaml (verilmezse dosyadan okunur).
    def __init__(self, settings=None):
        self.settings = settings if (settings is not None) else load_settings()
        self.episode_settings = self.settings.episode
        self.base_scenario = load_scenario(self.episode_settings.scenario_path)
        self.action_space = gym.spaces.MultiDiscrete([ACTION_COUNT, FIRE_CHOICE_COUNT])
        self.observation_space = gym.spaces.Box(-np.inf, np.inf, dtype=np.float32,
                                                shape=(observation_size(self.episode_settings.max_missile_slots, ACTION_COUNT),))
        self.exam_flights = []                         # sınav uçuşları sırası; boşsa eğitim bölümü
        self.runner = None                             # sim + iki uçağın Picture'ı
        self.agent_pilot = None
        self.last_action = None                        # son manevra numarası
        self.last_fire = False                         # son adımda ateş emri
        self.fire_range_nm = 0.0                       # kırmızının bu bölümdeki atış menzili (rapor)
        self.maneuver_counts = collections.Counter()   # bu bölümde manevra seçim sayıları (rapor)

    # Yeni bölüm kurar, ilk gözlemi döner. Sınav listesi doluysa menzil ve kayıt klasörü sıradaki sınav uçuşundan.
    # info yalnız bilgi amaçlıdır, ağa gitmez.
    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        self.close()
        exam_fire_range_nm, recording_path = self.next_exam_flight()
        setup = sample_episode(self.base_scenario, self.episode_settings, self.np_random, exam_fire_range_nm)
        self.start_episode(setup, recording_path)
        info = dict(fire_range_nm=setup.fire_range_nm)
        return self.observation(), info

    # Bir karar adımı: eylemi pilota ver → 2 s uç → ödül ve durum.
    def step(self, action):
        self.apply_action(action)
        self.fly_decision_interval()
        reward = step_reward(self.runner, self.episode_settings, self.settings.reward)
        is_terminated = conditions.is_terminated(self.runner, self.episode_settings)
        is_truncated = conditions.is_truncated(self.runner, self.episode_settings)
        return self.observation(), reward, is_terminated, is_truncated, self.step_info()

    # Kayıt açıksa dosyaları kapatır. Yeni bölümden önce ve iş bitince çağrılır.
    def close(self):
        if (self.runner is not None):
            self.runner.close()

    # Pilotları ve koşucuyu kurar, bölümün sayaçlarını sıfırlar.
    # Mavi = AgentPilot (ağın eylemini uçar), kırmızı = enemy_pilot.
    def start_episode(self, setup, recording_path):
        self.agent_pilot = AgentPilot(build_actions())
        pilots = {self.episode_settings.agent_id: self.agent_pilot,
                  self.episode_settings.enemy_id: enemy_pilot(setup.fire_range_nm)}
        self.runner = EpisodeRunner(setup.scenario, pilots, self.episode_settings.max_missile_slots, recording_path)
        self.last_action = None
        self.last_fire = False
        self.fire_range_nm = setup.fire_range_nm
        self.maneuver_counts = collections.Counter()

    # Ağın eylemi [manevra, ateş] mavinin pilotuna verilir; ateş adımın ilk tick'inde bir kez denenir.
    def apply_action(self, action):
        self.last_action = int(action[0])
        self.last_fire = (int(action[1]) == 1)
        self.agent_pilot.select(self.last_action, self.last_fire)
        self.maneuver_counts[ACTION_NAMES[self.last_action]] += 1

    # decision_ticks kadar (2 s) uçar, bölüm biterse erken durur.
    def fly_decision_interval(self):
        tick_count = 0
        while not (tick_count >= self.episode_settings.decision_ticks or self.is_episode_over()):
            self.runner.tick()
            tick_count += 1

    # Bölüm bitti ya da kesildi mi.
    def is_episode_over(self):
        is_over = (conditions.is_terminated(self.runner, self.episode_settings)
                   or conditions.is_truncated(self.runner, self.episode_settings))
        return is_over

    # Mavinin Picture'ı → ağın okuyacağı 204 sayı. Manevra durumu ancak bir eylem seçildikten sonra anlamlı.
    def observation(self):
        agent_picture = self.agent_picture()
        is_maneuver_satisfied = False
        if (self.last_action is not None):
            is_maneuver_satisfied = self.agent_pilot.is_maneuver_satisfied(agent_picture)
        observation = build_observation(agent_picture, self.last_action, self.last_fire, ACTION_COUNT,
                                        is_maneuver_satisfied)
        return observation

    # Adımın bilgisi (ağa gitmez). Bölüm bittiyse sınav raporunun alanları da yazılır (training/monitor.py).
    def step_info(self):
        info = dict(time_s=self.runner.session.time_s)
        if (self.is_episode_over()):
            outcome = conditions.episode_outcome(self.runner, self.episode_settings)
            info["is_success"] = (outcome in ("kaçtı", "düşürdü"))
            info["outcome"] = outcome
            info["fire_range_nm"] = self.fire_range_nm
            info["agent_fire_range_nm"] = self.agent_pilot.last_fire_range_nm
            info["agent_missile"] = conditions.agent_missile_outcome(self.runner, self.episode_settings)
            info["maneuver_counts"] = dict(self.maneuver_counts)
        return info

    # Sınav: sıradaki bölümler bu listeden sırayla kurulur. Her öğe (atış menzili NM, kayıt klasörü ya da None).
    # training/monitor.py her sınavdan önce çağırır. Liste bitince ortam rastgele menzille devam eder (eğitim).
    def set_exam_flights(self, exam_flights):
        self.exam_flights = list(exam_flights)

    # Sıradaki sınav uçuşu: (atış menzili, kayıt klasörü). Sınav yoksa (None, None): rastgele menzil, kayıt yok.
    def next_exam_flight(self):
        exam_flight = (None, None)
        if (self.exam_flights):
            exam_flight = self.exam_flights.pop(0)
        return exam_flight

    # Ajanın uçağının dünya görüntüsü.
    def agent_picture(self):
        picture = self.runner.pictures[self.episode_settings.agent_id]
        return picture


# Kırmızı: atışa kadar maviyi kovalar (mavi kaçsa da peşinden gelir), atınca crank'le datalink'i sürer.
def enemy_pilot(fire_range_nm):
    pilot = ShooterPilot(fire_range_nm,
                         before_fire=ManeuverPilot(Pursuit("pure")),
                         after_fire=ManeuverPilot(Crank()))
    return pilot
