"""Ajanın sim ile tek bağlantı noktası: sim'i kurar, tick ilerletir, protokol v2 paketini verir. Sim'e dokunmaz.

Atış emri ayrı bir fire() ile değil step()'in launches parametresiyle verilir: sim her step başında olay listesini
sıfırlar; dışarıdan fire() çağrılırsa atış olayları bir sonraki adımda silinir.
"""
from simulator.flight_control.aml import AMLController
from simulator.simulation import Simulation


class Session:
    def __init__(self, scenario):
        self.simulation = Simulation(scenario, controller_factory=AMLController)   # simulator/main.py ile aynı uçuş kontrolcüsü

    @property
    def time_s(self):
        elapsed_s = self.simulation.time_s - self.simulation.start_time_s   # bölüm başından beri geçen sim süresi
        return elapsed_s

    def packet(self, aircraft_id):
        aircraft_packet = self.simulation.packet(aircraft_id)   # C++'a giden state mesajındaki uçak paketinin aynısı
        return aircraft_packet

    def step(self, aircraft_commands, launches=()):
        self.simulation.step(aircraft_commands, launches)       # bir tick = physics_steps_per_tick fizik adımı (1/12 s)
