"""Bir bölümü tick tick koşar. Her tick: her pilot kendi Picture'ından karar verir → kararlar kaydedilir → tek step →
Picture'lar güncellenir. RL ortamı bir karar adımında birkaç tick atar (env/combat_env.py)."""
from otopilot_agent.bridge.picture import Picture
from otopilot_agent.bridge.session import Session
from otopilot_agent.recording.episode_recorder import EpisodeRecorder


class EpisodeRunner:
    # pilots: {uçak id: Pilot}; id'ler senaryodaki uçaklar. recording_path: kaydın klasörü; None ise kayıt yok (eğitim: hız).
    # insight_columns: kayda her uçak için yazılacak ek sütunlar (ajanın iç bilgileri); kararında olmayan uçağa boş yazılır.
    def __init__(self, scenario, pilots, missile_slots, recording_path=None, insight_columns=()):
        self.session = Session(scenario)
        self.pilots = pilots
        self.insight_columns = tuple(insight_columns)
        aircraft_types = {aircraft_id: agent["type"] for aircraft_id, agent in scenario["agents"].items()}
        self.pictures = {aircraft_id: Picture(missile_slots, aircraft_types) for aircraft_id in pilots}
        self.recorder = None
        if (recording_path is not None):
            self.recorder = EpisodeRecorder(self.session, scenario, recording_path)
        self._update_pictures()                                                  # ilk paket: spawn durumu

    # Sim bitti mi: süre doldu ya da bir takım bitti ve havada füze yok.
    @property
    def is_over(self):
        return self.session.simulation.finished()

    def tick(self):
        decisions = {aircraft_id: pilot.decide(self.pictures[aircraft_id]) for aircraft_id, pilot in self.pilots.items()}
        if (self.recorder is not None):
            self.recorder.record_decisions({aircraft_id: self.decision_row(decision)
                                            for aircraft_id, decision in decisions.items()})
        commands = [decision.command.to_sim(aircraft_id) for aircraft_id, decision in decisions.items()]
        launches = [dict(id=aircraft_id, target_id=decision.fire_target_id)
                    for aircraft_id, decision in decisions.items() if decision.fire_target_id is not None]
        self.session.step(commands, launches)
        if (self.recorder is not None):
            self.recorder.record_step()
        self._update_pictures()
        for aircraft_id, pilot in self.pilots.items():
            pilot.on_step(self.pictures[aircraft_id])

    # Bölüm sonu satırı: tek uçağın ek bir karar satırı, son ölçümün zamanıyla (kayıt yoksa bir şey yapmaz).
    # Karar satırları her kararda bir önceki adımın bilgisini taşır; son adımın sonucu ancak bölüm bitince yazılabilir.
    def record_episode_end(self, aircraft_id, decision):
        if (self.recorder is not None):
            self.recorder.record_decisions({aircraft_id: self.decision_row(decision)})

    # Kayıt satırı: durum, manevra, karar metni + ek sütunlar (yoksa boş).
    def decision_row(self, decision):
        insight = decision.insight or {}
        row = dict(state=decision.state, phase=decision.phase, decision=decision.decision,
                   **{column: insight.get(column, "") for column in self.insight_columns})
        return row

    def _update_pictures(self):
        for aircraft_id, picture in self.pictures.items():
            picture.update(self.session.packet(aircraft_id), self.session.time_s)

    def close(self):
        if (self.recorder is not None):
            self.recorder.close()                                                # kayıt dosyalarını kapatır, manifest'i yazar
            self.recorder = None                                                 # ikinci close bir şey yapmaz
