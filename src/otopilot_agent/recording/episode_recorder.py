"""Bölümü görüntüleyicinin açacağı biçimde kaydeder: sim'in kendi Recorder'ı + her uçağın kararı (calculations.csv).

Sıra sim'in main.py'si ile aynı: başta bir snapshot, sonra her tick: kararlar → step → snapshot.
Karar satırı, kararın dayandığı snapshot'ın zamanıyla yazılır (Recorder son yazılan zamanı kullanır).
"""
from pathlib import Path

from simulator.recorder import Recorder

RECORDINGS_DIRECTORY = Path(__file__).resolve().parents[3] / "recordings"   # Workspace/recordings (git dışı, görüntüleyici burayı tarar)
CALCULATIONS_SOURCE = "RL ajanı (otopilot_agent: state, phase = manevra, decision = karar)"   # manifest'te hesapların kaynağı


class EpisodeRecorder:
    # recording_path: kaydın klasörü, örn. recordings/agent_trial_<tarih> ya da recordings/agent/<deney>/ucuslar/<ad>.
    # Klasör zaten varsa hata: kayıt üzerine yazılmaz.
    def __init__(self, session, scenario, recording_path):
        self.session = session
        self.recorder = Recorder(recording_path.parent, scenario=scenario, name=recording_path.name,
                                 calculations_source=CALCULATIONS_SOURCE)
        self.recorder.record(session.simulation)                         # ilk snapshot: bölümün başı

    @property
    def directory(self):
        return self.recorder.directory

    def record_decisions(self, aircraft_decisions):
        """aircraft_decisions: {uçak id: dict(state, phase, decision)}. step'ten önce çağrılır; her satırda aynı alanlar olmalı."""
        rows = [dict(id=aircraft_id, **decision) for aircraft_id, decision in aircraft_decisions.items()]
        self.recorder.record_calculations(dict(aircraft=rows))   # görüntüleyici: state = durum, phase = manevra, decision = karar metni

    def record_step(self):
        self.recorder.record(self.session.simulation)            # step'ten sonra: uçaklar, füzeler, olaylar

    def close(self):
        self.recorder.close()                                    # dosyaları kapatır, manifest'i son sayılarla yazar

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
