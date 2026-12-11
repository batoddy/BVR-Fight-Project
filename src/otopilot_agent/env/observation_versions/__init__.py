"""Gözlem sürümleri: sürüm adı → gözlemi kuran modül. Model kontrolcüsü (bridge/controllers.py) modeli açarken
model_bilgisi.json'daki sürümün modülünü kullanır; böylece eski bir gözlemle eğitilmiş model kendi girdileriyle beslenir.

Eski bir sürümü eklemek: o sürümün observation.py'si bu klasöre <sürüm adı alt çizgili>.py olarak kopyalanır (ör.
bvr_gozlem_0.py), içindeki OBSERVATION_VERSION o adı taşır ve aşağıdaki VERSIONS'a eklenir. Modül build_observation,
observation_size ve CAN_FIRE_INDEX vermelidir (gözlem ve tetik maskesi).
"""
import importlib

from otopilot_agent.env import observation as current_observation

VERSIONS = {current_observation.OBSERVATION_VERSION: "otopilot_agent.env.observation"}


def observation_module(version):
    if (version not in VERSIONS):
        raise ValueError(f"Bilinmeyen gözlem sürümü {version!r}; kayıtlı sürümler: {sorted(VERSIONS)} "
                         "(eski sürümü eklemek: env/observation_versions/__init__.py)")
    module = importlib.import_module(VERSIONS[version])
    return module


# Bilgi dosyası olmayan (eski) model: gözlem boyu bugünkü sürümle tutuyorsa bugünkü sürüm sayılır.
def version_for_size(observation_size, action_count):
    matching = [version for version in VERSIONS
                if (observation_module(version).observation_size(action_count) == observation_size)]
    version = current_observation.OBSERVATION_VERSION if (current_observation.OBSERVATION_VERSION in matching) else None
    return version
