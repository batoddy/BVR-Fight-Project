"""Kayıt spesifikasyonu v1 (packages/bvr-protocol/KAYIT_SPESIFIKASYONU_V1.md) kayıtlarını okur; dosyalara dokunmaz.

Neyin kayıtta olduğu yalnız manifest.json'dan öğrenilir: nesnelerin türü, takımı, modeli ve sahibi manifest'in objects
listesinde, kontrolcü kanalları ve türleri annotations alanında. Dosya ya da sütun adından tahmin yürütülmez.
Eski biçimdeki kayıtlar (schema_version 3/4) açılırken kayit_donustur.py ile geçici klasörde v1'e çevrilip okunur.
"""
import csv
import hashlib
import json
import math
import os   # alt klasör: os.path.commonpath
from pathlib import Path
import tempfile   # eski kayıt: geçici çeviri klasörü
import threading
import time
import uuid

from bvr_protocol import recording as spec
from kayit_donustur import OLD_CALCULATIONS, convert_recording   # eski kayıt
from telemetry import estimate_motion, add_velocity_vectors
from operator_control.live_link import LIVE_POLL_S, LiveTail, new_rows, safe_horizon, send_control   # operatör kontrolü


class EmptyRecording(ValueError):
    """Kayıt henüz ölçüm içermiyor."""


class OldRecording(ValueError):
    """Kayıt eski biçimde; read_recording onu v1'e çevirip okur."""


EVENT_LIMIT = 5000
OLD_FORMAT_MESSAGE = 'Bu kayıt eski biçimde (kayıt spesifikasyonu v1 öncesi)'


def object_files(directory):
    """Nesne telemetri dosyaları: objects/*.csv."""
    return sorted(p for p in (Path(directory) / spec.OBJECTS_DIRECTORY).glob('*.csv') if p.is_file())


def annotation_files(directory):
    return sorted(p for p in (Path(directory) / spec.ANNOTATIONS_DIRECTORY).glob('*.csv') if p.is_file())


def legacy_files(directory):
    """Eski biçimin üst düzey CSV dosyaları (nesneler ve calculations.csv); yalnız katalog ve silme için."""
    return sorted(p for p in Path(directory).glob('*.csv') if p.is_file())


def recording_files(directory):
    """Bir kaydı oluşturan bütün dosyalar (eski biçimin üst düzey CSV'leri dahil: silme kaydı yarım bırakmasın)."""
    directory = Path(directory)
    sidecars = [directory / name for name in (spec.MANIFEST_FILE, spec.EVENTS_FILE) if (directory / name).is_file()]
    return object_files(directory) + annotation_files(directory) + legacy_files(directory) + sidecars


def fingerprint(directory):
    return tuple((p.relative_to(directory).as_posix(), p.stat().st_size, p.stat().st_mtime_ns)
                 for p in sorted(recording_files(directory)))


def object_info(entry):
    """Manifest nesne kaydından sahnenin varlık bilgisi (arayüzün bugün kullandığı alan adlarıyla)."""
    team = str(entry.get('team', ''))
    is_missile = (entry['kind'] == 'missile')
    info = dict(id=Path(entry['file']).name, object_id=entry['id'], name=entry.get('name', entry['id']),
                model=entry.get('model', entry.get('type', '')), color=team,
                team=team.lower() if team.lower() in ('blue', 'red') else 'unknown', kind=entry['kind'],
                visual_model=entry.get('model_hint') or 'generic', file=entry['file'],
                agent_key=None if is_missile else entry['id'],
                carrier_key=entry.get('carrier') if is_missile else None,
                ammo_id=str(entry['slot']) if is_missile and entry.get('slot') is not None else None)
    return info

def ecef(lat_deg, lon_deg, height_m):
    """WGS84 geodetic latitude and ellipsoid height -> ECEF."""
    lat, lon = math.radians(lat_deg), math.radians(lon_deg)
    a, e2 = 6378137.0, 6.69437999014e-3
    n = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
    return ((n + height_m) * math.cos(lat) * math.cos(lon),
            (n + height_m) * math.cos(lat) * math.sin(lon),
            (n * (1 - e2) + height_m) * math.sin(lat))



METERS_PER_FOOT = 0.3048
METERS_PER_NM = 1852.0
MPS_PER_KNOT = METERS_PER_NM / 3600.0

# Ölçüm sütunları (ft/kt) sahne birimine (m, m/s) çevrilir; değer başka sütundan türetilmez.
SOURCE_FIELDS = {'alt_ft': ('altitude_m', METERS_PER_FOOT),
                 'tas_kt': ('true_airspeed_mps', MPS_PER_KNOT),
                 'vel_north_kt': ('local_velocity_north_mps', MPS_PER_KNOT),
                 'vel_east_kt': ('local_velocity_east_mps', MPS_PER_KNOT),
                 'vel_down_kt': ('local_velocity_down_mps', MPS_PER_KNOT),
                 # JSBSim forces/load-factor: gövdeye dik yük faktörü; düz uçuşta 1 g.
                 'load_factor_g': ('load_factor_g', 1.0),
                 # Gaz komutu (0..1). Komuttur, ölçüm değil; motor buna gecikmeyle uyar.
                 'cmd_throttle_norm': ('throttle_norm', 1.0),
                 # Yön komutu, derece 0..360. Komuttur; burun yönü buna doğru döner.
                 'cmd_heading_deg': ('heading_command_deg', 1.0)}
OWN_FIELDS = {'time_s': 'sim_time_s', 'lon_deg': 'longitude_deg', 'lat_deg': 'latitude_deg',
              'roll_deg': 'roll_deg', 'pitch_deg': 'pitch_deg', 'yaw_deg': 'heading_deg', 'mach': 'mach'}
OWN_REQUIRED = ('time_s', 'lon_deg', 'lat_deg', 'alt_ft')


def read_csv(path, handle, info):
    rows = []
    previous = {}
    reader = csv.DictReader(handle)
    if not reader.fieldnames:
        return []
    reader.fieldnames = [key.strip() for key in reader.fieldnames]
    if len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise ValueError(f'{path.name}: yinelenen sütun adı')
    names = set(reader.fieldnames)
    if not set(OWN_REQUIRED) <= names:
        raise ValueError(f'{path.name}: {", ".join(OWN_REQUIRED)} sütunları gerekli')
    fields = dict(OWN_FIELDS)
    time_column = 'time_s'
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


def read_object(path, info):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        return read_csv(path, handle, info)


def read_manifest(directory):
    """Kaydın kendini anlatan dosyası. v1 değilse OldRecording."""
    path = Path(directory) / spec.MANIFEST_FILE
    if not path.is_file():
        raise EmptyRecording('manifest.json henüz yazılmadı')
    try:
        manifest = json.loads(path.read_text(encoding='utf-8'))
    except (ValueError, OSError) as exc:
        raise ValueError(f'manifest.json okunamadı: {exc}') from exc
    if not spec.is_v1_manifest(manifest):
        raise OldRecording(OLD_FORMAT_MESSAGE)
    warnings = [f'manifest.json: {where}: {text}' for where, text in spec.manifest_errors(manifest)[:5]]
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


def parse_channel_value(channel, raw):
    """Kanal hücresini türüne göre çözer; boş hücre None (o karar anında gönderilmedi)."""
    raw = (raw or '').strip()
    kind = channel.get('type')
    value = None
    if raw and kind in ('number', 'percent', 'ring', 'distribution'):   # distribution: her seçenek sütunu bir olasılık
        value = float(raw)
        if not math.isfinite(value):
            raise ValueError(f"{channel['key']} sonlu değil")
    elif raw and kind == 'flag':
        value = raw in ('1', 'True', 'true')
    elif raw and kind == 'json':
        value = json.loads(raw)
    elif raw:
        value = raw                                   # text, maneuver ve bilinmeyen türler: ham metin
    return value


def read_annotations(directory, manifest):
    """Kontrolcü kanalları: {uçak id: {time_s: değerler}}. Değerler kanal türüyle çözülür.
    GEÇİŞ (adım 5'e kadar): arayüz NM/kt/ft anahtarlarının metre karşılıklarını (_m, _mps) bekler; burada eklenir."""
    result = {}
    for aircraft_id, annotation in (manifest.get('annotations') or {}).items():
        path = Path(directory) / annotation['file']
        channels = {column: channel for channel in annotation.get('channels', [])
                    for column in spec.channel_columns(channel)}
        if not path.is_file():
            continue
        with path.open(encoding='utf-8-sig', newline='') as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                try:
                    if None in row:
                        raise ValueError('sütun sayısı uyuşmuyor')
                    time_s = float(row.pop(spec.TIME_COLUMN))
                    values = {key: parse_channel_value(channels.get(key, dict(key=key, type='text')), raw)
                              for key, raw in row.items()}
                except (KeyError, TypeError, ValueError) as exc:
                    raise ValueError(f"{annotation['file']}, satır {reader.line_num}: {exc}") from exc
                values['id'] = aircraft_id
                for key, value in list(values.items()):
                    if key.endswith('_nm'):
                        values[key[:-3] + '_m'] = None if value is None else value * METERS_PER_NM
                    elif key.endswith('_kt'):
                        values[key[:-3] + '_mps'] = None if value is None else value * MPS_PER_KNOT
                    elif key.endswith('_ft'):
                        values[key[:-3] + '_m'] = None if value is None else value * METERS_PER_FOOT
                values.pop('id')
                result.setdefault(aircraft_id, {})[time_s] = values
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


def attach_outcomes(entities, events):
    """Her füzeye kayıttaki sonucu işler. Olay yoksa sonuç tahmin edilmez."""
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
        schema_version=manifest.get('format_version'),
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


def declared_channels(manifest):
    """Arayüz için: uçak id → bildirilen kanallar (manifest annotations)."""
    annotations = (manifest or {}).get('annotations') or {}
    channels = {aircraft_id: annotation.get('channels', []) for aircraft_id, annotation in annotations.items()}
    return channels


def read_recording(directory):
    """Kaydı okur; eski biçimdeyse önce v1'e çevirir."""
    try:
        result = read_v1_recording(directory)
    except OldRecording:
        result = read_old_recording(directory)
    return result


def read_old_recording(directory):
    """Eski kayıt sistemin geçici klasöründe v1'e çevrilip okunur; kaynak klasöre hiçbir şey yazılmaz."""
    with tempfile.TemporaryDirectory(prefix='bvr-eski-kayit-') as temporary:
        converted = Path(temporary) / 'kayit'
        try:
            convert_recording(Path(directory), converted)
        except (AttributeError, KeyError, TypeError, ValueError) as exc:   # eksik ya da bozuk eski manifest
            raise ValueError(f'{OLD_FORMAT_MESSAGE} ve çevrilemedi: {type(exc).__name__}: {exc}') from exc
        result = read_v1_recording(converted)
    return result


def read_v1_recording(directory):
    directory = Path(directory)
    manifest, warnings = read_manifest(directory)
    infos = [object_info(entry) for entry in manifest.get('objects', [])]
    paths = [directory / info['file'] for info in infos]
    samples, entities = assemble([read_object(path, info) for path, info in zip(paths, infos) if path.is_file()], infos)
    # Kanal ve olay dosyaları ek bilgidir: okunamazsa kayıt yine açılır, eksik olan uyarıda listelenir.
    missing = []
    try:
        annotations = read_annotations(directory, manifest)
    except (OSError, ValueError, csv.Error) as exc:
        annotations = {}
        missing.append(f'Kontrolcü kanalları okunamadı ({exc}); hesap alanları gösterilmiyor.')
    calculation_warnings = attach_calculations(samples, annotations)
    try:
        events, event_warnings = read_events(directory)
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
        raise EmptyRecording('Kayıtta henüz ölçüm yok')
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
                owner, source = stated[0]['id'], 'manifest'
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
        warnings.append('Bazı füzelerin taşıyıcısı kayıtta bulunamadı; sahiplik gösterilmiyor.')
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
        except (OSError, ValueError, csv.Error) as exc:   # çevrilemeyen eski kayıt da burada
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
                count = len(object_files(directory) or [p for p in legacy_files(directory) if p.name != OLD_CALCULATIONS])   # eski kayıt: nesneler üst düzeyde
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
        for subdirectory in (directory / spec.OBJECTS_DIRECTORY, directory / spec.ANNOTATIONS_DIRECTORY):
            if subdirectory.is_dir() and not any(subdirectory.iterdir()):
                subdirectory.rmdir()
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
        self.thread = threading.Thread(target=watch, name='recording-reader', daemon=True)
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
            return dict(schema_version=3, source='bvr-recording-v1', session=self.session,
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
                        channels=declared_channels(self.entities[0].get('manifest')) if self.entities else {},   # kayıt v1: uçak → kanallar
                        controllers=(self.entities[0].get('manifest') or {}).get('controllers', {}) if self.entities else {},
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


def is_flight_directory(directory):
    """Uçuş klasörü: manifest.json ve nesne dosyası var (v1: objects/*.csv; eski biçim: üst düzey *.csv, açılınca
    v1'e çevrilir). Eğitim koşusu klasörlerindeki degerlendirme.csv gibi tablolar klasörü uçuş yapmaz."""
    has_objects = bool(object_files(directory)) or bool(legacy_files(directory))
    is_flight = (has_objects and (directory / spec.MANIFEST_FILE).is_file())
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
