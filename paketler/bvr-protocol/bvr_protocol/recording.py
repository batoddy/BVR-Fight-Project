"""Kayıt spesifikasyonu v1: klasör düzeni, dosya adları, manifest doğrulama. Mantık yok; yalnız sözleşmenin sabitleri.

<kayıt>/
  manifest.json              kayıt neyi içeriyor (nesneler, kontrolcüler, kanallar, birimler)
  objects/<nesne>.csv        nesne telemetrisi; nesnenin türü/takımı/modeli manifest'te, dosya adı anlam taşımaz
  events.jsonl               olaylar
  annotations/<uçak>.csv     o uçağın kontrolcüsünün kanalları (time_s + bildirilen anahtarlar)
"""
import json
import re
from functools import lru_cache
from importlib import resources

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

FORMAT = "bvr-recording"
FORMAT_VERSION = "1.0"
MANIFEST_FILE = "manifest.json"
EVENTS_FILE = "events.jsonl"
OBJECTS_DIRECTORY = "objects"
ANNOTATIONS_DIRECTORY = "annotations"
TIME_COLUMN = "time_s"
CHANNEL_TYPES = ("text", "number", "percent", "flag", "maneuver", "distribution", "ring", "cone", "line", "json")
COLUMNLESS_CHANNEL_TYPES = ("cone", "line")   # kendi sütunu yok: başka kanalların değerlerinden çizilir
SCHEMA_DIRECTORY = ("schemas", "recording-v1")


# Nesne id'sinden dosya adı: 'blue/missile/0' → 'objects/blue_missile_0.csv'. Ad yalnız tekil olmak içindir.
def object_file(object_id):
    file_name = f"{OBJECTS_DIRECTORY}/{safe_name(object_id)}.csv"
    return file_name


def annotation_file(aircraft_id):
    file_name = f"{ANNOTATIONS_DIRECTORY}/{safe_name(aircraft_id)}.csv"
    return file_name


def safe_name(identifier):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f\s]', "_", identifier)
    return name


# Kanalın CSV sütunları: distribution her seçenek için '<key>.<seçenek>', cone/line sütunsuz, diğerleri '<key>'.
def channel_columns(channel):
    columns = [channel["key"]]
    if (channel["type"] == "distribution"):
        columns = [f"{channel['key']}.{option}" for option in channel["options"]]
    elif (channel["type"] in COLUMNLESS_CHANNEL_TYPES):
        columns = []
    return columns


def is_v1_manifest(manifest):
    is_v1 = (isinstance(manifest, dict) and manifest.get("format") == FORMAT
             and str(manifest.get("format_version", "")).startswith("1."))
    return is_v1


def load_schema(name):
    schema = json.loads(resources.files(__package__).joinpath(*SCHEMA_DIRECTORY, name).read_text(encoding="utf-8"))
    return schema


@lru_cache(maxsize=None)
def manifest_validator():
    channel_schema = load_schema("channel.schema.json")
    registry = Registry().with_resource("channel.schema.json", Resource.from_contents(channel_schema))
    manifest_schema = load_schema("manifest.schema.json")
    registry = registry.with_resource(manifest_schema["$id"], Resource.from_contents(manifest_schema))
    registry = registry.with_resource(channel_schema["$id"], Resource.from_contents(channel_schema))
    validator = Draft202012Validator(manifest_schema, registry=registry)
    return validator


# Manifest'in şemaya uymayan yerleri: [(yol, açıklama)]. Kanal türü bilinmiyorsa da bildirilir (uyarı niteliğinde).
def manifest_errors(manifest):
    errors = [("/".join(str(part) for part in error.absolute_path) or "(kök)", error.message)
              for error in manifest_validator().iter_errors(manifest)]
    for aircraft_id, annotation in (manifest.get("annotations") or {}).items():
        for channel in annotation.get("channels", []):
            if (channel.get("type") not in CHANNEL_TYPES):
                errors.append((f"annotations/{aircraft_id}/{channel.get('key')}", f"bilinmeyen kanal türü {channel.get('type')!r}"))
    return errors
