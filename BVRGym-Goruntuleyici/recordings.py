"""Read Tacview-named CSV recordings without changing their files.

Two producers are supported: our own recorder (Workspace/src/recorder.py), which
carries the agent key in the filename and ships a manifest.json, and BVRGym's
built-in TacviewLogger, which does neither.
"""
import csv
import hashlib
import json
import math
import os   # alt klasör: os.path.commonpath
from pathlib import Path
import re
import threading
import time
import uuid
from telemetry import estimate_motion, add_velocity_vectors
from operator_control.live_link import LIVE_POLL_S, LiveTail, new_rows, safe_horizon, send_control   # operatör kontrolü


class EmptyRecording(ValueError):
    """The logger has not saved any measurements yet."""


SIDECARS = ('events.jsonl', 'manifest.json', 'calculations.csv')
CALCULATIONS = 'calculations.csv'
EVENT_LIMIT = 5000


def object_files(directory):
    """One CSV per recorded object; the calculations sidecar is not an object."""
    return [p for p in directory.glob('*.csv') if p.is_file() and p.name not in SIDECARS]


def fingerprint(directory):
    paths = object_files(directory) + [directory / name for name in SIDECARS]
    return tuple((p.name, p.stat().st_size, p.stat().st_mtime_ns)
                 for p in sorted(paths) if p.is_file())


def recording_files(directory):
    """CSV files and sidecars that make up one folder recording."""
    return object_files(directory) + [directory / name for name in SIDECARS if (directory / name).is_file()]


def metadata(path):
    # Tacview stores model, optional callsign and optional color in the filename.
    match = re.fullmatch(r'(.+?)(?: \(([^()]*)\))?(?: \[([^\[\]]+)\])?', path.stem)
    if match is None:
        raise ValueError(f'Geçersiz kayıt dosya adı: {path.name}')
    model, callsign, color = match.groups()
    color = (color or '').strip()
    team = color.lower() if color.lower() in ('blue', 'red') else 'unknown'
    upper = model.upper()
    missile = re.match(r'^(AIM|AAM|AMRAAM|R[- ]?\d|PL[- ]?\d|SD[- ]?\d|METEOR|MICA|IRIS|PYTHON|DERBY|ASPIDE)', upper)
    kind = 'missile' if missile else 'aircraft'
    visual_model = 'f16' if re.match(r'^F[- ]?16(?:\b|[A-Z])', upper) else 'aim120' if upper.startswith(('AIM-120', 'AMRAAM')) else 'generic'
    # Our recorder writes "KE--blue" for aircraft and "KE--blue--0" for munitions,
    # so the launcher is stated rather than guessed. Built-in logs have one part.
    parts = (callsign or model).split('--')
    agent_key = parts[1] if kind == 'aircraft' and len(parts) > 1 else None
    carrier_key = parts[1] if kind == 'missile' and len(parts) > 2 else None
    ammo_id = parts[2] if kind == 'missile' and len(parts) > 2 else None
    # Keep legacy recording IDs and files intact; normalize only the enemy callsign.
    display_callsign = 'Hostile' if team == 'red' and parts[0].casefold() == 'bogey' else parts[0]
    name = f'{display_callsign}-{ammo_id}' if ammo_id is not None else display_callsign
    return dict(id=path.name, name=name, model=model, color=color,
                team=team, kind=kind, visual_model=visual_model, file=path.name,
                agent_key=agent_key, carrier_key=carrier_key, ammo_id=ammo_id)


def ecef(lat_deg, lon_deg, height_m):
    """WGS84 geodetic latitude and ellipsoid height -> ECEF."""
    lat, lon = math.radians(lat_deg), math.radians(lon_deg)
    a, e2 = 6378137.0, 6.69437999014e-3
    n = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
    return ((n + height_m) * math.cos(lat) * math.cos(lon),
            (n + height_m) * math.cos(lat) * math.sin(lon),
            (n * (1 - e2) + height_m) * math.sin(lat))


def geodetic_latitude(lat_gc_deg, height_m):
    """BVRGym native geocentric latitude and JSBSim radial ASL -> WGS84 geodetic.
    Only recordings that still name the column `Latitude` need this; our own
    recorder writes position/lat-geod-deg straight into `lat_deg`."""
    lat = math.radians(lat_gc_deg)
    a, b = 6378137.0, 6356752.314245
    sea_radius = 1 / math.sqrt((math.cos(lat) / a) ** 2 + (math.sin(lat) / b) ** 2)
    radius = sea_radius + height_m
    x, z = radius * math.cos(lat), radius * math.sin(lat)
    e2 = 6.69437999014e-3
    phi = math.atan2(z, (1 - e2) * x)
    for _ in range(8):
        n = a / math.sqrt(1 - e2 * math.sin(phi) ** 2)
        phi = math.atan2(z + e2 * n * math.sin(phi), x)
    return math.degrees(phi)


# Recorded measurements that only need a unit change to display, never a value
# derived from other columns. The plain TAS/Mach columns above take precedence.
METERS_PER_FOOT = 0.3048
METERS_PER_NM = 1852.0
MPS_PER_KNOT = METERS_PER_NM / 3600.0

# Şema 3 ft/kt dosyaları ve eski metre/ft-s dosyaları aynı sahne birimine çevrilir.
# Görüntüleyicinin geometri ve çizim katmanları metre/m-s kullanmaya devam eder.
SOURCE_FIELDS = {'alt_ft': ('altitude_m', METERS_PER_FOOT),
                 'tas_kt': ('true_airspeed_mps', MPS_PER_KNOT),
                 'vel_north_kt': ('local_velocity_north_mps', MPS_PER_KNOT),
                 'vel_east_kt': ('local_velocity_east_mps', MPS_PER_KNOT),
                 'vel_down_kt': ('local_velocity_down_mps', MPS_PER_KNOT),
                 'tas_fps': ('true_airspeed_mps', 0.3048),
                 'vel_north_fps': ('local_velocity_north_mps', 0.3048),
                 'vel_east_fps': ('local_velocity_east_mps', 0.3048),
                 'vel_down_fps': ('local_velocity_down_mps', 0.3048),
                 'velocities/v-north-fps': ('local_velocity_north_mps', 0.3048),
                 'velocities/v-east-fps': ('local_velocity_east_mps', 0.3048),
                 'velocities/v-down-fps': ('local_velocity_down_mps', 0.3048),
                 'velocities/vt-fps': ('true_airspeed_mps', 0.3048),
                 'velocities/mach': ('mach', 1.0),
                 # JSBSim forces/load-factor: gövdeye dik yük faktörü; düz uçuşta 1 g.
                 'load_factor_g': ('load_factor_g', 1.0),
                 'forces/load-factor': ('load_factor_g', 1.0),
                 # Bizim kayıtçının gaz komutu (0..1). Komuttur, ölçüm değil; motor buna gecikmeyle uyar.
                 'cmd_throttle_norm': ('throttle_norm', 1.0),
                 # Otopilotun yön komutu, derece 0..360. Komuttur; burun yönü buna doğru döner.
                 'cmd_heading_deg': ('heading_command_deg', 1.0)}

# Our recorder (schema 2) names its own columns and states WGS84 geodetic
# latitude; BVRGym's built-in TacviewLogger keeps Tacview names and geocentric
# latitude. The column name tells which, so the reference is never guessed.
OWN_FIELDS = {'time_s': 'sim_time_s', 'lon_deg': 'longitude_deg',
              'lat_deg': 'latitude_deg', 'alt_m': 'altitude_m',
              'roll_deg': 'roll_deg', 'pitch_deg': 'pitch_deg',
              'yaw_deg': 'heading_deg', 'mach': 'mach'}
TACVIEW_FIELDS = {'Time': 'sim_time_s', 'Longitude': 'longitude_deg',
                  'Latitude': 'latitude_gc_deg', 'Altitude': 'altitude_m',
                  'Roll (deg)': 'roll_deg', 'Pitch (deg)': 'pitch_deg',
                  'Yaw (deg)': 'heading_deg', 'TAS': 'true_airspeed_mps',
                  'Mach': 'mach'}
OWN_REQUIRED = ('time_s', 'lon_deg', 'lat_deg', 'alt_m')
OWN_IMPERIAL_REQUIRED = ('time_s', 'lon_deg', 'lat_deg', 'alt_ft')
TACVIEW_REQUIRED = ('Time', 'Longitude', 'Latitude', 'Altitude')


def read_csv(path, handle):
    info = metadata(path)
    rows = []
    previous = {}
    reader = csv.DictReader(handle)
    # Native pandas exports unused ammunition as an empty file / blank line.
    if not reader.fieldnames:
        return []
    reader.fieldnames = [key.strip() for key in reader.fieldnames]
    if len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise ValueError(f'{path.name}: yinelenen sütun adı')
    names = set(reader.fieldnames)
    own = set(OWN_REQUIRED) <= names or set(OWN_IMPERIAL_REQUIRED) <= names
    if own:
        fields = dict(OWN_FIELDS)
        if 'alt_ft' in names:
            # alt_ft, SOURCE_FIELDS üzerinden yalnız bir kez metreye çevrilir.
            fields.pop('alt_m')
    elif set(TACVIEW_REQUIRED) <= names:
        fields = dict(TACVIEW_FIELDS)
    else:
        raise ValueError(f'{path.name}: {", ".join(OWN_REQUIRED)}, '
                         f'{", ".join(OWN_IMPERIAL_REQUIRED)} ya da '
                         f'{", ".join(TACVIEW_REQUIRED)} sütunları gerekli')
    time_column = 'time_s' if own else 'Time'
    # `Latitude` is geocentric; `lat_deg` already is the geodetic value.
    geocentric = not own
    if not own:
        for key in ('Roll', 'Pitch', 'Yaw'):
            if key in names and key + ' (deg)' not in names:
                fields[key] = fields.pop(key + ' (deg)')
    for row in reader:
        if not any(value for value in row.values()):
            continue
        try:
            if None in row:
                raise ValueError('sütun sayısı uyuşmuyor')
            values = dict(previous)
            measured = set()
            for column, key in fields.items():
                raw = row.get(column)
                if raw is not None and raw.strip():
                    value = float(raw)
                    if not math.isfinite(value):
                        raise ValueError('sonlu olmayan sayı')
                    values[key] = value
                    measured.add(key)
            for column, (key, scale) in SOURCE_FIELDS.items():
                raw = row.get(column)
                if key in measured or raw is None or not raw.strip():
                    continue
                value = float(raw) * scale
                if not math.isfinite(value):
                    raise ValueError('sonlu olmayan sayı')
                values[key] = value
                measured.add(key)
            # Simülatörün füze durumu (yeni kayıtlar): 1/0 bayraklar ve güdüm kipi; olduğu gibi taşınır.
            for column in ('is_pitbull', 'is_locked'):
                raw = row.get(column)
                if raw is not None and raw.strip():
                    values[column] = raw.strip() == '1'
            mode = row.get('guidance_mode')
            if mode is not None and mode.strip():
                values['guidance_mode'] = mode.strip()
            if geocentric and 'latitude_gc_deg' in values and 'altitude_m' in values:
                # Derived from the raw column every row, never from the previous
                # result, so carrying a value forward cannot convert it twice.
                if not -90 <= values['latitude_gc_deg'] <= 90:
                    raise ValueError('koordinat aralık dışında')
                values['latitude_deg'] = geodetic_latitude(values['latitude_gc_deg'],
                                                           values['altitude_m'])
            if not (row.get(time_column) or '').strip():
                raise ValueError('zaman eksik')
            if not all(key in values for key in ('longitude_deg', 'latitude_deg', 'altitude_m')):
                raise ValueError('başlangıç konumu eksik')
            if not -90 <= values['latitude_deg'] <= 90 or not -180 <= values['longitude_deg'] <= 180:
                raise ValueError('koordinat aralık dışında')
            if values['sim_time_s'] < 0 or rows and values['sim_time_s'] < rows[-1]['sim_time_s']:
                raise ValueError('zaman negatif veya geriye gidiyor')
            if any(values.get(key, 0) < 0 for key in ('true_airspeed_mps', 'mach')):
                raise ValueError('hız veya Mach negatif olamaz')
            previous = dict(values)
            for key in ('heading_deg', 'pitch_deg', 'roll_deg'):
                values[key + '_known'] = key in previous
            for key in ('roll_deg', 'pitch_deg', 'heading_deg'):
                values.setdefault(key, 0.0)
            for key in ('true_airspeed_mps', 'mach', 'load_factor_g', 'throttle_norm', 'heading_command_deg'):
                values.setdefault(key, None)
            sample = dict(info, **values)
            if rows and rows[-1]['sim_time_s'] == sample['sim_time_s']:
                rows[-1] = sample
            else:
                rows.append(sample)
        except (TypeError, ValueError) as exc:
            raise ValueError(f'{path.name}, satır {reader.line_num}: {exc}') from exc
    if rows:
        start, end = rows[0]['sim_time_s'], rows[-1]['sim_time_s']
        for row in rows:
            row.update(record_start_s=start, record_end_s=end)
    return rows


def read_object(path):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        return read_csv(path, handle)


def read_manifest(directory):
    """Report what the recording states about itself, so a column is never decoded
    in the wrong reference. Missing manifest means the built-in logger wrote it."""
    path = Path(directory) / 'manifest.json'
    if not path.is_file():
        return None, []
    try:
        manifest = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(manifest, dict):
            raise ValueError('manifest bir nesne değil')
        coordinates = manifest.get('coordinates') or {}
    except (ValueError, OSError):
        return None, ['manifest.json okunamadı; koordinat referansı doğrulanamıyor.']
    warnings = []
    # Both references are decoded: `lat_deg` is read as geodetic, the older
    # `Latitude` column as geocentric. A third reference would not be.
    if coordinates.get('latitude_reference') not in (None, 'geocentric', 'WGS84 geodetic'):
        warnings.append(f"Kayıt enlemi '{coordinates['latitude_reference']}' olarak bildiriyor; "
                        'bu görüntüleyici jeodezik ve jeosantrik enlem çözer. Konumlar kayabilir.')
    if coordinates.get('altitude_reference') not in (None, 'JSBSim radial MSL',
                                                     'WGS84 ellipsoid height'):
        warnings.append(f"Kayıt irtifayı '{coordinates['altitude_reference']}' olarak bildiriyor; "
                        'bu görüntüleyici WGS84 elipsoid yüksekliği çözer.')
    return manifest, warnings


def read_events(directory):
    """Read the recorded event log. Events are facts the recording states; the
    viewer never infers one from measurements."""
    path = Path(directory) / 'events.jsonl'
    if not path.is_file():
        return [], []
    events, warnings = [], []
    for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
            if not isinstance(event, dict):
                raise ValueError('satır bir nesne değil')
            time_s, kind = event['sim_time_s'], event['type']
            if not isinstance(time_s, (int, float)) or not math.isfinite(time_s):
                raise ValueError('sim_time_s sayı değil')
            if not isinstance(kind, str) or not kind:
                raise ValueError('type eksik')
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f'events.jsonl, satır {number}: {exc}') from exc
        events.append(event)
    events.sort(key=lambda event: (event['sim_time_s'], event.get('seq', 0)))
    if len(events) > EVENT_LIMIT:
        warnings.append(f'Kayıtta {len(events)} olay var; ilk {EVENT_LIMIT} tanesi gösteriliyor.')
        events = events[:EVENT_LIMIT]
    return events, warnings


def read_calculations(directory):
    """Read the autopilot's own calculations: {agent: {time_s: values}}. The viewer
    only converts their units; it never recomputes one from positions."""
    path = Path(directory) / CALCULATIONS
    if not path.is_file():
        return {}
    result = {}
    with path.open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            return {}
        for row in reader:
            if not any(row.values()):
                continue
            try:
                if None in row:
                    raise ValueError('sütun sayısı uyuşmuyor')
                agent, time_s = row.pop('id'), float(row.pop('time_s'))
                if not agent or not math.isfinite(time_s):
                    raise ValueError('id veya time_s eksik')
                values = {}
                for key, raw in row.items():
                    raw = (raw or '').strip()
                    if key == 'pitbull_missile_slots':
                        slots = json.loads(raw or '[]')
                        if not isinstance(slots, list) or any(type(slot) is not int or slot < 0 for slot in slots):
                            raise ValueError('pitbull_missile_slots geçersiz')
                        values[key] = slots
                    elif key == 'missile_catch_times_s':
                        times = json.loads(raw or '{}')
                        if not isinstance(times, dict) or any(
                                not slot.isdigit() or type(value) not in (int, float) or not math.isfinite(value)
                                for slot, value in times.items()):
                            raise ValueError('missile_catch_times_s geçersiz')
                        values[key] = times
                    elif key == 'phase':                             # eski kayıt sayı, protokol v2 ad (ör. CRANK)
                        values[key] = None if not raw else int(raw) if raw.isdigit() else raw
                    elif key.endswith('_id') or key.endswith('_text') or key in ('decision', 'state'):   # metin alanları (RL ajanının *_text sütunları dahil)
                        values[key] = raw or None
                    elif not raw:
                        values[key] = None
                    elif key.startswith('in_') or '_in_' in key:
                        values[key] = raw in ('1', 'True', 'true')
                    else:
                        value = float(raw)
                        if not math.isfinite(value):
                            raise ValueError(f'{key} sonlu değil')
                        values[key] = value
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f'{CALCULATIONS}, satır {reader.line_num}: {exc}') from exc
            # NM/kt/ft sütunlarını koru; çizim için metre/m-s karşılıklarını da ekle.
            # Eski hesap dosyaları zaten bu adları kullanır ve aynen okunur.
            for key, value in list(values.items()):
                if key.endswith('_nm'):
                    values[key[:-3] + '_m'] = None if value is None else value * METERS_PER_NM
                elif key.endswith('_kt'):
                    values[key[:-3] + '_mps'] = None if value is None else value * MPS_PER_KNOT
                elif key.endswith('_ft'):
                    values[key[:-3] + '_m'] = None if value is None else value * METERS_PER_FOOT
            result.setdefault(agent, {})[time_s] = values
    return result


def attach_calculations(samples, calculations):
    """Put each calculation on the aircraft sample with the same time_s. The recorder
    stamps both with the same value, so the match is exact, never nearest."""
    if not calculations:
        return []
    by_agent = {row['agent_key']: row['id'] for row in samples
                if row['kind'] == 'aircraft' and row.get('agent_key')}
    matched = 0
    for row in samples:
        if row['kind'] == 'missile':
            values = calculations.get(row.get('carrier_key'), {}).get(row['sim_time_s'])
            # Simülatör kaydı is_pitbull'u kendisi yazar; C++ tahmini yalnız eski kayıtlarda kullanılır.
            if values is not None and 'pitbull_missile_slots' in values and 'is_pitbull' not in row:
                row['is_pitbull'] = str(row.get('ammo_id')) in {str(slot) for slot in values['pitbull_missile_slots']}
            if values is not None and 'missile_catch_times_s' in values:
                row['catch_time_s'] = values['missile_catch_times_s'].get(str(row.get('ammo_id')))
            continue
        values = calculations.get(row.get('agent_key'), {}).get(row['sim_time_s']) if row['kind'] == 'aircraft' else None
        if values is None:
            continue
        row['calc'] = dict(values, target_entity_id=by_agent.get(values.get('target_id')))
        matched += 1
    total = sum(len(rows) for rows in calculations.values())
    if matched < total:
        return [f'{total - matched} otopilot hesabı hiçbir uçak ölçümüyle aynı zamanda değil; gösterilmiyor.']
    return []


def attach_outcomes(entities, events):
    """Mark each munition with the recorded outcome. Without an event log the
    munition keeps its measurement-only state; an outcome is never guessed."""
    outcomes = {}
    for event in events:
        if event['type'] in ('missile_hit', 'missile_lost') and event.get('ammo') is not None:
            outcomes[(event.get('agent'), str(event['ammo']))] = event
    for entry in entities:
        for munition in entry.get('inventory', []) + entry.get('unassigned_inventory', []):
            event = outcomes.get((munition.get('carrier_key'), munition.get('ammo_id')))
            munition['outcome'] = None if event is None else event['type'].split('_')[1]
            munition['outcome_time_s'] = None if event is None else event['sim_time_s']


def session_info(manifest):
    """What the recording says about itself, in the shape the session panel shows.
    Nothing is filled in when the recording stays silent about a field."""
    if not isinstance(manifest, dict):
        return None
    simulation = manifest.get('simulation') or {}
    coordinates = manifest.get('coordinates') or {}
    scenario = manifest.get('scenario') or {}
    world = scenario.get('world') if isinstance(scenario, dict) else None
    agents = scenario.get('agents') if isinstance(scenario, dict) else None
    return dict(
        schema_version=manifest.get('schema_version'),
        created_at=manifest.get('created_at'),
        snapshots=manifest.get('snapshots'),
        events=manifest.get('events'),
        conversions=manifest.get('conversions'),
        latitude_reference=coordinates.get('latitude_reference'),
        altitude_reference=coordinates.get('altitude_reference'),
        coordinate_note=coordinates.get('note'),
        physics_dt_s=simulation.get('physics_dt_s'),
        aircraft_sim_time_step=simulation.get('aircraft_sim_time_step'),
        aircraft_control_time_step=simulation.get('aircraft_control_time_step'),
        duration_s=(world or {}).get('duration_s'),
        sleep_s=(world or {}).get('sleep_s'),
        agent_count=len(agents) if isinstance(agents, dict) else None,
        columns=manifest.get('columns') if isinstance(manifest.get('columns'), dict) else None,
    )


def read_recording(directory):
    directory = Path(directory)
    paths = sorted(object_files(directory))
    samples, entities = assemble([read_object(path) for path in paths],
                                 [metadata(path) for path in paths])
    # Hesap ve olay dosyaları ek bilgidir: yoksa ya da okunamazsa kayıt yine açılır, eksik olan uyarıda listelenir.
    missing = []
    try:
        calculations = read_calculations(directory)
        if not (directory / CALCULATIONS).is_file():
            missing.append(f'Otopilot hesapları ({CALCULATIONS}) kayıtta yok; hesap alanları gösterilmiyor.')
    except (OSError, ValueError, csv.Error) as exc:
        calculations = {}
        missing.append(f'Otopilot hesapları okunamadı ({exc}); hesap alanları gösterilmiyor.')
    calculation_warnings = attach_calculations(samples, calculations)
    manifest, warnings = read_manifest(directory)
    try:
        events, event_warnings = read_events(directory)
        if not (directory / 'events.jsonl').is_file():
            missing.append('Olay kaydı (events.jsonl) kayıtta yok; füze vuruş bilgisi gösterilmiyor.')
    except (OSError, ValueError) as exc:
        events, event_warnings = [], []
        missing.append(f'Olay kaydı okunamadı ({exc}); füze vuruş bilgisi gösterilmiyor.')
    attach_outcomes(entities, events)
    if entities:
        entities[0]['manifest'] = manifest
        entities[0]['events'] = events
        entities[0]['source_warnings'] = missing + warnings + event_warnings + calculation_warnings
    return samples, entities


def assemble(objects, manifest=()):
    objects = [rows for rows in objects if rows]
    if not objects:
        raise EmptyRecording('BVRGym Tacview CSV kaydı henüz oluşmadı')
    for rows in objects:
        estimate_motion(rows, ecef)
    samples = sorted((row for rows in objects for row in rows), key=lambda row: row['sim_time_s'])
    first = next((row for row in samples if row['kind'] == 'aircraft'), samples[0])
    lat0 = math.radians(first['latitude_deg'])  # read_csv normalised it to geodetic
    lon0 = math.radians(first['longitude_deg'])
    origin = ecef(first['latitude_deg'], first['longitude_deg'], first['altitude_m'])
    for index, row in enumerate(samples, 1):
        xyz = ecef(row['latitude_deg'], row['longitude_deg'], row['altitude_m'])
        dx, dy, dz = (xyz[i] - origin[i] for i in range(3))
        row['east_m'] = -math.sin(lon0) * dx + math.cos(lon0) * dy
        row['north_m'] = (-math.sin(lat0) * math.cos(lon0) * dx
                          - math.sin(lat0) * math.sin(lon0) * dy + math.cos(lat0) * dz)
        row['sequence'] = index
    for rows in objects:
        add_velocity_vectors(rows, first['latitude_deg'], first['longitude_deg'])
    entities = [dict(rows[0]) for rows in objects]
    aircraft = [entry for entry in entities if entry['kind'] == 'aircraft']
    tracks = {rows[0]['id']: rows for rows in objects}
    inventories = {entry['id']: [] for entry in aircraft}
    unassigned = []
    for info in manifest:
        if info['kind'] != 'missile':
            continue
        owner, source = None, None
        if info.get('carrier_key'):
            stated = [entry for entry in aircraft if entry.get('agent_key') == info['carrier_key']]
            if len(stated) == 1:
                owner, source = stated[0]['id'], 'filename'
        if owner is None:
            # Built-in filenames encode team, but no launcher ID. Never guess among teammates.
            candidates = [entry for entry in aircraft if info['color'] and entry['color'].casefold() == info['color'].casefold()]
            if len(candidates) == 1:
                owner, source = candidates[0]['id'], 'team'
        track = tracks.get(info['id'])
        munition = dict(info, owner_id=owner, ownership_source=source,
                        record_start_s=track[0]['record_start_s'] if track else None,
                        record_end_s=track[-1]['record_end_s'] if track else None,
                        has_track=bool(track))
        (inventories[owner] if owner else unassigned).append(munition)
        if track:
            for sample in track:
                sample['owner_id'] = owner
    for entry in aircraft:
        entry['inventory'] = inventories[entry['id']]
    # Kept once in entity metadata, rather than duplicated in every flight sample.
    if entities:
        entities[0]['unassigned_inventory'] = unassigned
        entities[0]['map_origin'] = {key: first[key] for key in ('latitude_deg', 'longitude_deg', 'altitude_m')}
    return samples, entities


def recording_warnings(entities):
    warnings = list(entities[0].get('source_warnings', []) if entities else [])
    if entities and entities[0].get('unassigned_inventory'):
        warnings.append('Bazı mühimmat dosyalarının taşıyıcısı kayıtta belirtilmemiş. BVRGym logger’ı aynı numaralı füze dosyalarını ezebilir; sahiplik ve toplam doğrulanamıyor.')
    if any(e.get('visual_model') == 'generic' for e in entities):
        warnings.append('Bazı modellerin geometrisi bulunmuyor; sahnede genel nesne simgesiyle gösteriliyor.')
    if any(e.get('heading_deg_known') is False for e in entities):
        warnings.append('Yönelim sütunları eksik olan nesnelerin burun yönü bilinmiyor; hız vektörleri mevcut hareket verisinden gösterilir.')
    return warnings


class RecordingStore:
    """Publish a complete, stable folder snapshot; keep every recorded sample."""
    def __init__(self, directory, settle_seconds=2.0, poll_seconds=.25, catalog_roots=()):
        self.directory = Path(directory).resolve()
        self.settle_seconds = settle_seconds
        self.poll_seconds = poll_seconds
        self.lock = threading.RLock()
        self.update_lock = threading.Lock()
        self.recording_name = self.directory.name
        self.active_directory = None
        roots = [Path(root).resolve() for root in catalog_roots]
        self.catalog_root = next((p for p in roots if p.is_dir()), self.directory)
        self.warnings = []
        self.samples, self.entities = [], []
        self.session = str(uuid.uuid4())
        self.phase, self.error = 'waiting', None
        self.loaded_signature = None
        self.pending_signature = None
        self.attempted_signature = None
        self.pending_since = 0
        self.stop = threading.Event()
        self.thread = None
        self._init_live()                                  # operatör kontrolü: canlı kayıt durumu

    def refresh(self, now=None):
        with self.update_lock:
            if not self._refresh_live():                   # operatör kontrolü: canlı kayıtta klasörün oturması beklenmez
                self._refresh(now)

    def _refresh(self, now=None):
        now = time.monotonic() if now is None else now
        try:
            signature = fingerprint(self.directory)
            if signature != self.pending_signature:
                self.pending_signature, self.pending_since = signature, now
                with self.lock:
                    self.phase, self.error = 'waiting', None
            if signature == self.loaded_signature:
                with self.lock:
                    self.phase, self.error = 'ready', None
                return
            if not signature or now - self.pending_since < self.settle_seconds:
                return
            if signature == self.attempted_signature:
                return
            self.attempted_signature = signature
            samples, entities = read_recording(self.directory)
            if fingerprint(self.directory) != signature:
                self.attempted_signature = None
                return
            with self.lock:
                self.samples, self.entities = samples, entities
                self.session = self._session_after_live() or str(uuid.uuid4())   # operatör kontrolü: canlı bitince oturum sürer
                self.loaded_signature = signature
                self.active_directory = self.directory
                self.recording_name = self.directory.name
                self.phase, self.error = 'ready', None
                self.warnings = recording_warnings(entities)
        except EmptyRecording:
            with self.lock:
                self.phase, self.error = 'waiting', None
        except (OSError, ValueError, csv.Error) as exc:
            with self.lock:
                self.phase, self.error = 'error', str(exc)

    def change_directory(self, path):
        if not isinstance(path, str) or not path.strip():
            raise ValueError('Dizin yolu gerekli')
        directory = Path(path).expanduser().resolve()
        if not directory.is_dir():
            raise ValueError('Dizin bulunamadı')
        # Validate access before replacing the catalog. The open flight stays unchanged.
        list(directory.iterdir())
        with self.lock:
            self.catalog_root = directory

    def catalog(self):
        with self.lock:
            root = self.catalog_root
        directories = [root]
        try:
            directories.extend(p for p in root.iterdir() if p.is_dir())
        except OSError:
            pass
        entries = []
        for directory in sorted(directories):
            try:
                files = recording_files(directory)
                count = len(object_files(directory))
                if is_flight_directory(directory):   # alt klasör: degerlendirme.csv gibi uçuş dışı CSV klasörü uçuş yapmaz
                    key = hashlib.sha256(str(directory).encode()).hexdigest()[:24]
                    modified = max(p.stat().st_mtime for p in files)
                    entries.append(dict(id=key, name=directory.name, path=str(directory), files=count,
                                        modified=modified))
            except OSError:
                continue
        # En yeni kayıt en üstte; aynı anda yazılanlar ada göre sabit sırada kalır.
        entries.sort(key=lambda entry: (-entry['modified'], entry['name']))
        entries = folder_entries(root, directories[1:]) + entries   # alt klasör: uçuş içeren klasörler listenin başında
        return entries

    def change_directory_up(self):
        """Katalog kökünü bir üst klasöre taşır (menüdeki "↑ üst klasör")."""
        with self.lock:
            parent = self.catalog_root.parent
        self.change_directory(str(parent))
        return str(parent)

    def delete_catalog(self, identity):
        entry = next((entry for entry in self.catalog() if entry['id'] == identity and entry.get('kind') != 'folder'), None)   # alt klasör: klasör satırı silinemez
        if entry is None:
            raise ValueError('Kayıt bulunamadı; dizini ve listeyi kontrol et')
        directory = Path(entry['path'])
        # Yalnızca kayıt dosyaları silinir; klasör başka dosya içermiyorsa o da kaldırılır.
        for path in recording_files(directory):
            path.unlink()
        with self.lock:
            root = self.catalog_root
        if directory != root and not any(directory.iterdir()):
            directory.rmdir()

    def open_catalog(self, identity):
        entry = next((entry for entry in self.catalog() if entry['id'] == identity and entry.get('kind') != 'folder'), None)   # alt klasör: klasör satırı açılmaz, içine girilir
        if entry is None:
            raise ValueError('Kayıt bulunamadı; dizini ve listeyi kontrol et')
        directory = Path(entry['path'])
        with self.update_lock, self.lock:
            # Use the same settling path as watched replacements, rather than bypassing it.
            self.directory = directory
            self.loaded_signature = self.pending_signature = self.attempted_signature = None
            self.phase, self.error = 'waiting', None
            self._refresh()

    def start(self):
        def watch():
            while not self.stop.is_set():
                self.refresh()
                self.stop.wait(LIVE_POLL_S if self.live_status else self.poll_seconds)   # operatör kontrolü: canlıda sık oku
        self.thread = threading.Thread(target=watch, name='tacview-csv-reader', daemon=True)
        self.thread.start()

    def close(self):
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=5)
        if self.live_tail is not None:   # operatör kontrolü: canlı okumanın geçici ayna klasörü
            self.live_tail.close()

    def packet(self, after=0, limit=2000, session=None):
        with self.lock:
            if session is not None and session != self.session:
                after = 0
            after = min(after, len(self.samples))
            selected = self.samples[after:after + limit]
            return dict(schema_version=3, source='tacview-csv', session=self.session,
                        phase=self.phase, error=self.error, recording=str(self.active_directory or self.directory),
                        recording_name=self.recording_name, recording_mode='folder',
                        catalog_root=str(self.catalog_root), warnings=self.warnings,
                        sequence=len(self.samples), cursor=after + len(selected), samples=selected,
                        objects=len(self.entities),
                        map_origin=self.entities[0].get('map_origin') if self.entities else None,
                        inventory={entry['id']: entry.get('inventory', []) for entry in self.entities if entry['kind'] == 'aircraft'},
                        unassigned_inventory=self.entities[0].get('unassigned_inventory', []) if self.entities else [],
                        events=self.entities[0].get('events', []) if self.entities else [],
                        manifest=session_info(self.entities[0].get('manifest')) if self.entities else None,
                        bounds=dict(first=self.samples[0]['sim_time_s'], last=self.samples[-1]['sim_time_s'])
                        if self.samples else None,
                        live=self.live_status,                 # operatör kontrolü: canlı değilse None
                        mode=self.mode, sim_connected=self.sim_connected, control_port=self.control_port)   # operatör kontrolü

    # =========================================================================
    # OPERATÖR KONTROLÜ (protokol v2.2, canlı kip) — bu kiple yönetmek için burası
    # Ayrıca "operatör kontrolü" yorumlu satırlar: __init__ sonu, refresh, _refresh'teki oturum, start'taki aralık, close, packet'teki alanlar.
    # Kip "playback": eski davranış (klasör oturunca okunur). Kip "control": sim'in kontrol portu yoklanır, sim'in bildirdiği
    # kayıt kendiliğinden açılır ve canlı akar; klasörün oturması beklenmez, yeni satırlar aynı oturuma eklenir.
    # =========================================================================

    MODES = ('playback', 'control')

    def _init_live(self):
        self.mode = 'playback'
        self.control_port = 6001      # sim'in kontrol portu (main.py --control-port)
        self.sim_connected = False    # kontrol kipinde sim cevap veriyor mu
        self.live_status = None       # canlı kayıtta sim'in durumu + control_port, operator; değilse None
        self.live_directory = None    # canlı olarak açılan klasör; canlı bitince tam okuma aynı oturumla yapılır
        self.live_tail = None         # canlı klasörün yalnız yeni satırlarını okuyan LiveTail

    def set_mode(self, mode, control_port=None):
        if mode not in self.MODES:
            raise ValueError('Kip playback ya da control olmalı')
        is_valid_port = (control_port is None or (type(control_port) is int and 1 <= control_port <= 65535))
        if not is_valid_port:
            raise ValueError('Kontrol portu 1–65535 arasında olmalı')
        with self.lock:
            self.mode = mode
            self.control_port = control_port or self.control_port
            if mode == 'playback':
                self.sim_connected, self.live_status = False, None

    def _refresh_live(self):
        """Kontrol kipinde sim cevap veriyorsa kaydını açar, yeni satırları yayınlar ve True döner; değilse False (eski yol)."""
        status = None
        if self.mode == 'control':
            try:
                status = send_control(self.control_port, {'type': 'status'})['status']
            except (OSError, ValueError):
                status = None                                  # sim yok ya da kapandı: eski yol son hâli okur
        is_live = (status is not None and not status.get('finished') and isinstance(status.get('recording'), str))
        if is_live:
            self._attach(Path(status['recording']))
            manifest, _ = read_manifest(self.directory)
            self._publish_live(self.control_port, manifest or {}, status)
        with self.lock:
            self.sim_connected = is_live
            if not is_live:
                self.live_status = None
        if not is_live and self.live_tail is not None:
            self.live_tail.close()
            self.live_tail = None
        return is_live

    def _attach(self, directory):
        """Sim'in kaydı açık kayıt değilse ona geç (open_catalog'un yaptığı sıfırlama; update_lock zaten tutuluyor)."""
        directory = directory.resolve()
        if directory != self.directory and directory.is_dir():
            with self.lock:
                self.directory = directory
                self.loaded_signature = self.pending_signature = self.attempted_signature = None
                self.phase, self.error = 'waiting', None

    def _publish_live(self, port, manifest, status):
        if self.live_tail is None or self.live_tail.directory != self.directory:
            if self.live_tail is not None:
                self.live_tail.close()
            self.live_tail = LiveTail(self.directory)
        with self.lock:
            is_same_session = (self.live_directory == self.directory and bool(self.samples))
            since_s = self.samples[-1]['sim_time_s'] if is_same_session else -math.inf
        try:
            samples, entities = self.live_tail.read(read_recording, since_s)   # kayıt baştan okunmaz
        except (OSError, ValueError, csv.Error):              # satır yarım yazılmış olabilir: sonraki yoklamada yine denenir
            samples, entities = None, None
        with self.lock:
            if self.live_directory != self.directory:         # canlı kayıt ilk kez açıldı: yeni oturum
                self.live_directory = self.directory
                self.session = str(uuid.uuid4())
                self.samples, self.entities = [], []
                self.active_directory = self.directory
                self.recording_name = self.directory.name
            if samples is not None:
                published_last = self.samples[-1]['sim_time_s'] if self.samples else -math.inf
                for row in new_rows(samples, published_last, safe_horizon(samples), bool(status.get('paused'))):
                    row['sequence'] = len(self.samples) + 1
                    self.samples.append(row)
                self.entities = entities
                self.warnings = recording_warnings(entities)
            self.loaded_signature = self.pending_signature = self.attempted_signature = None   # canlı bitince tam okunur
            self.phase, self.error = ('ready' if self.samples else 'waiting'), None
            self.live_status = dict(status, control_port=port, operator=(manifest.get('live') or {}).get('operator'))

    def _session_after_live(self):
        """Canlı açılan klasörün tam okuması aynı oturumla yayınlanır: tarayıcı kalan satırları alır, baştan yüklemez."""
        session = self.session if self.live_directory == self.directory else None
        self.live_directory = None
        return session

    def control(self, request):
        """Tarayıcının emrini sim'in kontrol portuna iletir; açık kayıt canlı değilse hata."""
        with self.lock:
            status = self.live_status
        if status is None:
            raise ValueError('Açık kayıt canlı değil; emir gönderilemez')
        reply = send_control(status['control_port'], request)
        with self.lock:
            if self.live_status is not None:
                self.live_status = dict(self.live_status, **reply['status'])
        return reply


# ---------------------------------------------------------------------------
# ALT KLASÖR: kökün altındaki uçuşlar (ör. recordings/agent/<koşu>/ucuslar/<uçuş>) menüde klasör satırı olarak görünür
# ---------------------------------------------------------------------------
FOLDER_SCAN_DEPTH = 5   # kökün çocuğundan en fazla bu kadar seviye aşağı bakılır
TACVIEW_OBJECT_NAME = re.compile(r'.*\[[^\[\]]+\]')   # "F-16 (çağrı) [Blue]": renk ekli Tacview nesne adı


def is_flight_directory(directory):
    """Uçuş klasörü: nesne CSV'si var ve sim'in manifest.json'u ya da renk ekli Tacview nesne adı var.
    Eğitim koşusu klasörlerindeki degerlendirme.csv gibi tablolar klasörü uçuş yapmaz."""
    objects = object_files(directory)
    is_flight = (bool(objects) and ((directory / 'manifest.json').is_file()
                                    or any(TACVIEW_OBJECT_NAME.fullmatch(p.stem) for p in objects)))
    return is_flight


def flight_directories(directory, depth=FOLDER_SCAN_DEPTH):
    """directory altındaki uçuş klasörleri; uçuş klasörünün içine inilmez."""
    flights = []
    try:
        children = sorted(p for p in directory.iterdir() if p.is_dir())
    except OSError:
        children = []
    for child in children:
        if is_flight_directory(child):
            flights.append(child)
        elif depth > 1:
            flights += flight_directories(child, depth - 1)
    return flights


def folder_entry(root, child):
    """Uçuş içeren alt klasörün menü satırı; tek yola inen ara klasörler birleşir (agent / koşu / ucuslar)."""
    flights = flight_directories(child)
    entry = None
    if flights:
        target = Path(os.path.commonpath(flights))
        target = target.parent if target in flights else target   # tek uçuş: içine değil bulunduğu klasöre girilir
        modified = max((p.stat().st_mtime for flight in flights for p in recording_files(flight)), default=0)
        entry = dict(id='folder:' + hashlib.sha256(str(target).encode()).hexdigest()[:24], kind='folder',
                     name=' / '.join(target.relative_to(root).parts), path=str(target), flights=len(flights),
                     modified=modified)
    return entry


def folder_entries(root, children):
    """Kendisi uçuş olmayan çocuk klasörlerden klasör satırları; en yeni uçuşu olan en üstte."""
    entries = []
    for child in sorted(children):
        try:
            entry = None if is_flight_directory(child) else folder_entry(root, child)
        except OSError:
            entry = None
        entries += [entry] if entry else []
    entries.sort(key=lambda entry: (-entry['modified'], entry['name']))
    return entries
