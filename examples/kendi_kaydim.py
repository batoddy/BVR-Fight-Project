"""Örnek: simülatör olmadan, kendi verinden görüntüleyicinin açacağı bir kayıt yazmak (kayıt spesifikasyonu v1).
Rehber: docs/rehberler/02_kayit_ve_goruntuleyici.md

Uydurma bir uçuş: blue düz kuzeye uçar, red çember çizer; blue 20. saniyede bir füze atar, füze 50. saniyede red'i vurur.
Kanallar: metin (durum), sayı (menzil), yüzde (güven), halka (sensör menzili), dağılım (niyet).

    .venv\\Scripts\\python.exe examples\\kendi_kaydim.py
    .venv\\Scripts\\python.exe packages\\bvr-viewer\\viewer.py --recording recordings\\ornek_kendi_kaydim
"""
import csv
import json
import math
import shutil
from datetime import datetime

from bvr_protocol import recording as spec
from simulator.scenario import RECORDINGS_DIRECTORY

DIRECTORY = RECORDINGS_DIRECTORY / "ornek_kendi_kaydim"
OBJECT_COLUMNS = ["time_s", "lat_deg", "lon_deg", "alt_ft", "roll_deg", "pitch_deg", "yaw_deg", "mach", "tas_kt"]
CHANNELS = [dict(key="durum", type="text", label="Durum", group="karar"),
            dict(key="menzil_nm", type="number", unit="NM", label="Hedefe menzil", group="angajman"),
            dict(key="guven", type="percent", label="Güven", group="karar"),
            dict(key="sensor_km", type="ring", unit="km", center="self", style="sensor", label="Sensör menzili", group="geometri"),
            dict(key="niyet", type="distribution", options=["takip", "kaçış"], label="Niyet", group="olasılık")]


def blue_at(time_s):
    return dict(lat_deg=59.0 + time_s * 0.0025, lon_deg=18.0, alt_ft=30000.0, roll_deg=0.0, pitch_deg=0.0, yaw_deg=0.0,
                mach=0.9, tas_kt=520.0)


def red_at(time_s):
    angle = time_s / 30.0
    return dict(lat_deg=59.35 + 0.05 * math.sin(angle), lon_deg=18.0 + 0.1 * math.cos(angle), alt_ft=31000.0, roll_deg=-30.0,
                pitch_deg=0.0, yaw_deg=(math.degrees(angle) + 180.0) % 360.0, mach=0.85, tas_kt=490.0)


def write_csv(path, columns, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def main():
    if (DIRECTORY.exists()):
        shutil.rmtree(DIRECTORY)
    (DIRECTORY / spec.OBJECTS_DIRECTORY).mkdir(parents=True)
    (DIRECTORY / spec.ANNOTATIONS_DIRECTORY).mkdir()
    times = [index * 0.5 for index in range(0, 121)]                         # 60 s, 2 Hz
    missile_times = [time_s for time_s in times if (20.0 <= time_s <= 50.0)]
    objects = [dict(id="blue", kind="aircraft", name="Mavi-1", team="Blue", type="F16", model="F-16", model_hint="f16"),
               dict(id="red", kind="aircraft", name="Kırmızı-1", team="Red", type="F16", model="F-16", model_hint="f16"),
               dict(id="blue/missile/0", kind="missile", name="Mavi-1-0", team="Blue", type="aim120c5", model="AIM-120 AMRAAM",
                    model_hint="aim120", carrier="blue", slot=0)]
    tracks = {"blue": [dict(time_s=t, **blue_at(t)) for t in times],
              "red": [dict(time_s=t, **red_at(t)) for t in times],
              "blue/missile/0": [dict(time_s=t, **{key: blue_at(20.0)[key] + (red_at(50.0)[key] - blue_at(20.0)[key]) * (t - 20.0) / 30.0
                                                   for key in ("lat_deg", "lon_deg", "alt_ft")},
                                      roll_deg=0.0, pitch_deg=0.0, yaw_deg=0.0, mach=3.0, tas_kt=1900.0) for t in missile_times]}
    for entry in objects:
        entry.update(file=spec.object_file(entry["id"]), columns=OBJECT_COLUMNS)
        write_csv(DIRECTORY / entry["file"], OBJECT_COLUMNS, tracks[entry["id"]])
    events = [dict(seq=1, sim_time_s=20.0, agent="blue", type="launch_accepted", slot=0, ammo=0, target_id="red"),
              dict(seq=2, sim_time_s=50.0, agent="blue", type="missile_hit", slot=0, ammo=0, target_id="red")]
    (DIRECTORY / spec.EVENTS_FILE).write_text("".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")
    columns = [spec.TIME_COLUMN] + [column for channel in CHANNELS for column in spec.channel_columns(channel)]
    rows = []
    for time_s in times[::2]:                                                 # saniyede bir karar
        blue, red = blue_at(time_s), red_at(time_s)
        range_nm = math.hypot(red["lat_deg"] - blue["lat_deg"], (red["lon_deg"] - blue["lon_deg"]) * math.cos(math.radians(59))) * 60
        chase = 0.8 if (time_s >= 20.0) else 0.4
        rows.append({"time_s": time_s, "durum": "DESTEK" if (time_s >= 20.0) else "YAKLAŞ", "menzil_nm": round(range_nm, 2),
                     "guven": chase, "sensor_km": 40.0, "niyet.takip": chase, "niyet.kaçış": round(1 - chase, 2)})
    write_csv(DIRECTORY / spec.annotation_file("blue"), columns, rows)
    manifest = dict(format=spec.FORMAT, format_version=spec.FORMAT_VERSION, protocol=None,
                    producer=dict(name="kendi_kaydim örneği", version="1"), created_at=datetime.now().isoformat(timespec="seconds"),
                    snapshots=len(times), events=len(events),
                    coordinates=dict(latitude_reference="WGS84 geodetic", longitude_reference="WGS84",
                                     altitude_reference="WGS84 ellipsoid height"),
                    columns={"time_s": dict(unit="s"), "alt_ft": dict(unit="ft"), "tas_kt": dict(unit="kt")},
                    objects=objects, controllers=dict(blue=dict(name="kendi algoritmam", kind="python"),
                                                      red=dict(name="hedef", kind="python")),
                    annotations=dict(blue=dict(file=spec.annotation_file("blue"), rows=len(rows), channels=CHANNELS)),
                    files=dict(events=spec.EVENTS_FILE))
    errors = spec.manifest_errors(manifest)                                     # şemaya uyuyor mu
    if (errors):
        raise SystemExit(f"Manifest şemaya uymuyor: {errors}")
    (DIRECTORY / spec.MANIFEST_FILE).write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Kayıt yazıldı:", DIRECTORY)


if __name__ == "__main__":
    main()
