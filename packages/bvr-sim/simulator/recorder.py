"""Kayıt spesifikasyonu v1 (packages/bvr-protocol/KAYIT_SPESIFIKASYONU_V1.md) biçiminde kaydeder.
Ölçümler ft/kt; kontrolcü kanalları kontrolcünün bildirdiği birimle.

  objects/<nesne>.csv       uçak ve füze telemetrisi (konum/yönelim + ham BVR alanları); nesnenin bilgisi manifest'te
  events.jsonl              fırlatma, isabet, kayıp, sağlık değişimi
  annotations/<uçak>.csv    o uçağın kontrolcüsünün kanalları (ait olduğu ölçümün zamanıyla)
  manifest.json             senaryo, birimler, koordinat referansı, sütunlar, nesneler, kontrolcüler, kanal şemaları

Yalnız birim dönüşümü yapılır; türetilmiş ölçüm hesaplanmaz.
"""
import csv
import json
from datetime import datetime
from pathlib import Path

from bvr_protocol import recording as spec
from bvr_protocol.channels import infer_channel
from simulator.physics.jsbsim_model import PHYSICS_DT_S

METERS_PER_FOOT = 0.3048
FPS_TO_KNOT = METERS_PER_FOOT * 3600.0 / 1852.0

TIME_COLUMN = ("time_s", "s")

# (sütun, JSBSim property, birim, çarpan). Enlem WGS84 jeodezik, irtifa h-sl-ft (eski sim'deki ölçümle aynı referans).
POSE_COLUMNS = (
    ("lat_deg", "position/lat-geod-deg", "deg", 1.0),
    ("lon_deg", "position/long-gc-deg", "deg", 1.0),
    ("alt_ft", "position/h-sl-ft", "ft", 1.0),
    ("roll_deg", "attitude/phi-deg", "deg", 1.0),
    ("pitch_deg", "attitude/theta-deg", "deg", 1.0),
    ("yaw_deg", "attitude/psi-deg", "deg", 1.0),
    ("mach", "velocities/mach", "-", 1.0),
)
EXTRA_COLUMNS = (
    ("tas_kt", "velocities/vtrue-kts", "kt", 1.0),
    ("vel_north_kt", "velocities/v-north-fps", "kt", FPS_TO_KNOT),
    ("vel_east_kt", "velocities/v-east-fps", "kt", FPS_TO_KNOT),
    ("vel_down_kt", "velocities/v-down-fps", "kt", FPS_TO_KNOT),
    ("load_factor_g", "forces/load-factor", "-", 1.0),
    ("fuel_lb", "propulsion/total-fuel-lbs", "lb", 1.0),
)
MPS_TO_KNOT = 3600.0 / 1852.0
# Füze: uçakla aynı adlar (görüntüleyici aynı okur), JSBSim yerine füze modelinden. (sütun, kaynak, birim)
MISSILE_COLUMNS = (
    ("lat_deg", "füze ECEF → WGS84 jeodezik", "deg"), ("lon_deg", "aynı", "deg"),
    ("alt_ft", "elipsoid yüksekliği", "ft"), ("roll_deg", "nokta kütle: 0", "deg"),
    ("pitch_deg", "uçuş yolu açısı", "deg"), ("yaw_deg", "iz açısı", "deg"), ("mach", "ISA ses hızına göre", "-"),
    ("tas_kt", "hız (hava durgun)", "kt"), ("vel_north_kt", "NED hız", "kt"), ("vel_east_kt", "NED hız", "kt"),
    ("vel_down_kt", "NED hız", "kt"), ("load_factor_g", "güdüm yükü (hıza dik)", "g"),
    ("missile_time_s", "füzenin uçuş süresi; atışta 0", "s"),
    ("guidance_mode", "none / datalink / inertial / seeker", "-"),
    ("is_locked", "hedefe kilitli mi (1/0): datalink ya da seeker", "-"),
    ("is_pitbull", "kendi arayıcısına geçti mi (1/0); bir kez 1 olunca kalır", "-"),
)
COMMAND_COLUMNS = (
    ("cmd_heading_deg", "deg"),
    ("cmd_alt_ft", "ft"),
    ("cmd_throttle_norm", "-"),
    ("cmd_g_limit", "g"),
    ("cmd_mode", "-"),          # target / direct (protokol v2.1)
    ("cmd_bank_deg", "deg"),    # direct modda istenen yatış
    ("cmd_g", "g"),             # direct modda istenen yük
)

AIRCRAFT_MODEL = "F-16"       # görünen model adı
AIRCRAFT_MODEL_HINT = "f16"   # görüntüleyicinin 3B modeli
PRODUCER = dict(name="bvr-sim", version="0.1")


def missile_model_hint(designation):
    hint = "aim120" if (designation.upper().startswith("AIM-120")) else "generic"
    return hint


class Recorder:
    # controllers: {uçak id: {name, kind, version?}}; protocol: koşunun mesaj protokolü ("2"), süreç içi koşuda None.
    def __init__(self, directory, scenario=None, name=None, live=None, controllers=None,
                 protocol=None):   # operatör kontrolü: live
        if name is None:
            name = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self.directory = Path(directory) / name
        self.directory.mkdir(parents=True)            # aynı adlı kayıt varsa hata: üzerine yazılmaz
        (self.directory / spec.OBJECTS_DIRECTORY).mkdir()
        (self.directory / spec.ANNOTATIONS_DIRECTORY).mkdir()
        self.scenario = scenario
        self.live = live                              # operatör kontrolü: {"operator", "control_port"}; normal koşuda None
        self.controllers = dict(controllers or {})
        self.protocol = protocol
        self.created_at = datetime.now().isoformat(timespec="seconds")
        self.files, self.writers, self.objects = {}, {}, {}
        self.annotation_channels = {}                 # uçak id → [kanal]; bildirilen ya da ilk satırdan çıkarılan
        self.annotation_rows = {}                     # uçak id → yazılan satır sayısı
        self.snapshots = 0
        self.event_count = 0
        self.finished_aircraft = set()
        self.finished_missiles = set()
        self.last_time = {}                           # uçak → son yazılan satırın time_s'i
        self.events = (self.directory / spec.EVENTS_FILE).open("x", encoding="utf-8")
        self._write_manifest()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def close(self):
        for file in self.files.values():
            file.close()
        self.files.clear()
        self.events.close()
        self._write_manifest()

    # =========================================================================
    # SNAPSHOT
    # =========================================================================

    def record(self, simulation):
        """Bir snapshot: her uçağın ölçümü ve o an uygulanan komutu, füzeler, son step'in olayları (sim üretir)."""
        self.snapshots += 1
        time_s = simulation.time_s
        for plane in simulation.aircraft.values():
            self.last_time[plane.key] = time_s
            self._record_aircraft(plane, time_s)
            for missile in plane.missiles:
                self._record_missile(plane, missile, time_s)
            for event in simulation.events[plane.key]:
                self._write_event(time_s, plane.key, event)
        if self.snapshots == 1:
            self._write_manifest()                    # nesneler ve kanallar belli: canlı okuyucu (görüntüleyici) kaydı açabilsin

    def _write_event(self, time_s, agent_key, event):
        """Sim olayını yaz. Slotlu olaylara görüntüleyici için ammo (= slot) eklenir."""
        extra = {key: value for key, value in event.items() if key != "type"}
        if "slot" in extra:
            extra["ammo"] = extra["slot"]
        self._event(time_s, agent_key, event["type"], **extra)

    def _record_missile(self, plane, missile, time_s):
        """Dosya ilk snapshot'ta (başlıkla) açılır; satırlar atıştan itibaren yazılır, uçuş bitince son satır bir kez."""
        key = (plane.key, missile.slot)
        object_id = f"{plane.key}/missile/{missile.slot}"
        filename = spec.object_file(object_id)
        columns = [TIME_COLUMN[0]] + [c for c, *_ in MISSILE_COLUMNS]
        self.objects.setdefault(filename, dict(
            id=object_id, kind="missile", name=f"{plane.name}-{missile.slot}", team=plane.team,
            type=missile.profile.profile, model=missile.profile.name,
            model_hint=missile_model_hint(missile.profile.designation),
            carrier=plane.key, slot=missile.slot, file=filename, columns=columns))
        writer = self._writer(filename, columns)
        if missile.state == "ready" or key in self.finished_missiles:
            return
        state = missile.kinematics()
        north, east, down = state["velocity_ned_mps"]
        row = {TIME_COLUMN[0]: time_s, "lat_deg": state["lat_deg"], "lon_deg": state["lon_deg"],
               "alt_ft": state["alt_m"] / METERS_PER_FOOT, "roll_deg": 0.0, "pitch_deg": state["pitch_deg"],
               "yaw_deg": state["yaw_deg"], "mach": state["mach"], "tas_kt": state["tas_mps"] * MPS_TO_KNOT,
               "vel_north_kt": north * MPS_TO_KNOT, "vel_east_kt": east * MPS_TO_KNOT,
               "vel_down_kt": down * MPS_TO_KNOT, "load_factor_g": missile.lateral_g,
               "missile_time_s": missile.time_s, "guidance_mode": missile.seeker.mode,
               "is_locked": int(missile.seeker.mode in ("datalink", "seeker")),
               "is_pitbull": int(missile.seeker.is_pitbull)}
        writer.writerow(row)
        self.files[filename].flush()
        if missile.state == "ended":
            self.finished_missiles.add(key)

    def _record_aircraft(self, plane, time_s):
        filename = spec.object_file(plane.key)
        columns = [TIME_COLUMN[0]] + [c for c, *_ in POSE_COLUMNS + EXTRA_COLUMNS] + [c for c, _ in COMMAND_COLUMNS]
        self.objects.setdefault(filename, dict(
            id=plane.key, kind="aircraft", name=plane.name, team=plane.team, type=plane.type,
            model=AIRCRAFT_MODEL, model_hint=AIRCRAFT_MODEL_HINT, ammo=plane.ammo, file=filename, columns=columns))

        writer = self._writer(filename, columns)
        if plane.key in self.finished_aircraft:
            return
        fdm = plane.model.fdm
        row = {TIME_COLUMN[0]: time_s}
        for column, name, _, scale in POSE_COLUMNS + EXTRA_COLUMNS:
            row[column] = fdm[name] * scale
        command = plane.command
        row.update(cmd_heading_deg=command.heading_deg, cmd_alt_ft=command.altitude_m / METERS_PER_FOOT,
                   cmd_throttle_norm=command.throttle, cmd_g_limit=command.g_limit,
                   cmd_mode=command.mode, cmd_bank_deg=command.bank_deg, cmd_g=command.g)   # g_limit yoksa hücre boş
        writer.writerow(row)
        self.files[filename].flush()
        if not plane.is_alive:
            self.finished_aircraft.add(plane.key)

    # =========================================================================
    # OLAYLAR
    # =========================================================================

    def _event(self, time_s, agent_key, kind, **extra):
        self.event_count += 1
        record = dict(seq=self.event_count, sim_time_s=time_s, agent=agent_key, type=kind)
        record.update(extra)
        self.events.write(json.dumps(record, ensure_ascii=False) + "\n")
        self.events.flush()

    # =========================================================================
    # KONTROLCÜ KANALLARI — kullanılan ölçümün zamanıyla
    # =========================================================================

    def set_controller(self, aircraft_id, info):
        """Uçağı yöneten kontrolcü: {name, kind, version?}. Manifest'e yazılır."""
        self.controllers[aircraft_id] = dict(info)

    def declare_annotations(self, aircraft_id, channels):
        """Kontrolcünün bu uçak için yazacağı kanallar (bvr-protocol kanal şeması). İlk satırdan önce çağrılır."""
        if aircraft_id in self.annotation_rows:
            raise ValueError(f"{aircraft_id}: kanallar ilk satırdan önce bildirilmeli.")
        self.annotation_channels[aircraft_id] = [dict(channel) for channel in channels]

    def record_annotations(self, aircraft_id, values):
        """Bir karar anının kanal değerleri: {anahtar: değer}. Satır zamanı o uçağın son yazılan time_s'i.
        Bildirilmemiş anahtarlar ilk satırda değerinden türlenir; sonradan yeni anahtar gelirse hata.
        distribution kanalının değeri {seçenek: olasılık}; bool → 1/0; gönderilmeyen kanal boş hücre."""
        if aircraft_id not in self.last_time:
            raise ValueError(f"Kanalda bilinmeyen uçak id: {aircraft_id}")
        if spec.TIME_COLUMN in values:
            raise ValueError("Kanalda time_s olmamalı; zamanı kayıt koyar.")
        channels = self.annotation_channels.setdefault(aircraft_id, [])
        declared_keys = {channel["key"] for channel in channels}
        undeclared = [key for key in values if key not in declared_keys]
        if undeclared and aircraft_id in self.annotation_rows:
            raise ValueError(f"{aircraft_id}: bildirilmemiş kanal {undeclared}; kanallar ilk satırda belli olmalı.")
        for key in undeclared:
            channels.append(infer_channel(key, [values[key]]))
        if undeclared:
            self._write_manifest()                    # çıkarılan kanallar canlı okuyucuya da görünsün
        filename = spec.annotation_file(aircraft_id)
        columns = [spec.TIME_COLUMN] + [column for channel in channels for column in spec.channel_columns(channel)]
        writer = self._writer(filename, columns)
        row = {spec.TIME_COLUMN: self.last_time[aircraft_id]}
        for channel in channels:
            value = values.get(channel["key"])
            if channel["type"] == "distribution" and isinstance(value, dict):
                row.update({f"{channel['key']}.{option}": value.get(option) for option in channel["options"]})
            elif channel["type"] == "json" and value is not None and not isinstance(value, str):
                row[channel["key"]] = json.dumps(value, ensure_ascii=False)
            elif channel["type"] not in spec.COLUMNLESS_CHANNEL_TYPES and value is not None:
                row[channel["key"]] = int(value) if isinstance(value, bool) else value
        writer.writerow(row)
        self.files[filename].flush()
        self.annotation_rows[aircraft_id] = self.annotation_rows.get(aircraft_id, 0) + 1

    def record_calculations(self, calculations):
        """Protokol v2 command.calculations: {"aircraft": [{"id", ...}]}. Her uçağın satırı record_annotations'a gider."""
        is_list = (isinstance(calculations, dict) and isinstance(calculations.get("aircraft"), list))
        if (calculations is not None and not is_list):
            raise ValueError("calculations.aircraft liste olmalı.")
        items = calculations["aircraft"] if (is_list) else []
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                raise ValueError(f"Hesapta uçak id yok: {item}")
            self.record_annotations(item["id"], {key: value for key, value in item.items() if key != "id"})

    # =========================================================================
    # DOSYA VE MANİFEST
    # =========================================================================

    def _writer(self, filename, columns):
        if filename not in self.files:
            file = (self.directory / filename).open("x", newline="", encoding="utf-8")
            self.files[filename] = file
            self.writers[filename] = csv.DictWriter(file, fieldnames=list(columns))
            self.writers[filename].writeheader()
            file.flush()                              # atılmamış füzenin dosyası da başlıkla diskte olsun
        return self.writers[filename]

    def _write_manifest(self):
        columns = {TIME_COLUMN[0]: dict(source="uçağın JSBSim saati", unit=TIME_COLUMN[1])}
        for column, name, unit, scale in POSE_COLUMNS + EXTRA_COLUMNS:
            columns[column] = dict(source=name, unit=unit, scale=scale)
        for column, unit in COMMAND_COLUMNS:
            columns[column] = dict(source="dış uçuş komutu", unit=unit)
        for column, source, unit in MISSILE_COLUMNS:
            columns.setdefault(column, dict(unit=unit))["missile_source"] = source
        steps = (self.scenario or {}).get("world", {}).get("physics_steps_per_tick")
        annotations = {aircraft_id: dict(file=spec.annotation_file(aircraft_id), rows=self.annotation_rows.get(aircraft_id, 0),
                                         channels=channels)
                       for aircraft_id, channels in self.annotation_channels.items()}
        manifest = dict(
            format=spec.FORMAT,
            format_version=spec.FORMAT_VERSION,
            protocol=self.protocol,
            producer=PRODUCER,
            created_at=self.created_at,
            snapshots=self.snapshots,
            events=self.event_count,
            coordinates=dict(
                latitude_reference="WGS84 geodetic",
                longitude_reference="WGS84",
                altitude_reference="WGS84 ellipsoid height",
                note="Başlangıç enlemi ic/lat-geod-deg'e yazılır; lat_deg ile senaryo enlemi aynı referanstadır.",
            ),
            conversions="irtifa ft; hız kt; NED hızları ft/s → kt; komut irtifası m → ft; kanallar kendi birimiyle",
            columns=columns,
            simulation=dict(engine="JSBSim", physics_dt_s=PHYSICS_DT_S,
                            aircraft_control_time_step=steps),   # görüntüleyicinin oturum panelindeki alan adı
            scenario=self.scenario,
            live=self.live,                           # operatör kontrolü
            objects=list(self.objects.values()),
            controllers=self.controllers,
            annotations=annotations,
            files=dict(events=spec.EVENTS_FILE),
        )
        (self.directory / spec.MANIFEST_FILE).write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                                                         encoding="utf-8")

    # =========================================================================
    # OPERATÖR KONTROLÜ (protokol v2.2, canlı kip) — bu kiple yönetmek için burası
    # Ayrıca: __init__'teki live parametresi ve self.live, manifest'teki live alanı ("operatör kontrolü" yorumlu).
    # =========================================================================

    def record_operator(self, agent_key, events):
        """Operatör emirleri: o uçağın son yazılan satırının zamanıyla."""
        for kind, fields in events:
            self._event(self.last_time[agent_key], agent_key, kind, **fields)
