"""Operatör pilotu: görüntüleyiciden gelen emri (sim canlı kip, kontrol portu) Python manevralarıyla uçurur.
C++ control/operator/OperatorPilot'un karşılığı; artık C++'a bağlı değil: operatör, C++'a, kurallı pilota ya da bir RL
modeline karşı uçabilir.

Emir (sim operator_control/live_control.py): {seq, maneuver, [mode | angle_deg | side | heading_deg], fire_seq, [throttle_norm]}
  seq artınca manevra değişir; fire_seq artınca düşmana bir atış emri gider (hazır füze yoksa sim reddeder);
  throttle_norm verilmişse gaz manevranınkinin yerine geçer ve manevra değişse de kalır.
  Kendi biten manevra (ör. recommit) Hold'a döner; out yeni emre kadar sürer (C++ ile aynı, karar 2026-12-02).
"""
from bvr_pilots.geometry import wrap_180
from bvr_pilots.maneuvers import (DONE, THROTTLE_MRT, Beam, Commit, Crank, Drag, Flank, FlightCommand, Hold, Maneuver,
                                      ManeuverRunner, Notch, Out, Pursuit, Recommit)
from bvr_pilots.pilots import Pilot, PilotDecision

OFFSET_SIDE_SIGN = {"left": -1.0, "right": 1.0}


class FlyHeading(Maneuver):
    """fly_heading.cpp: verilen mutlak yöne uç; irtifa savaş irtifası."""
    phase = "FLY_HEADING"
    G_LIMIT = 4.0

    def __init__(self, heading_deg):
        super().__init__()
        self.heading_deg = wrap_180(heading_deg)

    def update(self, picture):
        command = FlightCommand.from_applied(picture.applied_command)
        self.hold_altitude(command, picture)
        command.set_heading_deg(self.heading_deg).set_throttle(THROTTLE_MRT).set_g_limit(self.G_LIMIT, picture.profile.max_g)
        return command


class Offset(Maneuver):
    """offset.cpp: düşmanın kerterizinden verilen açı kadar sağa ya da sola sapmış yöne uç; irtifa savaş irtifası."""
    phase = "OFFSET"
    G_LIMIT = 4.0

    def __init__(self, angle_deg, side):
        super().__init__()
        self.angle_deg = angle_deg
        self.sign = OFFSET_SIDE_SIGN[side]

    def update(self, picture):
        command = FlightCommand.from_applied(picture.applied_command)
        self.hold_altitude(command, picture)
        command.set_heading_deg(picture.bearing_deg + self.sign * self.angle_deg).set_throttle(THROTTLE_MRT) \
               .set_g_limit(self.G_LIMIT, picture.profile.max_g)
        return command


# Emirdeki manevra adı (katalog bvr-maneuvers-1) → Python manevrası.
def build_maneuver(order):
    name = order["maneuver"]
    builders = {"hold": lambda: Hold(), "commit": lambda: Commit(), "out": lambda: Out(), "crank": lambda: Crank(),
                "beam": lambda: Beam(), "notch": lambda: Notch(), "drag": lambda: Drag(), "recommit": lambda: Recommit(),
                "pursuit": lambda: Pursuit(order.get("mode", "pure")),
                "flank": lambda: Flank(order.get("angle_deg", 50.0)),
                "offset": lambda: Offset(order.get("angle_deg", 30.0), order.get("side", "right")),
                "fly_heading": lambda: FlyHeading(order.get("heading_deg", 0.0))}
    if (name not in builders):
        raise ValueError(f"Bilinmeyen operatör manevrası: {name}")
    maneuver = builders[name]()
    return maneuver


class OperatorPilot(Pilot):
    # order_source: çağrılınca son emri döner (sim LiveControl). Başlangıç emri hold.
    def __init__(self, order_source):
        self.order_source = order_source
        self.order_seq = None
        self.order_name = "hold"
        self.maneuver = Hold()
        self.fired_seq = 0
        self.runner = ManeuverRunner()

    def decide(self, picture):
        order = self.order_source()
        if (order["seq"] != self.order_seq):
            self.order_seq = order["seq"]
            self.order_name = order["maneuver"]
            self.maneuver = build_maneuver(order)
        elif (self.order_name != "out" and not isinstance(self.maneuver, Hold) and self.maneuver.status(picture) == DONE):
            self.maneuver = Hold()
        command = self.runner.fly(self.maneuver, picture)
        if (order.get("throttle_norm") is not None):
            command.set_throttle(order["throttle_norm"])
        pilot_decision = PilotDecision(command, state="OPERATOR", phase=self.maneuver.phase,
                                       decision=f"OPERATÖR · {self.order_name}")
        if (order.get("fire_seq", 0) > self.fired_seq):
            self.fired_seq = order["fire_seq"]
            if (picture.has_enemy):
                pilot_decision.fire_target_id = picture.enemy_id
                pilot_decision.decision = f"OPERATÖR · {self.order_name} · FIRE"
        return pilot_decision
