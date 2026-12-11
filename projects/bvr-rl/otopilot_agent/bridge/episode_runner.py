"""Bir bölümü tick tick koşar: sim'in oturum döngüsü (simulator/session.py) + her uçağa bir Python pilotu (PilotController).
Her tick: her pilot kendi Picture'ından karar verir → kararlar kayda yazılır → tek step → Picture'lar güncellenir.
RL ortamı bir karar adımında birkaç tick atar (env/combat_env.py)."""
from bvr_pilots.controller import PilotController
from bvr_pilots.picture import Picture
from otopilot_agent.recording.episode_recorder import agent_annotate, controller_info, decision_channels, make_recorder
from simulator.session import Session


class EpisodeRunner:
    # pilots: {uçak id: Pilot}; id'ler senaryodaki uçaklar. recording_path: kaydın klasörü; None ise kayıt yok (eğitim: hız).
    # insight_columns: kayda her uçak için yazılacak ek sütunlar (ajanın iç bilgileri); kararında olmayan uçakta boş kalır.
    def __init__(self, scenario, pilots, missile_slots, recording_path=None, insight_columns=()):
        aircraft_types = {aircraft_id: agent["type"] for aircraft_id, agent in scenario["agents"].items()}
        self.recorder = make_recorder(scenario, recording_path) if (recording_path is not None) else None
        self.controllers = {aircraft_id: PilotController(aircraft_id, pilot, Picture(missile_slots, aircraft_types),
                                                         channels=decision_channels(insight_columns),
                                                         annotate=agent_annotate(tuple(insight_columns)),
                                                         kind=controller_info(pilot)["kind"],
                                                         is_recording=self.recorder is not None)
                            for aircraft_id, pilot in pilots.items()}
        self.pictures = {aircraft_id: controller.picture for aircraft_id, controller in self.controllers.items()}
        self.session = Session(scenario, self.controllers, recorder=self.recorder)
        self.session.start()

    # Sim bitti mi: süre doldu ya da bir takım bitti ve havada füze yok.
    @property
    def is_over(self):
        return self.session.is_over

    def tick(self):
        self.session.step()

    # Bölüm sonu satırı: tek uçağın ek bir karar satırı, son ölçümün zamanıyla (kayıt yoksa bir şey yapmaz).
    # Karar satırları her kararda bir önceki adımın bilgisini taşır; son adımın sonucu ancak bölüm bitince yazılabilir.
    def record_episode_end(self, aircraft_id, decision):
        if (self.recorder is not None):
            self.recorder.record_annotations(aircraft_id, self.controllers[aircraft_id].annotate(decision))

    def close(self):
        if (self.recorder is not None):
            self.recorder.close()                                                # kayıt dosyalarını kapatır, manifest'i yazar
            self.recorder = None                                                 # ikinci close bir şey yapmaz
