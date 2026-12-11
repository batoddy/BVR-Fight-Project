"""Eski kayıtları (simülatörün schema_version 3/4 biçimi) kayıt spesifikasyonu v1'e çevirir. Kaynak klasöre dokunmaz.

  python packages/bvr-viewer/kayit_donustur.py <eski kayıt ya da kayıt kökü> <hedef kök>

Kaynak bir kayıt klasörüyse tek kayıt, değilse altındaki bütün kayıtlar (klasör yapısı korunarak) çevrilir.
Eski biçim:  "<model> (<ad>--<uçak>[--<slot>]) [<Takım>].csv" nesne dosyaları, calculations.csv (bütün uçaklar tek dosyada)
v1:          objects/<id>.csv, annotations/<uçak>.csv, nesne ve kanal bilgisi manifest'te
Sayılar değişmez: nesne satırları ve olaylar aynen, hesap hücreleri aynen taşınır.
"""
import csv
import json
import re
import sys
from pathlib import Path

from bvr_protocol import recording as spec
from bvr_protocol.channels import GROUP_DECISION, GROUP_ENGAGEMENT, GROUP_GEOMETRY, GROUP_THREAT, infer_channel

# Eski (protokol v2 dönemi) C++ kayıtlarının calculations.csv anahtarları ve kanal türleri. Bugün C++ bunları hello_ack'te kendisi bildirir.
CPP_V2_CHANNELS = (
    dict(key="target_id", type="text", label="Hedef", group=GROUP_DECISION),
    dict(key="state", type="text", label="Durum", group=GROUP_DECISION),
    dict(key="phase", type="text", label="Manevra", group=GROUP_DECISION),
    dict(key="decision", type="text", label="Karar", group=GROUP_DECISION),
    dict(key="range_2d_nm", type="number", unit="NM", label="Menzil (yatay)", group=GROUP_ENGAGEMENT),
    dict(key="range_3d_nm", type="number", unit="NM", label="Menzil", group=GROUP_ENGAGEMENT),
    dict(key="ata_deg", type="number", unit="deg", label="ATA", group=GROUP_ENGAGEMENT),
    dict(key="aspect_deg", type="number", unit="deg", label="Aspect", group=GROUP_ENGAGEMENT),
    dict(key="bearing_deg", type="number", unit="deg", label="Kerteriz", group=GROUP_ENGAGEMENT),
    dict(key="rate_of_closure_kt", type="number", unit="kt", label="Yaklaşma hızı", group=GROUP_ENGAGEMENT),
    dict(key="enemy_closing_kt", type="number", unit="kt", label="Düşmanın yaklaşma hızı", group=GROUP_ENGAGEMENT),
    dict(key="los_north_nm", type="number", unit="NM", label="Görüş hattı kuzey", group=GROUP_ENGAGEMENT),
    dict(key="los_east_nm", type="number", unit="NM", label="Görüş hattı doğu", group=GROUP_ENGAGEMENT),
    dict(key="los_down_nm", type="number", unit="NM", label="Görüş hattı aşağı", group=GROUP_ENGAGEMENT),
    dict(key="a_pole_nm", type="number", unit="NM", label="A-pole", group=GROUP_ENGAGEMENT),
    dict(key="f_pole_nm", type="number", unit="NM", label="F-pole", group=GROUP_ENGAGEMENT),
    dict(key="wez_min_range_nm", type="number", unit="NM", label="WEZ en az", group=GROUP_ENGAGEMENT),
    dict(key="enemy_in_my_wez", type="flag", label="Düşman WEZ'imde", group=GROUP_ENGAGEMENT),
    dict(key="me_in_enemy_wez", type="flag", label="Ben düşman WEZ'inde", group=GROUP_ENGAGEMENT),
    dict(key="wez_max_range_nm", type="ring", unit="NM", center="self", style="wez", label="WEZ", group=GROUP_GEOMETRY),
    dict(key="stern_wez_nm", type="ring", unit="NM", center="target", style="stern_wez", label="Stern WEZ", group=GROUP_GEOMETRY),
    dict(key="nez_nm", type="ring", unit="NM", center="target", style="nez", label="NEZ", group=GROUP_GEOMETRY),
    dict(key="mar_nm", type="ring", unit="NM", center="target", style="mar", label="MAR", group=GROUP_GEOMETRY),
    dict(key="dr_nm", type="ring", unit="NM", center="target", style="dr", label="DR", group=GROUP_GEOMETRY),
    dict(key="dor_nm", type="ring", unit="NM", center="target", style="dor", label="DOR", group=GROUP_GEOMETRY),
    dict(key="tr_nm", type="ring", unit="NM", center="target", style="tr", label="TR", group=GROUP_GEOMETRY),
    dict(key="msr_nm", type="ring", unit="NM", center="target", style="msr", label="MSR", group=GROUP_GEOMETRY),
    dict(key="radar_range_nm", type="number", unit="NM", label="Radar menzili", group=GROUP_GEOMETRY),
    dict(key="radar_gimbal_deg", type="number", unit="deg", label="Radar yarım açısı", group=GROUP_GEOMETRY),
    dict(key="radar", type="cone", center="self", range_key="radar_range_nm", half_angle_key="radar_gimbal_deg",
         label="Radar", group=GROUP_GEOMETRY),
    dict(key="threat_range_nm", type="number", unit="NM", label="Tehdit füzesi menzili", group=GROUP_THREAT),
    dict(key="threat_mach", type="number", label="Tehdit füzesi Mach", group=GROUP_THREAT),
    dict(key="threat_pitbull", type="flag", label="Tehdit pitbull", group=GROUP_THREAT),
    dict(key="pitbull_missile_slots", type="json", label="Pitbull füze slotları", group=GROUP_THREAT),
)
CPP_V2_CONTROLLER = dict(name="otopilot (C++ FSM)", kind="cpp")

KNOWN_CHANNELS = {channel["key"]: channel for channel in CPP_V2_CHANNELS}
OLD_CALCULATIONS = "calculations.csv"
OLD_FILE_NAME = re.compile(r"(?P<model>.+?) \((?P<callsign>[^()]*)\) \[(?P<team>[^\[\]]+)\]")
OLD_RL_CONTROLLER = dict(name="RL ortamı (eski kayıt: pilot bilinmiyor)", kind="python")


def is_old_recording(directory):
    manifest_path = directory / spec.MANIFEST_FILE
    is_old = False
    if (manifest_path.is_file()):
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        is_old = (not spec.is_v1_manifest(manifest) and any(directory.glob("*.csv")))
    return is_old


# source_root altındaki eski kayıtları target_root altına aynı göreli yolla çevirir. Dönüş: çevrilen kayıt sayısı.
def convert_tree(source_root, target_root):
    source_root, target_root = Path(source_root), Path(target_root)
    directories = [source_root] if (is_old_recording(source_root)) else sorted(
        path.parent for path in source_root.rglob(spec.MANIFEST_FILE) if (is_old_recording(path.parent)))
    for directory in directories:
        relative = directory.relative_to(source_root) if (directory != source_root) else Path(directory.name)
        convert_recording(directory, target_root / relative)
    return len(directories)


def convert_recording(source, target):
    old_manifest = json.loads((source / spec.MANIFEST_FILE).read_text(encoding="utf-8"))
    scenario = old_manifest.get("scenario") or {}
    target.mkdir(parents=True)
    (target / spec.OBJECTS_DIRECTORY).mkdir()
    (target / spec.ANNOTATIONS_DIRECTORY).mkdir()
    objects = [convert_object(source, target, entry, scenario) for entry in old_objects(source, old_manifest)]
    events_path = source / spec.EVENTS_FILE
    (target / spec.EVENTS_FILE).write_bytes(events_path.read_bytes() if (events_path.is_file()) else b"")
    aircraft_ids = [entry["id"] for entry in objects if (entry["kind"] == "aircraft")]
    is_cpp = ("C++" in str((old_manifest.get("calculations") or {}).get("source", "C++")))
    annotations = convert_calculations(source, target, aircraft_ids, is_cpp)
    controller = CPP_V2_CONTROLLER if (is_cpp) else OLD_RL_CONTROLLER
    manifest = dict(
        format=spec.FORMAT, format_version=spec.FORMAT_VERSION, protocol="2" if (is_cpp) else None,
        producer=dict(name="kayit_donustur", version="1", source_schema_version=old_manifest.get("schema_version")),
        created_at=old_manifest.get("created_at", ""), snapshots=old_manifest.get("snapshots", 0),
        events=old_manifest.get("events", 0), coordinates=old_manifest["coordinates"],
        conversions=old_manifest.get("conversions", ""), columns=old_manifest.get("columns", {}),
        simulation=old_manifest.get("simulation", {}), scenario=old_manifest.get("scenario"),
        live=old_manifest.get("live"), objects=objects,
        controllers={aircraft_id: dict(controller) for aircraft_id in aircraft_ids},
        annotations=annotations, files=dict(events=spec.EVENTS_FILE))
    (target / spec.MANIFEST_FILE).write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


# Eski manifest'in objects listesi; yoksa (çok eski kayıt) dosya adından.
def old_objects(source, old_manifest):
    entries = old_manifest.get("objects")
    if (not entries):
        entries = [object_from_file_name(path) for path in sorted(source.glob("*.csv")) if (path.name != OLD_CALCULATIONS)]
    return entries


def object_from_file_name(path):
    match = OLD_FILE_NAME.fullmatch(path.stem)
    if (match is None):
        raise ValueError(f"Eski kayıt dosya adı çözülemedi: {path.name}")
    parts = match["callsign"].split("--")
    is_missile = (len(parts) > 2)
    entry = dict(file=path.name, kind="missile" if (is_missile) else "aircraft", key=parts[1], name=parts[0],
                 team=match["team"], model=match["model"])
    if (is_missile):
        entry.update(carrier=parts[1], ammo_id=int(parts[2]))
    return entry


# Bir nesne dosyasını objects/'e aynen kopyalar; v1 nesne kaydını döner.
def convert_object(source, target, entry, scenario):
    agents = scenario.get("agents") or {}
    if (entry["kind"] == "aircraft"):
        object_id = entry["key"]
        result = dict(id=object_id, kind="aircraft", name=entry["name"], team=entry["team"],
                      type=(agents.get(object_id) or {}).get("type", "F16"), model=entry["model"],
                      model_hint=model_hint(entry["model"]))
        if ("ammo" in entry):
            result["ammo"] = entry["ammo"]
    else:
        carrier, slot = entry["carrier"], int(entry["ammo_id"])
        object_id = f"{carrier}/missile/{slot}"
        result = dict(id=object_id, kind="missile", name=f"{entry['name']}-{slot}", team=entry["team"],
                      type=missile_profile(agents.get(carrier) or {}, slot), model=entry["model"],
                      model_hint=model_hint(entry["model"]), carrier=carrier, slot=slot)
    file_name = spec.object_file(object_id)
    source_bytes = (source / entry["file"]).read_bytes()
    (target / file_name).write_bytes(source_bytes)
    header = source_bytes.split(b"\n", 1)[0].decode("utf-8-sig").strip()
    result.update(file=file_name, columns=entry.get("columns") or next(csv.reader([header]), []))
    return result


def model_hint(model):
    upper = model.upper()
    hint = ("f16" if (re.match(r"^F[- ]?16", upper)) else "aim120" if (upper.startswith(("AIM-120", "AMRAAM")))
            else "generic")
    return hint


# Senaryodaki ammo sırasından slotun füze profili (sim slotları bu sırayla dizer).
def missile_profile(agent, slot):
    profiles = [profile for profile, count in (agent.get("ammo") or {}).items() for _ in range(int(count))]
    profile = profiles[slot] if (slot < len(profiles)) else "bilinmiyor"
    return profile


# calculations.csv'yi uçak başına annotations/<uçak>.csv'ye böler. Hücreler aynen taşınır.
def convert_calculations(source, target, aircraft_ids, is_cpp):
    path = source / OLD_CALCULATIONS
    annotations = {}
    if (path.is_file()):
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            keys = [key for key in (reader.fieldnames or []) if (key not in ("time_s", "id"))]
            rows = list(reader)
        for aircraft_id in aircraft_ids:
            aircraft_rows = [rename_probability_columns(row) for row in rows if (row["id"] == aircraft_id)]
            channels = declared_channels(keys, aircraft_rows, is_cpp)
            columns = [spec.TIME_COLUMN] + [column for channel in channels for column in spec.channel_columns(channel)]
            file_name = spec.annotation_file(aircraft_id)
            with (target / file_name).open("x", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(aircraft_rows)
            annotations[aircraft_id] = dict(file=file_name, rows=len(aircraft_rows), channels=channels)
    return annotations


# Eski RL kaydı: agent_prob_<manevra> sütunları v1'de tek distribution kanalının agent_prob.<manevra> sütunlarıdır.
OLD_PROBABILITY_PREFIX = "agent_prob_"
PROBABILITY_KEY = "agent_prob"


def rename_probability_columns(row):
    renamed = {(PROBABILITY_KEY + "." + key[len(OLD_PROBABILITY_PREFIX):] if (key.startswith(OLD_PROBABILITY_PREFIX)) else key): value
               for key, value in row.items()}
    return renamed


# C++ kaydı: CPP_V2_CHANNELS sırası, ardından bilinmeyen anahtarlar. RL kaydı: sütun sırası; manevra olasılıkları tek dağılım kanalı.
def declared_channels(keys, rows, is_cpp):
    channels = [dict(channel) for channel in CPP_V2_CHANNELS] if (is_cpp) else []
    declared = {channel["key"] for channel in channels}
    options = [key[len(OLD_PROBABILITY_PREFIX):] for key in keys if (key.startswith(OLD_PROBABILITY_PREFIX))]
    for key in keys:
        if (key.startswith(OLD_PROBABILITY_PREFIX) and PROBABILITY_KEY not in declared):
            channels.append(dict(key=PROBABILITY_KEY, type="distribution", options=options, label="Manevra olasılıkları",
                                 group="olasılık"))
            declared.add(PROBABILITY_KEY)
        elif (not key.startswith(OLD_PROBABILITY_PREFIX) and key not in declared):
            channels.append(infer_channel(key, [row[key] for row in rows], KNOWN_CHANNELS))
    return channels


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if (len(sys.argv) != 3):
        sys.exit(__doc__)
    count = convert_tree(sys.argv[1], sys.argv[2])
    print(f"{count} kayıt çevrildi → {sys.argv[2]}")
