"""Bölüm kaydı: sim'in kaydedicisi (kayıt spesifikasyonu v1) ve pilotların kayda yazdığı kanalların tanımı.
Kaydı oturum döngüsü (simulator/session.py) yazar: başta bir snapshot, sonra her tick: kararlar → step → snapshot.
Karar satırı, kararın dayandığı snapshot'ın zamanıyla yazılır (Recorder son yazılan zamanı kullanır).
"""
from pathlib import Path

from bvr_pilots.controller import DECISION_CHANNELS, decision_annotations
from simulator.recorder import Recorder

RECORDINGS_DIRECTORY = Path(__file__).resolve().parents[3] / "recordings"   # Workspace/recordings (git dışı, görüntüleyici burayı tarar)
RL_CONTROLLER_KINDS = ("AgentPilot", "ModelPilot")   # sinir ağıyla karar veren pilotlar; kalanlar kurallı Python pilotu


MANEUVER_PROBABILITY_PREFIX = "agent_prob_"   # training'deki sütun adı; kayıtta tek distribution kanalı: agent_prob.<manevra>
MANEUVER_PROBABILITY_KEY = "agent_prob"


# Ajan sütununun kanalı (training'deki INSIGHT_COLUMNS adlarından): ateş olasılığı yüzde, ödül kalemleri sayı, *_text metin.
# Manevra olasılıkları (agent_prob_*) ayrı sütun değil, decision_channels'ta tek bir distribution kanalı olur.
def insight_channel(column):
    channel = dict(key=column, type="number", label=column, group="ajan")
    if (column == "agent_fire_prob"):
        channel.update(type="percent", label="at", group="olasılık")
    elif (column == "agent_fire_request"):
        channel.update(type="flag", label="At isteği")
    elif (column == "agent_value"):
        channel.update(label="Beklenti")
    elif (column.startswith("agent_reward_") or column in ("agent_step_reward", "agent_return")):
        channel.update(label=column[len("agent_"):].replace("reward_", "ödül: "), group="ödül")
    elif (column.endswith("_text")):
        channel.update(type="text")
    return channel


def controller_info(pilot):
    pilot_name = type(pilot).__name__
    info = dict(name=pilot_name, kind="rl" if (pilot_name in RL_CONTROLLER_KINDS) else "python")
    return info


# Pilotun kayda yazdığı kanallar: durum, manevra, karar metni + (ajan için) manevra olasılıkları ve iç bilgileri.
def decision_channels(insight_columns=()):
    options = [column[len(MANEUVER_PROBABILITY_PREFIX):] for column in insight_columns
               if (column.startswith(MANEUVER_PROBABILITY_PREFIX))]
    distribution = ([dict(key=MANEUVER_PROBABILITY_KEY, type="distribution", options=options, label="Manevra olasılıkları",
                          group="olasılık")] if (options) else [])
    channels = (list(DECISION_CHANNELS) + distribution
                + [insight_channel(column) for column in insight_columns if (not column.startswith(MANEUVER_PROBABILITY_PREFIX))])
    return channels


# Karar satırındaki agent_prob_<manevra> değerlerini distribution kanalının {manevra: olasılık} değerine toplar.
def group_maneuver_probabilities(annotations):
    probabilities = {key[len(MANEUVER_PROBABILITY_PREFIX):]: value for key, value in annotations.items()
                     if (key.startswith(MANEUVER_PROBABILITY_PREFIX))}
    grouped = {key: value for key, value in annotations.items() if (not key.startswith(MANEUVER_PROBABILITY_PREFIX))}
    if (probabilities):
        grouped[MANEUVER_PROBABILITY_KEY] = probabilities
    return grouped


# PilotController'ın annotate'i: durum, manevra, karar + kararın ajan iç bilgileri (insight), olasılıklar tek dağılımda.
def agent_annotate(insight_columns):
    def annotate(decision):
        insight = decision.insight or {}
        row = dict(decision_annotations(decision))
        row.update({column: insight[column] for column in insight_columns if (insight.get(column, "") != "")})
        return group_maneuver_probabilities(row)
    return annotate


# recording_path: kaydın klasörü, örn. recordings/agent/<deney>/ucuslar/<ad>. Klasör zaten varsa hata: üzerine yazılmaz.
def make_recorder(scenario, recording_path):
    recorder = Recorder(recording_path.parent, scenario=scenario, name=recording_path.name)
    return recorder
