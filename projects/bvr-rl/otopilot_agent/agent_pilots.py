"""RL ajanının pilotları: ağın seçtiği eylemi uçan AgentPilot ve donmuş bir PPO modeliyle uçan ModelPilot (self-play).
Kurallı pilotlar bvr_pilots.pilots'tadır; bunlar RL'nin eylem ve gözlem tanımına bağlıdır, o yüzden RL projesinde kalır."""
import functools

from bvr_pilots.maneuvers import DONE, SATISFIED, ManeuverRunner
from bvr_pilots.pilots import (Launch, Pilot, PilotDecision, can_fire, cooldown_remaining_s, has_launch_accepted,
                               launch_record)
from otopilot_agent.env.actions import ACTION_COUNT, ACTION_NAMES, FIRE_INDEX, build_actions
from otopilot_agent.env import observation as current_observation
from otopilot_agent.env.observation import build_observation


class AgentPilot(Pilot):
    """Ortamın seçtiği eylemi uçar: bir manevra ve bir ateş kararı (atma / at). Ortam her karar adımında select()
    çağırır; aynı manevra yeniden seçilirse manevra sürer.
    Ardışık onay: füze, ajan art arda fire_confirm_steps karar "at" deyince çıkar (2: bu adım ve bir önceki).
    Arada bir "atma" sayacı sıfırlar; tetik kilitliyken "at" maskeli olduğu için kilitli adım da sıfırlar.
    Onay tamamlanınca adımın ilk tick'inde tetik çekilir: tetik açıksa (hazır füze + WEZ + gimbal + bekleme dolmuş)
    füze atılır. Emir tek tick yaşar."""

    def __init__(self, actions, fire_cooldown_s=0.0, fire_confirm_steps=1):
        self.actions = actions                     # [(eylem adı, manevra)]: env/actions.py build_actions()
        self.fire_cooldown_s = fire_cooldown_s     # iki atış arası en az bekleme süresi, s (common.yaml)
        self.fire_confirm_steps = fire_confirm_steps   # atış için art arda gereken "at" kararı (common.yaml)
        self.action = 0
        self.fire_request_streak = 0               # art arda kaç karardır "at" deniyor (atış olunca sıfırlanır)
        self.is_fire_requested = False             # onay tamamlandı, tetik bu adımın ilk tick'inde çekilecek
        self.last_launch_time_s = None             # son atışın sim zamanı, s; hiç atmadıysa None
        self.launches = []                         # sim'in kabul ettiği atışlar (Launch): ödül ve rapor buradan okur
        self._pending_launch = None                # bu tick'te istenen atış: (time_s, Launch), launch_accepted ile kesinleşir
        self.insight = None                        # bu adımın kararına ait iç bilgiler (sınav kaydı); ortam verir
        self.runner = ManeuverRunner()             # manevra değişince enter() çağrılır

    def select(self, action, fire_choice):
        self.action = int(action)
        _, maneuver = self.actions[self.action]
        if (getattr(maneuver, "REENTER_ON_SELECT", False)):
            self.runner.active = None              # yön adımı: hedef yön her seçilişte o anki burundan yeniden kurulur
        if (int(fire_choice) == FIRE_INDEX):
            self.fire_request_streak += 1
        else:
            self.fire_request_streak = 0
        self.is_fire_requested = (self.fire_request_streak >= self.fire_confirm_steps)

    # Salvo bekleme süresinden kalan süre, s (0 ise atışa hazır).
    def cooldown_remaining_s(self, time_s):
        return cooldown_remaining_s(time_s, self.last_launch_time_s, self.fire_cooldown_s)

    # Tetik açık mı: fiziksel/aviyonik atış koşulu (can_fire) ve salvo bekleme süresi dolmuş.
    def can_fire_now(self, picture):
        return (can_fire(picture) and self.cooldown_remaining_s(picture.time_s) <= 0.0)

    # Manevrayı uçar. Onay tamamlandıysa adımın ilk tick'inde tetiği çeker: tetik açıksa atar, değilse emir düşer.
    def decide(self, picture):
        action_name, maneuver = self.actions[self.action]
        command = self.runner.fly(maneuver, picture)
        pilot_decision = PilotDecision(command, state="AGENT", phase=maneuver.phase, decision=action_name,
                                       insight=self.insight)
        if (self.is_fire_requested and self.can_fire_now(picture)):
            self._pending_launch = (picture.time_s, launch_record(picture))
            pilot_decision.fire_target_id = picture.enemy_id
            pilot_decision.decision = f"{action_name} + FIRE ({picture.range_3d_nm:.1f} NM)"
        self.is_fire_requested = False
        return pilot_decision

    # Sim atışı gerçekten kabul ettiyse (launch_accepted) kayda ekle, salvo sayacını başlat, onay sayacını sıfırla.
    def on_step(self, picture):
        if (self._pending_launch is not None):
            launch_time_s, launch = self._pending_launch
            if (has_launch_accepted(picture)):
                self.launches.append(launch)
                self.last_launch_time_s = launch_time_s
                self.fire_request_streak = 0
            self._pending_launch = None

    # Seçili manevra yerine oturdu mu (manevranın kendi status'u). Gözleme girer: ajan "devam mı, değiştir mi"yi buradan görür.
    def is_maneuver_satisfied(self, picture):
        _, maneuver = self.actions[self.action]
        maneuver_status = maneuver.status(picture)
        is_satisfied = (maneuver_status in (SATISFIED, DONE))
        return is_satisfied


@functools.lru_cache(maxsize=8)
def load_frozen_ppo(model_path_str):
    from stable_baselines3 import PPO
    return PPO.load(model_path_str, device="cpu")


# Model kararının kayda giden iç bilgileri (görüntüleyicinin ajan kartı): manevra olasılıkları, ateş olasılığı, değer tahmini.
def model_insight_columns(action_names):
    columns = [f"agent_prob_{action_name}" for action_name in action_names] + ["agent_fire_prob", "agent_fire_request", "agent_value"]
    return columns


MODEL_INSIGHT_COLUMNS = model_insight_columns(ACTION_NAMES)


class ModelPilot(Pilot):
    """Eğitilmiş donmuş bir PPO modeliyle uçan pilot (self-play rakibi ya da sim'de model kontrolcüsü).
    Kendi Picture'ından her decision_ticks tick'te (2 s) gözlem kurar, model.predict(deterministic=True) ile karar verir.
    record_insight: kararın olasılıkları ve değer tahmini PilotDecision.insight'a yazılır (model_insight_columns).
    actions / observation_module: modelin eğitildiği eylem listesi ve gözlem sürümü (varsayılan: bugünküler; model kontrolcüsü
    model_bilgisi.json'dan seçer)."""

    def __init__(self, model_path, common, fire_time_limit_s, state="SELFPLAY", record_insight=False, actions=None,
                 observation_module=current_observation):
        self.model = load_frozen_ppo(str(model_path))
        self.common = common
        self.fire_time_limit_s = fire_time_limit_s
        self.state = state
        self.record_insight = record_insight
        self.observation_module = observation_module
        actions = actions if (actions is not None) else build_actions()
        self.action_names = [action_name for action_name, _ in actions]
        self.agent = AgentPilot(actions, common.fire_cooldown_s, common.fire_confirm_steps)
        self.last_action = None
        self.tick_count = 0

    def decide(self, picture):
        if (self.tick_count % self.common.decision_ticks == 0):
            is_satisfied = self.agent.is_maneuver_satisfied(picture) if (self.last_action is not None) else False
            cooldown_fraction = (self.agent.cooldown_remaining_s(picture.time_s) / self.common.fire_cooldown_s
                                 if (self.common.fire_cooldown_s > 0.0) else 0.0)
            can_fire_now = self.agent.can_fire_now(picture)
            time_fraction = (picture.time_s or 0.0) / max(self.fire_time_limit_s, 1.0)
            obs = self.observation_module.build_observation(picture, self.last_action, len(self.action_names), is_satisfied,
                                                            time_fraction, cooldown_fraction, can_fire_now)
            action, _ = self.model.predict(obs, deterministic=True)
            self.last_action = int(action[0])
            self.agent.select(self.last_action, int(action[1]))
            if (self.record_insight):
                self.agent.insight = self.decision_insight(obs, action)
        self.tick_count += 1
        decision = self.agent.decide(picture)
        decision.state = self.state
        return decision

    # Kararın olasılıkları (maskeli dağılım: tetik kapalıyken P(at) = 0) ve değer tahmini.
    def decision_insight(self, obs, action):
        import torch
        with torch.no_grad():
            obs_tensor, _ = self.model.policy.obs_to_tensor(obs)
            distribution = self.model.policy.get_distribution(obs_tensor)
            maneuver_probabilities, fire_probabilities = [head.probs[0].numpy() for head in distribution.distribution]
            value = float(self.model.policy.predict_values(obs_tensor)[0, 0])
        insight = {f"agent_prob_{action_name}": round(float(probability), 4)
                   for action_name, probability in zip(self.action_names, maneuver_probabilities)}
        insight.update(agent_fire_prob=round(float(fire_probabilities[FIRE_INDEX]), 4), agent_fire_request=int(action[1]),
                       agent_value=round(value, 4))
        return insight

    def on_step(self, picture):
        self.agent.on_step(picture)


# Rafta atılmayı bekleyen füze var mı.
