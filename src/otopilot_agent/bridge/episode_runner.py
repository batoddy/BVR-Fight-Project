"""Bir bölümü koşar. Her tick: her pilot kendi Picture'ından karar verir → kararlar kaydedilir → tek step → Picture'lar güncellenir.
tick(): RL ortamı adım adım sürer (bir karar = birkaç tick). run(): deneme ve değerlendirme uçuşu baştan sona koşar."""
from dataclasses import dataclass

from otopilot_agent.bridge.picture import Picture
from otopilot_agent.bridge.session import Session
from otopilot_agent.recording.episode_recorder import EpisodeRecorder


@dataclass
class EpisodeResult:
    duration_s: float
    health: dict                  # {uçak id: bölüm sonundaki sağlık}; 0 = vuruldu / yere çarptı
    events: list                  # [(zaman s, uçak id, olay)]: bölümdeki tüm olaylar sırayla
    recording_directory: object   # kayıt yoksa None


class EpisodeRunner:
    # recording_path: kaydın klasörü (Path); None ise kayıt yok (eğitim: hız).
    def __init__(self, scenario, pilots, max_missile_slots, recording_path=None):
        self.session = Session(scenario)
        self.pilots = pilots                                                     # {uçak id: Pilot}; id'ler senaryodaki uçaklar
        aircraft_types = {aircraft_id: agent["type"] for aircraft_id, agent in scenario["agents"].items()}
        self.pictures = {aircraft_id: Picture(max_missile_slots, aircraft_types) for aircraft_id in pilots}
        self.recorder = None
        if (recording_path is not None):
            self.recorder = EpisodeRecorder(self.session, scenario, recording_path)
        self.events = []
        self._update_pictures()                                                  # ilk paket: spawn durumu

    @property
    def is_over(self):
        return self.session.simulation.finished()                                # süre doldu ya da bir takım bitti, havada füze yok

    def tick(self):
        decisions = {aircraft_id: pilot.decide(self.pictures[aircraft_id]) for aircraft_id, pilot in self.pilots.items()}
        if (self.recorder is not None):
            self.recorder.record_decisions({aircraft_id: dict(state=decision.state, phase=decision.phase,
                                                              decision=decision.decision)
                                            for aircraft_id, decision in decisions.items()})
        commands = [decision.command.to_sim(aircraft_id) for aircraft_id, decision in decisions.items()]
        launches = [dict(id=aircraft_id, target_id=decision.fire_target_id)
                    for aircraft_id, decision in decisions.items() if decision.fire_target_id is not None]
        self.session.step(commands, launches)
        if (self.recorder is not None):
            self.recorder.record_step()
        self._update_pictures()

    def run(self, stop_when=None):
        """is_over ya da stop_when(runner) doğru olana kadar tick atar."""
        while not (self.is_over or (stop_when is not None and stop_when(self))):
            self.tick()
        result = EpisodeResult(duration_s=self.session.time_s,
                               health={aircraft_id: picture.health for aircraft_id, picture in self.pictures.items()},
                               events=self.events,
                               recording_directory=self.recorder.directory if self.recorder is not None else None)
        return result

    def _update_pictures(self):
        for aircraft_id, picture in self.pictures.items():
            picture.update(self.session.packet(aircraft_id), self.session.time_s)
            self.events += [(self.session.time_s, aircraft_id, event) for event in picture.events]

    def close(self):
        if (self.recorder is not None):
            self.recorder.close()                                                # kayıt dosyalarını kapatır, manifest'i yazar
            self.recorder = None                                                 # ikinci close bir şey yapmaz

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()


def fired_missile_states(runner):
    """Atılmış (uçuşta ya da bitmiş) tüm füzelerin durumları, iki uçağınki birlikte."""
    own_missiles = [missile for picture in runner.pictures.values() for missile in picture.own_missiles]
    fired_states = [missile.state for missile in own_missiles if missile.state in ("in_flight", "ended")]
    return fired_states


def has_fired(runner, aircraft_id):
    """Bu uçak en az bir füze attı mı (füze uçuşta ya da bitmiş)."""
    own_missiles = runner.pictures[aircraft_id].own_missiles
    is_fired = any(missile.state in ("in_flight", "ended") for missile in own_missiles)
    return is_fired


def fired_missiles_are_over(runner):
    """En az bir füze atıldı ve atılanların hiçbiri uçuşta değil."""
    fired_states = fired_missile_states(runner)
    is_over = (bool(fired_states) and "in_flight" not in fired_states)
    return is_over


def fire_time_limit_passed(runner, fire_time_limit_s):
    """fire_time_limit_s doldu ve hiç atış olmadı (config/agent.yaml → episode)."""
    is_passed = (not fired_missile_states(runner) and runner.session.time_s >= fire_time_limit_s)
    return is_passed


def evasion_episode_is_over(runner, fire_time_limit_s):
    """L0 bitişi: atılan füze bitti ya da süre içinde atış olmadı."""
    is_over = (fired_missiles_are_over(runner) or fire_time_limit_passed(runner, fire_time_limit_s))
    return is_over
