"""Pilot: bir uçağı her tick uçuran nesne. Bölüm koşucusu her uçağa bir pilot verir; pilot yalnız kendi Picture'ını görür.
Pilotlar hafıza tutar (atıldı mı, aktif manevra): her bölüm için yenisi kurulur.
  ManeuverPilot : bölüm boyu tek manevra
  AgentPilot    : ağın seçtiği eylemi uçar (mavi ajan)
  ShooterPilot  : belli menzilde bir kez atar
  NormalPilot   : kurallı pilot (yaklaş → at → destekle → savun → geri dön); normal düşman ve karşılaştırma pilotu"""
import math
from dataclasses import dataclass

from otopilot_agent.bridge import engagement, geometry
from otopilot_agent.maneuvers import DONE, SATISFIED, Crank, FlightCommand, ManeuverRunner, Pursuit, RecommitPursuit


@dataclass
class PilotDecision:
    command: FlightCommand
    fire_target_id: str | None = None   # None: atış yok; düşman id'si: bu tick'in step'iyle atış emri gider
    state: str = ""                      # görüntüleyici: durum sütunu
    phase: str = ""                      # görüntüleyici: manevra sütunu
    decision: str = ""                   # görüntüleyici: karar metni; atış satırında FIRE geçmeli
    insight: dict | None = None          # görüntüleyici "Ajan" paneli: kararın olasılıkları, beklentisi, ödülü (yalnız ajan)


@dataclass(frozen=True)
class Launch:
    range_nm: float          # atış anında düşmana menzil
    max_range_nm: float      # atış anındaki Rmax (bridge/engagement.py)
    ata_deg: float           # atış anında düşmanın burnuma açısı

    @property
    def range_ratio(self):
        ratio = self.range_nm / self.max_range_nm   # 1 WEZ kenarı, küçüldükçe daha yakından
        return ratio


class Pilot:
    def decide(self, picture):
        raise NotImplementedError


class ManeuverPilot(Pilot):
    """Bölüm boyu tek manevra uçar."""

    def __init__(self, maneuver):
        self.maneuver = maneuver
        self.runner = ManeuverRunner()                       # ilk tick'te enter() çağrılır

    def decide(self, picture):
        command = self.runner.fly(self.maneuver, picture)
        pilot_decision = PilotDecision(command, state="MANEUVER", phase=self.maneuver.phase, decision=self.maneuver.phase)
        return pilot_decision


class AgentPilot(Pilot):
    """Ortamın seçtiği eylemi uçar: bir manevra ve bir ateş kararı (bekle / şimdi at). Ortam her karar adımında
    select() çağırır; aynı manevra yeniden seçilirse manevra sürer. Atış kuralı adım boyunca denetlenir, adımda en çok bir atış."""

    def __init__(self, actions, fire_cooldown_s=0.0):
        self.actions = actions                     # [(eylem adı, manevra)]: env/actions.py build_actions()
        self.fire_cooldown_s = fire_cooldown_s     # iki atış arası en az bekleme süresi, s (common.yaml)
        self.action = 0
        self.is_fire_requested = False             # adımın ilk tick'inde ateş emri
        self.last_launch_time_s = None             # son atışın sim zamanı, s; hiç atmadıysa None
        self.launches = []                         # bu bölümdeki atışlar (Launch): ödül ve rapor buradan okur
        self.insight = None                        # bu adımın kararına ait iç bilgiler (sınav kaydı); ortam verir
        self.runner = ManeuverRunner()             # manevra değişince enter() çağrılır

    def select(self, action, is_fire_requested):
        self.action = action
        self.is_fire_requested = bool(is_fire_requested)

    # Salvo bekleme süresinden kalan süre, s (0 ise atışa hazır).
    def cooldown_remaining_s(self, time_s):
        return cooldown_remaining_s(time_s, self.last_launch_time_s, self.fire_cooldown_s)

    # Tetik açık mı: fiziksel/aviyonik atış koşulu (can_fire) ve salvo bekleme süresi dolmuş.
    def can_fire_now(self, picture):
        return (can_fire(picture) and self.cooldown_remaining_s(picture.time_s) <= 0.0)

    # Manevrayı uçar. Ateş emri varsa ve tetik açıksa bu tick'te atar; değilse emir yok sayılır.
    # Emir her durumda tek tick yaşar, tekrar denenmez.
    def decide(self, picture):
        action_name, maneuver = self.actions[self.action]
        command = self.runner.fly(maneuver, picture)
        pilot_decision = PilotDecision(command, state="AGENT", phase=maneuver.phase, decision=action_name,
                                       insight=self.insight)
        if (self.is_fire_requested and self.can_fire_now(picture)):
            self.launches.append(launch_record(picture))
            self.last_launch_time_s = picture.time_s
            pilot_decision.fire_target_id = picture.enemy_id
            pilot_decision.decision = f"{action_name} + FIRE ({picture.range_3d_nm:.1f} NM)"
        self.is_fire_requested = False
        return pilot_decision

    # Seçili manevra yerine oturdu mu (manevranın kendi status'u). Gözleme girer: ajan "devam mı, değiştir mi"yi buradan görür.
    def is_maneuver_satisfied(self, picture):
        _, maneuver = self.actions[self.action]
        maneuver_status = maneuver.status(picture)
        is_satisfied = (maneuver_status in (SATISFIED, DONE))
        return is_satisfied


class ShooterPilot(Pilot):
    """Düşman fire_range_nm'ye girene kadar before_fire gibi uçar, bir kez atar, sonra after_fire gibi uçar.
    fire_range_nm = math.inf: ilk tick'te atar."""

    def __init__(self, fire_range_nm, before_fire, after_fire):
        self.fire_range_nm = fire_range_nm
        self.before_fire = before_fire
        self.after_fire = after_fire
        self.is_fired = False

    def decide(self, picture):
        is_fire_tick = (not self.is_fired and picture.has_enemy and picture.range_3d_nm <= self.fire_range_nm)
        active_pilot = self.after_fire if (self.is_fired or is_fire_tick) else self.before_fire   # atış tick'inde yeni manevra başlar
        pilot_decision = active_pilot.decide(picture)
        if (is_fire_tick):
            pilot_decision.fire_target_id = picture.enemy_id
            pilot_decision.decision = f"FIRE ({picture.range_3d_nm:.1f} NM)"
            self.is_fired = True
        return pilot_decision


class NormalPilot(Pilot):
    """Kurallı pilot. Öncelik sırası her tick:
      savun        : bana gelen füzenin varmasına defense_time_s'den az kaldıysa defense manevrası (defense None: savunmaz)
      destekle     : havadaki füzem pitbull'a girmediyse crank (datalink'i sürer)
      geri dön     : daha önce savunduysam recommit (sert dönüş, sonra pure pursuit)
      yaklaş       : pure pursuit
    Atış: savunmuyorken, havada füzem yokken (at-bak-at), düşman Rmax'ımın fire_fraction oranına girince ve gimbal'imdeyken."""

    def __init__(self, fire_fraction, defense, defense_time_s, crank_side):
        self.fire_fraction = fire_fraction
        self.defense = defense
        self.defense_time_s = defense_time_s
        self.attack = Pursuit("pure")
        self.support = Crank(crank_side)
        self.recommit = RecommitPursuit()
        self.has_defended = False
        self.launches = []                         # bu bölümdeki atışlar (karşılaştırma pilotunun raporu için)
        self.runner = ManeuverRunner()

    def decide(self, picture):
        is_threatened = (self.defense is not None and threat_time_s(picture) <= self.defense_time_s)
        self.has_defended = (self.has_defended or is_threatened)
        maneuver = self.attack
        if (is_threatened):
            maneuver = self.defense
        elif (is_supporting_missile(picture)):
            maneuver = self.support
        elif (self.has_defended):
            maneuver = self.recommit
        command = self.runner.fly(maneuver, picture)
        pilot_decision = PilotDecision(command, state="NORMAL", phase=maneuver.phase, decision=maneuver.phase)
        if (not is_threatened and self.wants_to_fire(picture)):
            self.launches.append(launch_record(picture))
            pilot_decision.fire_target_id = picture.enemy_id
            pilot_decision.decision = f"{maneuver.phase} + FIRE ({picture.range_3d_nm:.1f} NM)"
        return pilot_decision

    # Atış koşulu: atış mümkün (WEZ ve gimbal içi), havada füzem yok, düşman Rmax'ımın fire_fraction oranının içinde.
    def wants_to_fire(self, picture):
        is_wanted = (can_fire(picture) and not has_missile_in_flight(picture)
                     and picture.range_3d_nm <= self.fire_fraction * engagement.wez_max_nm(picture.own, picture.enemy))
        return is_wanted


# Rafta atılmayı bekleyen füze var mı.
def has_ready_missile(picture):
    has_ready = any(missile.state == "ready" for missile in picture.own_missiles)
    return has_ready


# Havada füzem var mı.
def has_missile_in_flight(picture):
    has_in_flight = any(missile.state == "in_flight" for missile in picture.own_missiles)
    return has_in_flight


# Havada pitbull'a girmemiş füzem var mı: datalink'le desteklenmesi gereken füze.
def is_supporting_missile(picture):
    is_supporting = any((missile.state == "in_flight" and not missile.is_pitbull) for missile in picture.own_missiles)
    return is_supporting


# Bana gelen füzelerden varmasına en az süre kalanın süresi, s. Uçuşta füze yoksa sonsuz.
def threat_time_s(picture):
    threat = picture.primary_threat
    remaining_s = math.inf
    if (threat is not None):
        remaining_s = geometry.time_to_impact_s(picture.own, threat.kinematics)
    return remaining_s


COOLDOWN_TOLERANCE_S = 1e-6


# Son atıştan sonra kalan bekleme süresi, s (0 ise yeni atış serbest). Kayan nokta payı ile 5 × 2 s = 10 s tam tutar.
def cooldown_remaining_s(time_s, last_launch_time_s, fire_cooldown_s):
    if (last_launch_time_s is None or fire_cooldown_s <= 0.0 or time_s is None):
        return 0.0
    remaining_s = fire_cooldown_s - (time_s - last_launch_time_s)
    if (remaining_s <= COOLDOWN_TOLERANCE_S):
        remaining_s = 0.0
    return remaining_s


# Atış mümkün mü: hazır füze var, düşman görünüyor, WEZ'imde (en kısa menzil < menzil ≤ Rmax) ve radar gimbal'imde.
# Tetik maskesi bunu ve salvo bekleme süresini denetler; sağlanmıyorsa ağın "şimdi at" çıkışı maskelenir.
def can_fire(picture):
    is_possible = (picture.has_enemy and has_ready_missile(picture)
                   and engagement.in_wez(picture.own, picture.enemy)
                   and is_in_gimbal(picture))
    return is_possible


# Düşman radar gimbal'imde mi (F-16: ±60°, profiles.py). Dışındaysa atılan füze datalink alamaz.
def is_in_gimbal(picture):
    is_inside = (abs(picture.ata_deg) <= picture.profile.radar_gimbal_deg)
    return is_inside


# Atış anının kaydı: menzil, Rmax, ATA.
def launch_record(picture):
    launch = Launch(range_nm=picture.range_3d_nm,
                    max_range_nm=engagement.wez_max_nm(picture.own, picture.enemy),
                    ata_deg=picture.ata_deg)
    return launch
