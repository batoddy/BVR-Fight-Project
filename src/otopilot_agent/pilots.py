"""Pilot: bir uçağı her tick uçuran nesne. Bölüm koşucusu her uçağa bir pilot verir; pilot yalnız kendi Picture'ını görür.
Pilotlar hafıza tutar (atıldı mı, aktif manevra): her bölüm için yenisi kurulur.
  ManeuverPilot : bölüm boyu tek manevra
  AgentPilot    : ağın seçtiği eylemi uçar (mavi ajan)
  ShooterPilot  : belli menzilde bir kez atar
  AfterLaunchPilot : tek atışlı kırmızının atış sonrası (crank → pitbull'da pump → füze bitince verilen manevra)
  NormalPilot   : kurallı pilot (yaklaş → at → destekle → pump → savun → geri dön); normal düşman ve karşılaştırma pilotu
Kırmızının davranışı: KIRMIZI_PILOT.md"""
import math
from dataclasses import dataclass

from otopilot_agent.bridge import engagement, geometry
from otopilot_agent.env.actions import FIRE_INDEX
from otopilot_agent.maneuvers import (DONE, LEFT, RIGHT, SATISFIED, Crank, Drag, FlightCommand, ManeuverRunner, Notch, Pump,
                                      Pursuit, RecommitPursuit)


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

    # Tick sonrasında sim olayları güncellenince çağrılır (ör. kabul edilen atışları kaydetmek için).
    def on_step(self, picture):
        pass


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


class AfterLaunchPilot(Pilot):
    """Tek atışlı kırmızının atış sonrası uçuşu (ShooterPilot'un after_fire'ı): füzem pitbull'a girene kadar crank,
    pitbull'dan sonra füze bitene kadar pump, füze bitince after_missile (3. aşama: Pump'ta kalır, 4. aşama: recommit).
    Atış tick'inde füze henüz havada değildir: füze bir kez görülene kadar crank sürer."""

    def __init__(self, crank_side, after_missile):
        self.support = Crank(crank_side)
        self.pump = Pump()
        self.after_missile = after_missile
        self.has_seen_missile = False
        self.runner = ManeuverRunner()

    def decide(self, picture):
        self.has_seen_missile = (self.has_seen_missile or has_missile_in_flight(picture))
        maneuver = self.after_missile
        if ((not self.has_seen_missile) or is_supporting_missile(picture)):
            maneuver = self.support
        elif (has_missile_in_flight(picture)):
            maneuver = self.pump
        command = self.runner.fly(maneuver, picture)
        pilot_decision = PilotDecision(command, state="SHOOTER", phase=maneuver.phase, decision=maneuver.phase)
        return pilot_decision


class NormalPilot(Pilot):
    """Kurallı pilot (davranışın anlatımı: KIRMIZI_PILOT.md). Öncelik sırası her tick:
      savun     : bana gelen füzenin varmasına defense_time_s'den az kaldıysa notch ya da drag
      destekle  : havadaki füzem pitbull'a girmediyse crank (datalink'i sürer)
      pump      : füzem pitbull'a girdi ve hâlâ uçuyor → sırt dön, menzil aç (bu pitbull'da baskı seçildiyse atlanır)
      geri dön  : savunduktan ya da pump'tan sonra recommit (sert dönüş, sonra pure pursuit)
      yaklaş    : pure pursuit
    Atış: savunmuyorken, havada füzem yokken (at-bak-at), düşman Rmax'ımın fire_fraction oranına girince, gimbal'imde
    ve rafta füze varken.
    Rastgelelik olay başına (rng): atış oranı ve crank tarafı her atışta, savunma türü ve zamanı her yeni gelen füzede
    (savunmuyorken), pump ya da baskı her pitbull'da yeniden seçilir. Bant [x, x] ve pay 0 ya da 1 sabit pilot verir."""

    # rng: numpy üreteci (sınavda sabit tohumlu). fire_fraction_band, defense_time_band_s: [en az, en çok].
    # notch_share: savunmanın notch olma olasılığı (kalanı drag). press_share: pitbull'da pump yerine baskı olasılığı.
    # crank_sides: atış başına seçilecek crank tarafları; (None,) otomatik taraf.
    def __init__(self, rng, fire_fraction_band, defense_time_band_s, notch_share, press_share, crank_sides=(LEFT, RIGHT)):
        self.rng = rng
        self.fire_fraction_band = fire_fraction_band
        self.defense_time_band_s = defense_time_band_s
        self.notch_share = notch_share
        self.press_share = press_share
        self.crank_sides = crank_sides
        self.attack = Pursuit("pure")
        self.pump = Pump()
        self.recommit = RecommitPursuit()
        self.is_recommit_due = False               # savunduktan ya da pump'tan sonra yaklaşma recommit'le başlar
        self.pitbull_slot = None                   # pump/baskı kararı verilmiş son pitbull füzesinin yuvası
        self.is_pressing = False                   # bu pitbull'da pump yerine baskı seçildi mi
        self.fire_fraction = 0.0                   # sıradaki atışın Rmax oranı
        self.support = None                        # sıradaki atışın crank'i
        self.defense = None                        # sıradaki savunmanın manevrası
        self.defense_time_s = 0.0                  # sıradaki savunmanın başlama süresi, s
        self.launches = []                         # sim'in kabul ettiği atışlar (karşılaştırma pilotunun raporu için)
        self._pending_launch = None
        self.runner = ManeuverRunner()
        self.draw_attack()
        self.draw_defense()

    # Sıradaki atışın oranı ve o atışın crank tarafı.
    def draw_attack(self):
        self.fire_fraction = float(self.rng.uniform(*self.fire_fraction_band))
        self.support = Crank(self.crank_sides[self.rng.integers(len(self.crank_sides))])

    # Sıradaki savunmanın türü ve zamanı.
    def draw_defense(self):
        self.defense = Notch() if (self.rng.random() < self.notch_share) else Drag()
        self.defense_time_s = float(self.rng.uniform(*self.defense_time_band_s))

    def decide(self, picture):
        is_threatened = (threat_time_s(picture) <= self.defense_time_s)
        if ((not is_threatened) and has_event(picture, "missile_launch_warning")):
            self.draw_defense()                    # yeni gelen füze: savunması yeniden seçilir
            is_threatened = (threat_time_s(picture) <= self.defense_time_s)
        pitbull_slot = pitbull_missile_slot(picture)
        if ((pitbull_slot is not None) and (pitbull_slot != self.pitbull_slot)):
            self.pitbull_slot = pitbull_slot
            self.is_pressing = (self.rng.random() < self.press_share)
        is_pumping = ((pitbull_slot is not None) and not self.is_pressing)
        maneuver = self.attack
        if (is_threatened):
            maneuver = self.defense
            self.is_recommit_due = True
        elif (is_supporting_missile(picture)):
            maneuver = self.support
        elif (is_pumping):
            maneuver = self.pump
            self.is_recommit_due = True
        elif (self.is_recommit_due):
            maneuver = self.recommit
        command = self.runner.fly(maneuver, picture)
        pilot_decision = PilotDecision(command, state="NORMAL", phase=maneuver.phase, decision=maneuver.phase)
        if (not is_threatened and self.wants_to_fire(picture)):
            self._pending_launch = launch_record(picture)
            pilot_decision.fire_target_id = picture.enemy_id
            pilot_decision.decision = f"{maneuver.phase} + FIRE ({picture.range_3d_nm:.1f} NM)"
        return pilot_decision

    # Atış kabul edildiyse kayda ekle; sıradaki atışın oranı ve bu atışın crank tarafı yeniden seçilir.
    def on_step(self, picture):
        if (self._pending_launch is not None):
            if (has_launch_accepted(picture)):
                self.launches.append(self._pending_launch)
                self.draw_attack()
            self._pending_launch = None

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


# Atış mümkün mü: hazır füze var, düşman izleniyor/hayatta, WEZ'imde (en kısa menzil < menzil ≤ Rmax) ve radar gimbal'imde.
# Tetik maskesi bunu ve salvo bekleme süresini denetler; sağlanmıyorsa ağın "şimdi at" çıkışı maskelenir.
def can_fire(picture):
    is_possible = (picture.has_enemy and picture.enemy_tracked and has_ready_missile(picture)
                   and engagement.in_wez(picture.own, picture.enemy)
                   and is_in_gimbal(picture))
    return is_possible


# Son tick'te bu türde olay var mı.
def has_event(picture, event_type):
    return any(event.get("type") == event_type for event in picture.events)


# Son tick'te simülatör bir atışı kabul etti mi.
def has_launch_accepted(picture):
    return has_event(picture, "launch_accepted")


# Havada pitbull'a girmiş füzemin yuvası; yoksa None.
def pitbull_missile_slot(picture):
    slot = None
    for missile in picture.own_missiles:
        if (missile.state == "in_flight" and missile.is_pitbull):
            slot = missile.slot
    return slot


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
