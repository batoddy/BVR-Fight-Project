"""Pilot: bir uçağı her tick uçuran nesne. Bölüm koşucusu her uçağa bir pilot verir; pilot yalnız kendi Picture'ını görür.
Pilotlar hafıza tutar (atıldı mı, aktif manevra): her bölüm için yenisi kurulur."""
from dataclasses import dataclass

from otopilot_agent.maneuvers import DONE, SATISFIED, FlightCommand, ManeuverRunner


@dataclass
class PilotDecision:
    command: FlightCommand
    fire_target_id: str | None = None   # None: atış yok; düşman id'si: bu tick'in step'iyle atış emri gider
    state: str = ""                      # görüntüleyici: durum sütunu
    phase: str = ""                      # görüntüleyici: manevra sütunu
    decision: str = ""                   # görüntüleyici: karar metni; atış satırında FIRE geçmeli


class Pilot:
    def decide(self, picture):
        raise NotImplementedError


class KeepCoursePilot(Pilot):
    """Sim'in son uyguladığı komutu aynen tekrarlar: düz uçuş."""

    def decide(self, picture):
        command = FlightCommand.from_applied(picture.applied_command)
        pilot_decision = PilotDecision(command, state="KEEP_COURSE", phase="KEEP_COURSE", decision="düz uçuş")
        return pilot_decision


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
    """Ortamın seçtiği eylemi uçar: bir manevra ve bir ateş kararı. Ortam her karar adımında select() çağırır;
    aynı manevra yeniden seçilirse manevra sürer. Ateş emri adımın ilk tick'inde bir kez denenir."""

    def __init__(self, actions):
        self.actions = actions                     # [(eylem adı, manevra)]: env/actions.py build_actions()
        self.action = 0
        self.is_fire_requested = False
        self.last_fire_range_nm = None             # mavinin attığı menzil (rapor için); atmadıysa None
        self.runner = ManeuverRunner()             # manevra değişince enter() çağrılır

    def select(self, action, is_fire_requested):
        self.action = action
        self.is_fire_requested = is_fire_requested

    # Manevrayı uçar. Ateş emri varsa, hazır füze ve görünen düşman da varsa bu tick'te atar.
    # Füze ya da düşman yoksa emir yok sayılır. Emir her durumda tek tick yaşar, tekrar denenmez.
    def decide(self, picture):
        action_name, maneuver = self.actions[self.action]
        command = self.runner.fly(maneuver, picture)
        pilot_decision = PilotDecision(command, state="AGENT", phase=maneuver.phase, decision=action_name)
        if (self.is_fire_requested and picture.has_enemy and has_ready_missile(picture)):
            pilot_decision.fire_target_id = picture.enemy_id
            pilot_decision.decision = f"{action_name} + FIRE ({picture.range_3d_nm:.1f} NM)"
            self.last_fire_range_nm = picture.range_3d_nm
        self.is_fire_requested = False
        return pilot_decision

    # Seçili manevra yerine oturdu mu (manevranın kendi status'u). Gözleme girer: ajan "devam mı, değiştir mi"yi buradan görür.
    def is_maneuver_satisfied(self, picture):
        _, maneuver = self.actions[self.action]
        maneuver_status = maneuver.status(picture)
        is_satisfied = (maneuver_status in (SATISFIED, DONE))
        return is_satisfied


# Rafta atılmayı bekleyen füze var mı.
def has_ready_missile(picture):
    has_ready = any(missile.state == "ready" for missile in picture.own_missiles)
    return has_ready


class ShooterPilot(Pilot):
    """Düşman fire_range_nm'ye girene kadar before_fire gibi uçar, bir kez atar, sonra after_fire gibi uçar.
    Örnek: ShooterPilot(25, KeepCoursePilot(), ManeuverPilot(Crank())) = 25 NM'de at, crank'le datalink sür."""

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
