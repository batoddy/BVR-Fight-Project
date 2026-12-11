"""Oturum: simülasyon + her uçağın kontrolcüsü + kayıt. Sim'in main.py'si (C++ ile) ve RL ortamı aynı döngüyü kullanır.

Kontrolcü, bir ya da birkaç uçağı yöneten her şeydir: TCP'den bağlanan C++ otopilot, aynı süreçteki Python pilotu,
eğitimdeki RL ajanı. Simülatör kontrolcünün ne olduğunu bilmez; protokol v3'ün girdisini verir, çıktısını alır:

  girdi  : uçağın paketi (protokol v3 state paketi: own, weapons, contacts, warnings, rwr, events) ve zaman
  çıktı  : ControllerOutput(flight, launch, annotations)
             flight      : uçuş komutu {mode: target, heading_deg, altitude_m, throttle, g_limit?} ya da
                           {mode: direct, bank_deg, g, throttle}
             launch      : atış emirleri [{target_id, request_id?}]
             annotations : kayda yazılacak kanal değerleri {anahtar: değer}; kanallar start'ta bildirilir

Bir tick: karar zamanı gelen kontrolcüler karar verir (gelmeyenin son uçuş komutu sürer) → kanallar kayda yazılır →
fizik adımı → snapshot → her kontrolcüye yeni paket (observe).
"""
from simulator.flight_control.aml import AMLController
from simulator.simulation import Simulation

from bvr_protocol.controller import PROTOCOL_VERSION, Controller, ControllerInfo, ControllerOutput   # noqa: F401  (dışa açık)


class Session:
    # controllers: {uçak id: Controller}; aynı kontrolcü birden çok uçağı yönetebilir (her uçakta aynı nesne).
    # recorder: simulator.recorder.Recorder ya da None (kayıt yok: eğitim hızı).
    def __init__(self, scenario, controllers, recorder=None, controller_factory=AMLController):
        self.scenario = scenario
        self.simulation = Simulation(scenario, controller_factory=controller_factory)
        missing = [aircraft_id for aircraft_id in self.simulation.aircraft if (aircraft_id not in controllers)]
        if (missing):
            raise ValueError(f"Kontrolcüsü olmayan uçak: {missing}")
        self.controllers = controllers
        self.recorder = recorder
        self.infos = {}
        self.last_flight = {}
        self.packets = {}                       # bu anın bütün uçak paketleri; tick başına bir kez kurulur
        self.is_started = False

    @property
    def tick(self):
        return self.simulation.tick

    @property
    def time_s(self):
        elapsed_s = self.simulation.time_s - self.simulation.start_time_s   # oturum başından beri geçen sim süresi
        return elapsed_s

    @property
    def is_over(self):
        return self.simulation.finished()

    def unique_controllers(self):
        unique = list({id(controller): controller for controller in self.controllers.values()}.values())
        return unique

    def packets_of(self, controller):
        visible_ids = self.simulation.aircraft if (controller.wants_all_packets) else controller.aircraft_ids
        packets = {aircraft_id: self.packets[aircraft_id] for aircraft_id in visible_ids}
        return packets

    # Bütün uçakların paketi: başta ve her fizik adımından sonra bir kez (karar ve observe aynı paketi kullanır).
    def refresh_packets(self):
        self.packets = {aircraft_id: self.simulation.packet(aircraft_id) for aircraft_id in self.simulation.aircraft}

    def is_due(self, controller):
        every_ticks = controller.decision_every_ticks or self.infos[controller.aircraft_ids[0]].decision_every_ticks
        is_due = (self.tick % every_ticks == 0)
        return is_due

    # Oturum başı: hello ve ilk paketler kontrolcülere, kanal bildirimleri kayda, ilk snapshot.
    def start(self):
        hello = dict(protocol=PROTOCOL_VERSION, **self.simulation.hello())
        self.refresh_packets()
        for controller in self.unique_controllers():
            started = controller.start(hello, self.packets_of(controller))
            for aircraft_id in controller.aircraft_ids:
                info = started[aircraft_id] if (isinstance(started, dict)) else started
                self.infos[aircraft_id] = info
                if (self.recorder is not None):
                    self.recorder.set_controller(aircraft_id, dict(name=info.name, kind=info.kind, version=info.version))
                    self.recorder.declare_annotations(aircraft_id, info.channels.get(aircraft_id, []))
        if (self.recorder is not None):
            self.recorder.record(self.simulation)
        self.is_started = True

    # Bir tick. Dönüş: bu tick'te karar veren uçakların çıktıları {uçak id: ControllerOutput}.
    def step(self):
        outputs = {}
        for controller in self.unique_controllers():
            if (self.is_due(controller)):
                outputs.update(controller.decide(self.tick, self.time_s, self.packets_of(controller)))
        for aircraft_id, output in outputs.items():
            self.last_flight[aircraft_id] = dict(output.flight, id=aircraft_id)
            if (self.recorder is not None and output.annotations):
                self.recorder.record_annotations(aircraft_id, output.annotations)
        commands = [self.last_flight[aircraft_id] for aircraft_id in self.simulation.aircraft]
        launches = [dict(order, id=aircraft_id) for aircraft_id in self.simulation.aircraft
                    for order in (outputs[aircraft_id].launch if (aircraft_id in outputs) else [])]
        self.simulation.step(commands, launches)
        if (self.recorder is not None):
            self.recorder.record(self.simulation)
        self.refresh_packets()
        for controller in self.unique_controllers():
            controller.observe(self.tick, self.time_s, self.packets_of(controller))
        return outputs

    # Sonuç: hangi uçak sağ, bitiş sebebi (süre ya da bir takımın düşmesi).
    def outcome(self):
        simulation = self.simulation
        is_time_up = (simulation.time_s - simulation.start_time_s >= simulation.world["duration_s"])
        alive = {aircraft_id: plane.is_alive for aircraft_id, plane in simulation.aircraft.items()}
        result = dict(outcome=dict(alive=alive), reason="time" if (is_time_up) else "team_down")
        return result

    def finish(self):
        result = self.outcome()
        for controller in self.unique_controllers():
            controller.finish(self.tick, result)
        return result

    def run(self, before_step=None):
        """start → bitene kadar step → finish. before_step(session): her tick'ten önce (ör. canlı kipte bekleme)."""
        if (not self.is_started):
            self.start()
        while (not self.is_over):
            if (before_step is not None):
                before_step(self)
            self.step()
        result = self.finish()
        return result
