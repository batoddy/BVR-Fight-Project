"""Örnek: simülatörü kendi Python kontrolcünle aynı süreçte kullanmak (rehber: docs/rehberler/01_kendi_kontrolcun.md).

blue: aşağıdaki BasitKontrolcu: paketteki düşman temasına döner, menzil 20 NM'nin altına inince bir füze atar.
red : bvr-pilots'tan hazır bir pilot (sürekli düşmana yönelen ManeuverPilot).
Kayıt: recordings/ornek_kendi_kontrolcum/ → görüntüleyicide açılır.

    .venv\\Scripts\\python.exe examples\\kendi_kontrolcum.py
"""
import copy
import math
import shutil

from bvr_pilots.controller import PilotController, new_picture
from bvr_pilots.maneuvers import Pursuit
from bvr_pilots.pilots import ManeuverPilot
from bvr_protocol.controller import Controller, ControllerInfo, ControllerOutput
from simulator.recorder import Recorder
from simulator.scenario import RECORDINGS_DIRECTORY, load_scenario
from simulator.session import Session

RECORDING_NAME = "ornek_kendi_kontrolcum"
FIRE_RANGE_NM = 20.0
METERS_PER_NM = 1852.0
EARTH_RADIUS_M = 6371000.0


# İki konum arası yatay mesafe (m) ve kerteriz (derece, kuzeyden saat yönünde); kısa mesafede yeterli düz yer yaklaşımı.
def range_and_bearing(own, other):
    north_m = math.radians(other["lat_deg"] - own["lat_deg"]) * EARTH_RADIUS_M
    east_m = math.radians(other["lon_deg"] - own["lon_deg"]) * EARTH_RADIUS_M * math.cos(math.radians(own["lat_deg"]))
    result = (math.hypot(north_m, east_m), math.degrees(math.atan2(east_m, north_m)) % 360.0)
    return result


class BasitKontrolcu(Controller):
    """Kontrolcü arayüzü (bvr_protocol.controller): start bir kez, decide karar anlarında, observe her adımda (isteğe bağlı)."""

    def __init__(self, aircraft_id):
        self.aircraft_ids = (aircraft_id,)
        self.has_fired = False

    # Kendini tanıtır: adı, türü, karar sıklığı ve kayda yazacağı kanallar (görüntüleyici bunlardan panel kurar).
    def start(self, hello, packets):
        channels = [dict(key="state", type="text", label="Durum", group="karar"),
                    dict(key="range_nm", type="number", unit="NM", label="Düşmana menzil", group="angajman"),
                    dict(key="fire_ring_nm", type="ring", unit="NM", center="self", style="atış", label="Atış menzili",
                         group="geometri")]
        info = ControllerInfo(name="BasitKontrolcu", kind="python", decision_every_ticks=12,   # saniyede bir karar (12 tick)
                              channels={self.aircraft_ids[0]: channels})
        return info

    # Karar: uçağın paketinden (own, contacts, weapons ...) uçuş komutu, atış emri ve kanal değerleri.
    def decide(self, tick, time_s, packets):
        aircraft_id = self.aircraft_ids[0]
        packet = packets[aircraft_id]
        own = packet["own"]["kinematics"]
        enemy = packet["contacts"][0] if (packet["contacts"]) else None
        heading_deg, range_nm, launch, state = own["yaw_deg"] % 360.0, None, [], "ARAMA"
        if (enemy is not None):
            range_m, heading_deg = range_and_bearing(own, enemy["kinematics"])
            range_nm = range_m / METERS_PER_NM
            state = "YAKLAŞ"
            has_ready_missile = any(weapon["state"] == "ready" for weapon in packet["weapons"])
            if (range_nm < FIRE_RANGE_NM and has_ready_missile and not self.has_fired):
                launch = [dict(target_id=enemy["id"])]
                self.has_fired = True
                state = "ATEŞ"
            elif (self.has_fired):
                state = "DESTEK"
        flight = dict(mode="target", heading_deg=heading_deg, altitude_m=own["alt_m"], throttle=0.5)
        annotations = dict(state=state, range_nm=range_nm, fire_ring_nm=FIRE_RANGE_NM)
        return {aircraft_id: ControllerOutput(flight=flight, launch=launch, annotations=annotations)}


def main():
    scenario = copy.deepcopy(load_scenario())                                   # simülatörün varsayılan senaryosu
    scenario["world"]["duration_s"] = 150.0
    agents = scenario["agents"]
    agents["red"]["spawn"]["lat"] = agents["blue"]["spawn"]["lat"] + 30.0 / 60.0   # red, blue'nun 30 NM kuzeyinde
    red_pilot = ManeuverPilot(Pursuit("pure"))
    controllers = {"blue": BasitKontrolcu("blue"),
                   "red": PilotController("red", red_pilot, new_picture(scenario), is_recording=True)}
    if ((RECORDINGS_DIRECTORY / RECORDING_NAME).exists()):
        shutil.rmtree(RECORDINGS_DIRECTORY / RECORDING_NAME)                    # örneğin önceki çıktısı
    with Recorder(RECORDINGS_DIRECTORY, scenario=scenario, name=RECORDING_NAME) as recorder:
        result = Session(scenario, controllers, recorder=recorder).run()
    print(f"Bitti: {result['reason']}, sağ kalan: {result['outcome']['alive']}. Kayıt: {recorder.directory}")


if __name__ == "__main__":
    main()
