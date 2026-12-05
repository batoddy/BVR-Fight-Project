"""Pilot: bir uçağı her tick uçuran nesne. Bölüm koşucusu her uçağa bir pilot verir; pilot yalnız kendi Picture'ını görür.
Pilotlar hafıza tutar (atıldı mı, aktif manevra): her bölüm için yenisi kurulur."""
from dataclasses import dataclass

from otopilot_agent.maneuvers import FlightCommand, ManeuverRunner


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
    """Ortamın seçtiği eylemi uçar. Ortam her karar adımında select() çağırır; aynı eylem yeniden seçilirse manevra sürer."""

    def __init__(self, actions):
        self.actions = actions                     # [(eylem adı, manevra)]: env/actions.py build_actions()
        self.action = 0
        self.runner = ManeuverRunner()             # manevra değişince enter() çağrılır

    def select(self, action):
        self.action = action

    def decide(self, picture):
        action_name, maneuver = self.actions[self.action]
        command = self.runner.fly(maneuver, picture)
        pilot_decision = PilotDecision(command, state="AGENT", phase=maneuver.phase, decision=action_name)
        return pilot_decision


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
