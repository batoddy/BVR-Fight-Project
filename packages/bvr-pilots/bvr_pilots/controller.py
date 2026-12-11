"""Python pilotunu simülatörün kontrolcü arayüzüne (bvr_protocol.controller) bağlar ve sime verilebilecek hazır kontrolcüler.

PilotController: protokol paketinden Picture kurar, pilotun kararını uçuş komutu + atış + kanal değerlerine çevirir.
  channels : kayda yazılacak kanallar (varsayılan: durum, manevra, karar)
  annotate : karar → {kanal: değer}; kayıt yoksa hiç çağrılmaz (eğitim hızı)
operator_controller: sim'in main.py'si için fabrika (--controller red=operator).
"""
from bvr_protocol.controller import Controller, ControllerInfo, ControllerOutput
from bvr_pilots.operator import OperatorPilot
from bvr_pilots.picture import Picture

GROUP_DECISION = "karar"
DECISION_CHANNELS = (
    dict(key="state", type="text", label="Durum", group=GROUP_DECISION),
    dict(key="phase", type="text", label="Manevra", group=GROUP_DECISION),
    dict(key="decision", type="text", label="Karar", group=GROUP_DECISION),
)
DEFAULT_MISSILE_SLOTS = 6   # Picture'ın tuttuğu füze yuvası sayısı (senaryodaki en çok füze)


# Kararın kanal değerleri: durum, manevra, karar metni. Boş metin ("") gönderilmemiş sayılır.
def decision_annotations(decision):
    row = dict(state=decision.state, phase=decision.phase, decision=decision.decision)
    annotations = {key: value for key, value in row.items() if (value != "")}
    return annotations


class PilotController(Controller):
    def __init__(self, aircraft_id, pilot, picture, channels=DECISION_CHANNELS, annotate=decision_annotations,
                 kind="python", is_recording=False):
        self.aircraft_ids = (aircraft_id,)
        self.pilot = pilot
        self.picture = picture
        self.channels = list(channels)
        self.annotate = annotate
        self.kind = kind
        self.is_recording = is_recording

    def start(self, hello, packets):
        self.picture.update(packets[self.aircraft_ids[0]], 0.0)                   # ilk paket: spawn durumu
        info = ControllerInfo(name=type(self.pilot).__name__, kind=self.kind, channels={self.aircraft_ids[0]: self.channels})
        return info

    def decide(self, tick, time_s, packets):
        aircraft_id = self.aircraft_ids[0]
        decision = self.pilot.decide(self.picture)
        flight = {key: value for key, value in decision.command.to_sim(aircraft_id).items() if (key != "id")}
        launch = [dict(target_id=decision.fire_target_id)] if (decision.fire_target_id is not None) else []
        annotations = self.annotate(decision) if (self.is_recording) else {}
        return {aircraft_id: ControllerOutput(flight=flight, launch=launch, annotations=annotations)}

    def observe(self, tick, time_s, packets):
        self.picture.update(packets[self.aircraft_ids[0]], time_s)
        self.pilot.on_step(self.picture)


def new_picture(scenario, missile_slots=DEFAULT_MISSILE_SLOTS):
    aircraft_types = {aircraft_id: agent["type"] for aircraft_id, agent in scenario["agents"].items()}
    picture = Picture(missile_slots, aircraft_types)
    return picture


# Sim fabrikası: görüntüleyiciden (canlı kip) uçurulan operatör. order_source'u sim verir (son emir).
def operator_controller(aircraft_id, scenario, order_source, missile_slots=DEFAULT_MISSILE_SLOTS):
    controller = PilotController(aircraft_id, OperatorPilot(order_source), new_picture(scenario, missile_slots),
                                 kind="operator", is_recording=True)
    return controller
