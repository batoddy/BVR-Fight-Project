"""1v1 BVR ortamı (Gymnasium). Mavi = ajan; kırmızı = aşamanın pilotu (stages/<aşama>/pilot.py).
  Bir adım = decision_ticks tick (2 s, common.yaml): ajan bir manevra ve bir ateş kararı seçer, o süre boyunca uçar;
  bölüm biterse adım erken kapanır.
Bölüm sonu ve sonucu: env/conditions.py. Ödül: env/reward.py. Bölüm başlangıcı: bridge/episode_sampler.py.

Ajan ile ortam nasıl konuşur:
  Ortam ajanı çağırmaz; ajanı (sinir ağını) eğitim kütüphanesi (Stable-Baselines3, training/train.py) tutar ve ortamı o çağırır.
  Gözlem ajana reset() ve step()'in DÖNÜŞ DEĞERİ olarak gider; ajanın kararı ortama step()'in action PARAMETRESİYLE gelir.

    gözlem = env.reset()
    döngü:
        eylem = ağ(gözlem)                                   # ağ iki sayı seçer: [manevra 0..9, ateş 0 atma / 1 at]
        gözlem, ödül, bitti, kesildi, _ = env.step(eylem)    # ortam o manevrayı 2 s uçar, ateş emri varsa atar
        kütüphane bunları biriktirir, belli aralıklarla ağı günceller (öğrenme)
        bitti ya da kesildiyse: gözlem = env.reset()

Sınav: training/monitor.py reset'ten önce set_exam_flight() ile tek bir sınav uçuşu verir (aşama, sıra, kayıt,
karşılaştırma pilotu mu). Sınav uçuşu bitince ortam eğitim bölümlerine döner.
Kayıtlı sınav uçuşunda monitor her adımdan önce set_decision_insight() ile ajanın o kararının iç bilgilerini verir
(olasılıklar, beklenti, en etkili girdiler); ortam bunlara son adımın ödül dökümünü ekler, kayda yazdırır
(görüntüleyicide "Ajan" paneli)."""
import collections
from dataclasses import dataclass
from pathlib import Path

import gymnasium as gym
import numpy as np

from otopilot_agent.bridge.episode_runner import EpisodeRunner
from otopilot_agent.bridge.episode_sampler import EXAM_SEED, exam_episode, sample_episode
from otopilot_agent.env import conditions
from otopilot_agent.env import reward as rewards
from otopilot_agent.env.actions import ACTION_COUNT, ACTION_NAMES, FIRE_CHOICE_COUNT, FIRE_INDEX, build_actions
from otopilot_agent.env.observation import build_observation, observation_size
from bvr_pilots.pilots import NormalPilot, PilotDecision
from otopilot_agent.agent_pilots import AgentPilot
from otopilot_agent.settings import load_stage

# Karşılaştırma pilotu (mavi, kurallı, rastgelesiz): Rmax'ın %55'inde atar, crank'le destekler, pitbull sonrası 2. atış
# yapabilir (double-shot), füze 16 s'ye gelince notch/out, MAR koruması ve Winchester→Out.
BASELINE_FIRE_FRACTION = 0.55
BASELINE_DEFENSE_TIME_S = 16.0

# Kayda yazılan ajan sütunları (görüntüleyici "Ajan" paneli bunları okur). _text ile bitenler metin, kalanı sayı.
INSIGHT_COLUMNS = ([f"agent_prob_{action_name}" for action_name in ACTION_NAMES]
                   + ["agent_fire_prob", "agent_fire_request", "agent_value"]
                   + [f"agent_reward_{part}" for part in rewards.REWARD_PARTS]
                   + ["agent_step_reward", "agent_return", "agent_maneuver_inputs_text", "agent_fire_inputs_text"])


@dataclass(frozen=True)
class ExamFlight:
    stage_name: str
    flight_index: int
    flight_count: int
    recording_path: Path | None = None   # None: kayıt yok
    is_baseline: bool = False            # True: maviyi ajan değil karşılaştırma pilotu uçurur
    seed_base: int = EXAM_SEED           # doğrulama: EXAM_SEED (1000), bağımsız test: TEST_SEED (5000)


class CombatEnv(gym.Env):
    metadata = {"render_modes": []}

    # common: common.yaml (settings.load_common). stage_name: eğitim bölümlerinin aşaması.
    # Ağın giriş ve çıkış boyu burada tanımlanır:
    #   action_space      → [manevra 0..9, ateş 0 atma / 1 at (tetik kilitliyken maskelenir)]
    #   observation_space → 114 sayılık vektör (DLZ oranları, 3 tehdit, 2 kendi füze yuvası, 10 manevra; env/observation.py)
    def __init__(self, common, stage_name):
        self.common = common
        self.stage = load_stage(stage_name)
        self.action_space = gym.spaces.MultiDiscrete([ACTION_COUNT, FIRE_CHOICE_COUNT])
        self.observation_space = gym.spaces.Box(-np.inf, np.inf, dtype=np.float32,
                                                shape=(observation_size(ACTION_COUNT),))
        self.exam_flight = None                        # sıradaki reset'in sınav uçuşu; None: eğitim bölümü
        self.episode_stage = self.stage                # bu bölümün aşaması (karışımda önceki bir aşama olabilir)
        self.setup = None
        self.runner = None                             # sim + iki uçağın Picture'ı
        self.blue_pilot = None                         # AgentPilot ya da karşılaştırma pilotu
        self.is_baseline = False
        self.last_action = None                        # son manevra numarası
        self.last_fire_request = False                 # son adımda "at" seçildi mi
        self.is_maneuver_switched = False              # bu adımda manevra değişti mi (ödül: maneuver_switch)
        self.maneuver_counts = collections.Counter()   # bu bölümde manevra seçim sayıları (rapor)
        self.event_counts = None                       # son adım sonundaki olay sayımları (ödül)
        self.rewarded_launch_count = 0                 # ödülü verilmiş atış sayısı
        self.last_reward_parts = {}                    # son adımın ödül dökümü
        self.reward_totals = collections.Counter()     # bu bölümün ödül dökümü (kalem başına toplam)
        self.wez_ready_steps = 0                       # bu bölümde tetik açıkken geçen adım (hazır füze, WEZ, gimbal, cooldown)
        self.wez_fire_requests = 0                     # bunların kaçında ajan "at" dedi
        self.decision_insight = None                   # monitor'ün verdiği, sıradaki kararın iç bilgileri
        self.is_recording_insight = False

    # Sınav: bir sonraki reset bu uçuşu kurar. None verilirse eğitim bölümü.
    def set_exam_flight(self, exam_flight):
        self.exam_flight = exam_flight

    # Sıradaki kararın iç bilgileri ({sütun: değer}, INSIGHT_COLUMNS'tan): kayıtlı sınav uçuşunda her adımdan önce.
    def set_decision_insight(self, insight):
        self.decision_insight = insight

    # Yeni bölüm kurar, ilk gözlemi döner. info yalnız bilgi amaçlıdır, ağa gitmez.
    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        self.close()
        exam_flight = self.exam_flight
        self.exam_flight = None                        # sınav uçuşu tek seferlik
        recording_path = None
        self.is_baseline = False
        if (exam_flight is not None):
            self.episode_stage = load_stage(exam_flight.stage_name)
            self.setup = exam_episode(self.episode_stage, self.common, exam_flight.flight_index, exam_flight.flight_count,
                                      exam_flight.seed_base)
            recording_path = exam_flight.recording_path
            self.is_baseline = exam_flight.is_baseline
        else:
            self.episode_stage = self.training_episode_stage()
            self.setup = sample_episode(self.episode_stage, self.common, self.np_random)
        self.is_recording_insight = (recording_path is not None and not self.is_baseline)
        self.start_episode(recording_path)
        return self.observation(), dict(stage=self.episode_stage.name)

    # Bir karar adımı: eylemi pilota ver → 2 s uç → ödül ve durum.
    def step(self, action):
        is_fire_possible_before = (not self.is_baseline and self.blue_pilot.can_fire_now(self.agent_picture()))
        self.apply_action(action, is_fire_possible_before)
        if (is_fire_possible_before and self.last_fire_request):
            self.wez_fire_requests += 1                # "at" kararı (ardışık onayda atış ikinci "at"ta olur)
        self.fly_decision_interval()
        reward = self.step_reward()
        is_terminated = conditions.is_terminated(self.runner, self.common, self.episode_stage.episode)
        is_truncated = conditions.is_truncated(self.runner, self.common, self.episode_stage.episode)
        if ((is_terminated or is_truncated) and self.is_recording_insight):
            self.record_episode_end()
        return self.observation(), reward, is_terminated, is_truncated, self.step_info()

    # Kayıt açıksa dosyaları kapatır. Yeni bölümden önce ve iş bitince çağrılır.
    def close(self):
        if (self.runner is not None):
            self.runner.close()

    # Eğitim bölümünün aşaması: episode.yaml → mix oranlarıyla önceki bir aşama, kalan olasılıkla bu aşama.
    def training_episode_stage(self):
        draw = self.np_random.random()
        chosen_stage = self.stage
        cumulative = 0.0
        for stage_name, share in self.stage.episode.mix.items():
            is_chosen = (cumulative <= draw < cumulative + share)
            if (is_chosen):
                chosen_stage = load_stage(stage_name)
            cumulative += share
        return chosen_stage

    # Pilotları ve koşucuyu kurar, bölümün sayaçlarını sıfırlar.
    def start_episode(self, recording_path):
        self.blue_pilot = AgentPilot(build_actions(), self.common.fire_cooldown_s, self.common.fire_confirm_steps)
        if (self.is_baseline):
            self.blue_pilot = NormalPilot(np.random.default_rng(0), (BASELINE_FIRE_FRACTION, BASELINE_FIRE_FRACTION),
                                          (BASELINE_DEFENSE_TIME_S, BASELINE_DEFENSE_TIME_S), notch_share=1.0,
                                          press_share=0.5, crank_sides=(None,), double_shot=True, mar_nm=12.0,
                                          fire_ata_limit_deg=25.0, abort_on_winchester=True)
        pilots = {self.common.agent_id: self.blue_pilot, self.common.enemy_id: self.setup.enemy_pilot}
        insight_columns = INSIGHT_COLUMNS if (self.is_recording_insight) else ()
        self.runner = EpisodeRunner(self.setup.scenario, pilots, self.common.missile_slots, recording_path, insight_columns)
        self.last_action = None
        self.last_fire_request = False
        self.is_maneuver_switched = False
        self.maneuver_counts = collections.Counter()
        self.event_counts = rewards.event_counts(self.runner, self.common)
        self.rewarded_launch_count = 0
        self.last_reward_parts = {}
        self.reward_totals = collections.Counter()
        self.wez_ready_steps = 0
        self.wez_fire_requests = 0
        self.decision_insight = None

    # Ağın eylemi [manevra, ateş] mavinin pilotuna verilir; art arda fire_confirm_steps "at" olunca adımın ilk tick'inde
    # tetik çekilir. Tetik açıkken başlayan adımlar sayılır (eğitimde WEZ ateş oranı). Karşılaştırma pilotu eylemi kullanmaz.
    def apply_action(self, action, is_fire_possible=False):
        previous_action = self.last_action
        self.last_action = int(action[0])
        self.is_maneuver_switched = (previous_action is not None and self.last_action != previous_action)
        self.last_fire_request = (int(action[1]) == FIRE_INDEX)
        if (not self.is_baseline):
            self.wez_ready_steps += int(is_fire_possible)
            self.blue_pilot.select(self.last_action, int(action[1]))
            self.blue_pilot.insight = self.recorded_insight()
            self.maneuver_counts[ACTION_NAMES[self.last_action]] += 1

    # Kayda gidecek iç bilgiler: monitor'ün verdiği karar bilgisi + son adımın ödül dökümü ve bölümün birikmiş ödülü.
    # Kayıtlı sınav uçuşu değilse None.
    def recorded_insight(self):
        insight = None
        if (self.is_recording_insight):
            insight = dict(self.decision_insight or {})
            insight.update({f"agent_reward_{part}": round(self.last_reward_parts.get(part, 0.0), 4)
                            for part in rewards.REWARD_PARTS})
            insight["agent_step_reward"] = round(sum(self.last_reward_parts.values()), 4)
            insight["agent_return"] = round(sum(self.reward_totals.values()), 4)
        return insight

    # Bölüm sonu satırı (yalnız kayıtlı sınav uçuşunda). Karar satırları bir önceki adımın ödülünü taşıdığı için son adımın
    # ödülü (vurma, vuramama, vurulma) başka hiçbir satıra girmez; burada son ölçüm anına yazılır.
    # Olasılıklar ve beklenti son kararınkidir; ödül dökümü son adımın, toplam bölümün tamamı.
    def record_episode_end(self):
        outcome = conditions.episode_outcome(self.runner, self.common, self.episode_stage.episode)
        _, maneuver = self.blue_pilot.actions[self.blue_pilot.action]
        decision = PilotDecision(None, state="AGENT", phase=maneuver.phase, decision=f"BÖLÜM SONU: {outcome}",
                                 insight=self.recorded_insight())
        self.runner.record_episode_end(self.common.agent_id, decision)

    # decision_ticks kadar (2 s) uçar, bölüm biterse erken durur.
    def fly_decision_interval(self):
        tick_count = 0
        while not (tick_count >= self.common.decision_ticks or self.is_episode_over()):
            self.runner.tick()
            tick_count += 1

    # Adımın ödülü = olaylar + bu adımın atışları + adım başı (env/reward.py). Döküm saklanır, bölüm toplamına eklenir.
    def step_reward(self):
        reward_settings = self.common.reward
        counts_after = rewards.event_counts(self.runner, self.common)
        new_launches = self.blue_pilot.launches[self.rewarded_launch_count:]
        parts = {**rewards.event_reward(self.event_counts, counts_after, reward_settings),
                 **rewards.launch_reward(new_launches, reward_settings),
                 **rewards.step_reward(self.runner, self.common, self.episode_stage.episode, reward_settings,
                                       is_maneuver_switched=self.is_maneuver_switched)}
        self.event_counts = counts_after
        self.rewarded_launch_count = len(self.blue_pilot.launches)
        self.last_reward_parts = parts
        self.reward_totals.update(parts)
        reward = float(sum(parts.values()))
        return reward

    # Bölüm bitti ya da kesildi mi.
    def is_episode_over(self):
        episode = self.episode_stage.episode
        is_over = (conditions.is_terminated(self.runner, self.common, episode)
                   or conditions.is_truncated(self.runner, self.common, episode))
        return is_over

    # Mavinin Picture'ı → ağın okuyacağı gözlem. Manevra durumu ancak ajan bir eylem seçtikten sonra anlamlı.
    def observation(self):
        picture = self.agent_picture()
        is_maneuver_satisfied = False
        cooldown_fraction = 0.0
        can_fire_now = False
        if (not self.is_baseline):
            if (self.last_action is not None):
                is_maneuver_satisfied = self.blue_pilot.is_maneuver_satisfied(picture)
            if (self.common.fire_cooldown_s > 0.0):
                cooldown_fraction = self.blue_pilot.cooldown_remaining_s(picture.time_s) / self.common.fire_cooldown_s
            can_fire_now = self.blue_pilot.can_fire_now(picture)
        time_fraction = self.runner.session.time_s / self.episode_stage.episode.fire_time_limit_s
        observation = build_observation(picture, self.last_action, ACTION_COUNT,
                                        is_maneuver_satisfied, time_fraction, cooldown_fraction, can_fire_now)
        return observation

    # Adımın bilgisi (ağa gitmez). Bölüm bittiyse raporun alanları da yazılır (training/monitor.py).
    def step_info(self):
        info = dict(time_s=self.runner.session.time_s)
        if (self.is_episode_over()):
            picture = self.agent_picture()
            outcome = conditions.episode_outcome(self.runner, self.common, self.episode_stage.episode)
            info.update(is_success=(outcome in self.episode_stage.episode.success_outcomes),
                        outcome=outcome,
                        stage=self.episode_stage.name,
                        start_range_nm=self.setup.start_range_nm,
                        enemy=self.setup.enemy_description,
                        launch_range_ratios=[launch.range_ratio for launch in self.blue_pilot.launches],
                        pitbull_count=conditions.pitbull_count(picture),
                        hit_count=conditions.hit_count(picture),
                        maneuver_counts=dict(self.maneuver_counts),
                        reward_parts={part: float(self.reward_totals.get(part, 0.0)) for part in rewards.REWARD_PARTS},
                        wez_ready_steps=self.wez_ready_steps,
                        wez_fire_requests=self.wez_fire_requests)
        return info

    # Ajanın uçağının dünya görüntüsü.
    def agent_picture(self):
        picture = self.runner.pictures[self.common.agent_id]
        return picture
