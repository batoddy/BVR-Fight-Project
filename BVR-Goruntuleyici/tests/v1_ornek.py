"""Testler için kayıt spesifikasyonu v1 klasörü kurar. Satırlar sözlük olarak verilir; metre/fps değerler kaydın
birimine (ft/kt) burada çevrilir, böylece testler beklenen değeri SI biriminde yazabilir."""
import csv
import json
from pathlib import Path

from bvr_protocol import recording as spec

METERS_PER_FOOT = 0.3048
KNOT_PER_FPS = METERS_PER_FOOT * 3600.0 / 1852.0
KNOT_PER_MPS = 3600.0 / 1852.0
CONVERSIONS = {"alt_m": ("alt_ft", 1 / METERS_PER_FOOT), "vel_north_fps": ("vel_north_kt", KNOT_PER_FPS),
               "vel_east_fps": ("vel_east_kt", KNOT_PER_FPS), "vel_down_fps": ("vel_down_kt", KNOT_PER_FPS),
               "tas_mps": ("tas_kt", KNOT_PER_MPS)}
COORDINATES = dict(latitude_reference="WGS84 geodetic", longitude_reference="WGS84",
                   altitude_reference="WGS84 ellipsoid height")


def aircraft(object_id, rows, team="Blue", name=None, columns=None):
    entry = dict(id=object_id, kind="aircraft", name=name or object_id, team=team, type="F16", model="F-16",
                 model_hint="f16", rows=rows, columns=columns)
    return entry


def missile(carrier, slot, rows, team="Blue", columns=None):
    entry = dict(id=f"{carrier}/missile/{slot}", kind="missile", name=f"{carrier}-{slot}", team=team, type="aim120c5",
                 model="AIM-120 AMRAAM", model_hint="aim120", carrier=carrier, slot=slot, rows=rows, columns=columns)
    return entry


def converted(row):
    result = {}
    for key, value in row.items():
        new_key, scale = CONVERSIONS.get(key, (key, None))
        result[new_key] = value * scale if (scale is not None and isinstance(value, (int, float))) else value
    return result


# Bir v1 kaydı yazar. objects: aircraft()/missile() kayıtları (rows boşsa yalnız başlık: atılmamış füze).
# annotations: {uçak id: (kanallar, [satır sözlüğü])}. raw_objects: {nesne id: dosya metni} (bozuk dosya testleri için).
def write_recording(directory, objects, annotations=None, events=(), raw_objects=None):
    directory = Path(directory)
    (directory / spec.OBJECTS_DIRECTORY).mkdir(parents=True, exist_ok=True)
    (directory / spec.ANNOTATIONS_DIRECTORY).mkdir(exist_ok=True)
    entries = []
    for item in objects:
        rows = [converted(row) for row in item["rows"]]
        columns = item["columns"] or list(dict.fromkeys(key for row in rows for key in row)) or ["time_s", "lon_deg", "lat_deg", "alt_ft"]
        file_name = spec.object_file(item["id"])
        raw_text = (raw_objects or {}).get(item["id"])
        if raw_text is not None:
            (directory / file_name).write_text(raw_text, encoding="utf-8")
        else:
            with (directory / file_name).open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=columns)
                writer.writeheader()
                writer.writerows(rows)
        entry = {key: value for key, value in item.items() if key not in ("rows", "columns")}
        entries.append(dict(entry, file=file_name, columns=columns))
    annotation_entries = {}
    for aircraft_id, (channels, rows) in (annotations or {}).items():
        file_name = spec.annotation_file(aircraft_id)
        columns = ["time_s"] + [column for channel in channels for column in spec.channel_columns(channel)]
        with (directory / file_name).open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
        annotation_entries[aircraft_id] = dict(file=file_name, rows=len(rows), channels=channels)
    (directory / spec.EVENTS_FILE).write_text("".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")
    manifest = dict(format=spec.FORMAT, format_version=spec.FORMAT_VERSION, protocol=None, created_at="test",
                    snapshots=0, events=len(events), coordinates=COORDINATES, columns={}, objects=entries,
                    controllers={entry["id"]: dict(name="test", kind="python") for entry in entries if entry["kind"] == "aircraft"},
                    annotations=annotation_entries, files=dict(events=spec.EVENTS_FILE))
    (directory / spec.MANIFEST_FILE).write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return directory
