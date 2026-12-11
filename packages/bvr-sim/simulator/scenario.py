"""Senaryo dosyasını oku ve doğrula; proje yollarını tut."""
import math
import os
from pathlib import Path

import yaml

SIM_DIRECTORY = Path(__file__).resolve().parent
REPOSITORY_ROOT = SIM_DIRECTORY.parents[2]   # packages/bvr-sim/simulator → depo kökü (geliştirme kurulumu)
WORKSPACE = REPOSITORY_ROOT                    # eski adıyla (ölçüm betikleri)
# Kayıtların yazıldığı kök: BVR_RECORDINGS ortam değişkeni ya da depo kökündeki recordings/ (git dışı).
RECORDINGS_DIRECTORY = Path(os.environ.get("BVR_RECORDINGS") or (REPOSITORY_ROOT / "recordings"))
SCENARIO_PATH = SIM_DIRECTORY / "scenario.yaml"


def load_scenario(path=SCENARIO_PATH):
    with Path(path).open(encoding="utf-8-sig") as file:
        return yaml.safe_load(file)


def validate_scenario(scenario):
    world = scenario["world"]
    steps = world["physics_steps_per_tick"]
    if type(steps) is not int or steps < 1:
        raise ValueError("world.physics_steps_per_tick pozitif tam sayı olmalı.")
    for key in ("duration_s", "sleep_s"):
        value = world[key]
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError(f"world.{key} sonlu ve negatif olmayan sayı olmalı.")
    if type(world.get("sensors", False)) is not bool:
        raise ValueError("world.sensors true ya da false olmalı.")
    if not scenario["agents"]:
        raise ValueError("Senaryoda en az bir ajan bulunmalı.")
