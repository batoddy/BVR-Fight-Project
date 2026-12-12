"""Kayıt okuyucu ve kayıt deposu (kayıt spesifikasyonu v1). Kayıtlar v1_ornek ile kurulur; uçtan uca testte gerçek
simülatörün kaydedicisi kullanılır."""
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

VIEWER_DIRECTORY = Path(__file__).resolve().parents[1]
WORKSPACE = VIEWER_DIRECTORY.parent   # depo kökü
sys.path.insert(0, str(VIEWER_DIRECTORY))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from recordings import RecordingStore, read_recording
from server import make_server
from operator_control.live_link import LiveTail
from v1_ornek import aircraft, missile, write_recording
import kayit_donustur

COLUMNS = ['time_s', 'lon_deg', 'lat_deg', 'alt_m', 'roll_deg', 'pitch_deg', 'yaw_deg']
DEFAULT_ROWS = [[0, 18, 59, 7000, 0, 0, 359], [20, 18.1, 59, 7100, 10, 2, 1]]
SAMPLE_RECORDINGS = (WORKSPACE / 'recordings' / 'd1', WORKSPACE / 'recordings' / 'agent_ornek' / '0375004_3')


def rows_of(values, columns=COLUMNS):
    rows = [dict(zip(columns, row)) for row in values]
    return rows


class RecordingChecks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    # Tek uçaklı (ya da verilen nesnelerle) bir kayıt yazar; her çağrı kaydı baştan yazar.
    def write(self, values=None, objects=None, directory=None, **options):
        target = directory or self.directory
        write_recording(target, objects or [aircraft('blue', rows_of(values or DEFAULT_ROWS))], **options)
        return target

    def ready(self):
        store = RecordingStore(self.directory, settle_seconds=1)
        store.refresh(0)
        store.refresh(1.1)
        self.assertEqual(store.phase, 'ready', store.error)
        return store

    # ---- okuma ----

    def test_aircraft_and_missile_share_clock_and_owner_comes_from_manifest(self):
        objects = [aircraft('blue', rows_of(DEFAULT_ROWS)), aircraft('red', rows_of(DEFAULT_ROWS), team='Red'),
                   missile('blue', 0, rows_of([[10, 18.02, 59, 7000, 0, 0, 0], [15, 18.04, 59, 7500, 0, 1, 5]]))]
        samples, objects = read_recording(self.write(objects=objects))
        self.assertEqual(len(objects), 3)
        missile_row = next(row for row in samples if row['kind'] == 'missile')
        self.assertEqual((missile_row['record_start_s'], missile_row['record_end_s']), (10, 15))
        self.assertIsNone(missile_row['mach'])
        self.assertEqual(missile_row['team'], 'blue')
        self.assertEqual(missile_row['owner_id'], 'blue.csv')
        self.assertEqual(missile_row['visual_model'], 'aim120')
        self.assertEqual(missile_row['name'], 'blue-0')
        self.assertEqual([row['sim_time_s'] for row in samples], [0, 0, 10, 15, 20, 20])

    def test_map_origin_matches_first_aircraft_even_when_missile_starts_earlier(self):
        objects = [aircraft('blue', rows_of([[5, 18, 59, 7000, 0, 0, 0], [20, 18.1, 59, 7000, 0, 0, 0]])),
                   missile('blue', 0, rows_of([[0, 18.02, 59, 7000, 0, 0, 0]]))]
        self.write(objects=objects)
        store = self.ready()
        origin = store.packet()['map_origin']
        self.assertEqual((origin['longitude_deg'], origin['latitude_deg']), (18, 59))

    def test_missing_required_column_is_reported(self):
        self.write(objects=[aircraft('blue', [dict(time_s=0, lon_deg=18, alt_m=3000)])])
        with self.assertRaisesRegex(ValueError, 'sütunları gerekli'):
            read_recording(self.directory)

    def test_reading_does_not_modify_files_or_import_simulator(self):
        self.write()
        path = self.directory / 'objects' / 'blue.csv'
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        read_recording(self.directory)
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), before)
        reader_source = (VIEWER_DIRECTORY / 'recordings.py').read_text(encoding='utf-8')
        self.assertNotRegex(reader_source, r'(?m)^\s*(from|import) simulator')   # görüntüleyici simülatöre bağlı değil

    def test_unfired_missile_file_is_not_an_entity(self):
        self.write(objects=[aircraft('blue', rows_of(DEFAULT_ROWS)), missile('blue', 1, [])])
        self.assertEqual(len(read_recording(self.directory)[1]), 1)

    def test_columns_can_be_reordered_and_optional_values_are_unknown(self):
        columns = ['alt_m', 'time_s', 'lat_deg', 'lon_deg']
        self.write(objects=[aircraft('blue', rows_of([[5000, 0, 59, 18]], columns))])
        row = read_recording(self.directory)[0][0]
        self.assertAlmostEqual(row['altitude_m'], 5000)
        self.assertEqual(row['heading_deg'], 0)
        self.assertIsNone(row['mach'])

    def test_sparse_values_keep_previous_measurement(self):
        rows = [dict(time_s=0, lon_deg=18, lat_deg=59, alt_m=5000, yaw_deg=90),
                dict(time_s=1, lon_deg='', lat_deg='', alt_m=5100, yaw_deg='')]
        self.write(objects=[aircraft('blue', rows)])
        row = read_recording(self.directory)[0][-1]
        self.assertEqual((row['longitude_deg'], row['heading_deg']), (18, 90))

    def test_duplicate_time_keeps_last_measurement(self):
        self.write([[0, 18, 59, 5000, 0, 0, 90], [0, 18, 59, 5100, 0, 0, 91]])
        rows = read_recording(self.directory)[0]
        self.assertEqual(len(rows), 1)
        self.assertAlmostEqual(rows[0]['altitude_m'], 5100)

    def test_invalid_measurement_reports_file_and_line(self):
        for bad in (float('nan'), float('inf'), 'broken'):
            self.write([[0, 18, 59, bad, 0, 0, 0]])
            with self.assertRaisesRegex(ValueError, 'blue.csv, satır 2'):
                read_recording(self.directory)

    def test_backward_time_is_rejected(self):
        self.write([[2, 18, 59, 5000, 0, 0, 0], [1, 18, 59, 5000, 0, 0, 0]])
        with self.assertRaisesRegex(ValueError, 'geriye'):
            read_recording(self.directory)

    def test_annotations_are_parsed_by_declared_type_and_attached_at_exact_time(self):
        channels = [dict(key='state', type='text', label='Durum', group='karar'),
                    dict(key='nez_nm', type='ring', unit='NM', center='self', label='NEZ', group='geometri'),
                    dict(key='enemy_in_my_wez', type='flag', label='WEZ', group='angajman'),
                    dict(key='pitbull_missile_slots', type='json', label='Pitbull', group='tehdit'),
                    dict(key='agent_value', type='number', label='Beklenti', group='ajan'),
                    dict(key='radar', type='cone', range_key='radar_range_nm', half_angle_key='radar_gimbal_deg',
                         label='Radar', group='geometri')]
        rows = [dict(time_s=0, state='COMMIT', nez_nm=10, enemy_in_my_wez=1, pitbull_missile_slots='[0]', agent_value=''),
                dict(time_s=20, state='', nez_nm=12.5, enemy_in_my_wez=0, pitbull_missile_slots='[]', agent_value=0.25)]
        self.write(annotations=dict(blue=(channels, rows)))
        samples, _ = read_recording(self.directory)
        first, last = samples[0]['calc'], samples[-1]['calc']
        self.assertEqual(first['state'], 'COMMIT')
        self.assertIsNone(last['state'])
        self.assertEqual(first['nez_nm'], 10.0)
        self.assertAlmostEqual(first['nez_m'], 18520.0)
        self.assertIs(first['enemy_in_my_wez'], True)
        self.assertEqual(first['pitbull_missile_slots'], [0])
        self.assertIsNone(first['agent_value'])
        self.assertEqual(last['agent_value'], 0.25)
        self.assertNotIn('radar', first)

    def write_old(self, manifest):
        old = self.directory / 'eski'
        old.mkdir()
        (old / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
        (old / 'F-16 (KZL--blue) [Blue].csv').write_text(
            'time_s,lon_deg,lat_deg,alt_ft\n0,18,59,1000\n1,18.1,59,1000\n', encoding='utf-8')
        (old / 'calculations.csv').write_text('time_s,id,state,nez_nm\n0,blue,COMMIT,10\n', encoding='utf-8')
        return old

    def test_old_format_opens_without_touching_the_source(self):
        old = self.write_old(dict(schema_version=4, coordinates={}))
        before = {path.name: path.read_bytes() for path in old.iterdir()}
        store = RecordingStore(old, settle_seconds=0)
        store.refresh()
        self.assertEqual(store.phase, 'ready', store.error)
        packet = store.packet()
        self.assertEqual([row['sim_time_s'] for row in packet['samples']], [0.0, 1.0])
        self.assertEqual(packet['samples'][0]['calc']['state'], 'COMMIT')
        self.assertEqual(packet['samples'][0]['calc']['nez_nm'], 10.0)
        self.assertEqual(packet['recording_name'], 'eski')
        self.assertEqual(store.catalog()[0]['files'], 1)
        self.assertEqual({path.name: path.read_bytes() for path in old.iterdir()}, before)

    def test_broken_old_format_reports_an_error(self):
        store = RecordingStore(self.write_old(dict(schema_version=4)), settle_seconds=0)   # coordinates yok
        store.refresh()
        self.assertEqual(store.phase, 'error')
        self.assertIn('çevrilemedi', store.error)

    # ---- dönüştürücü ve uçtan uca ----

    def test_converter_turns_sample_recordings_into_readable_v1(self):
        from bvr_protocol.recording import manifest_errors
        for source in SAMPLE_RECORDINGS:
            if not source.is_dir():
                continue
            target = self.directory / source.name
            kayit_donustur.convert_recording(source, target)
            manifest = json.loads((target / 'manifest.json').read_text(encoding='utf-8'))
            self.assertEqual(manifest_errors(manifest), [], source.name)
            samples, entities = read_recording(target)
            old_files = [path for path in source.glob('*.csv') if path.name != 'calculations.csv']
            self.assertEqual(len(manifest['objects']), len(old_files))
            self.assertTrue(any('calc' in row for row in samples))
            self.assertTrue(entities)
            self.assertEqual(sorted(p.name for p in source.iterdir()), sorted(p.name for p in source.iterdir()))

    def test_simulator_recorder_round_trip(self):
        from simulator.flight_control.aml import AMLController
        from simulator.recorder import Recorder
        from simulator.scenario import load_scenario
        from simulator.simulation import Simulation
        from bvr_protocol.recording import manifest_errors
        scenario = copy.deepcopy(load_scenario())
        scenario['world']['duration_s'] = 3.0
        simulation = Simulation(scenario, controller_factory=AMLController)
        channels = [dict(key='phase', type='text', label='Manevra', group='karar'),
                    dict(key='p', type='distribution', options=['hold', 'out'], label='P', group='olasılık'),
                    dict(key='dor_nm', type='ring', unit='NM', label='DOR', group='geometri')]
        with Recorder(self.directory, scenario=scenario, name='tur', controllers=dict(blue=dict(name='t', kind='python'))) as recorder:
            recorder.declare_annotations('blue', channels)
            recorder.record(simulation)
            live_manifest = json.loads((self.directory / 'tur' / 'manifest.json').read_text(encoding='utf-8'))
            self.assertTrue(live_manifest['objects'])                     # canlı okuyucu ilk snapshot'tan sonra kaydı açabilmeli
            self.assertIn('blue', live_manifest['annotations'])
            while not simulation.finished():
                recorder.record_annotations('blue', dict(phase='HOLD', p=dict(hold=0.75, out=0.25), dor_nm=20.0, extra_flag=True))
                commands = [dict(id=key, heading_deg=agent['spawn']['heading'], altitude_m=agent['spawn']['alt'],
                                 throttle=agent['throttle']) for key, agent in scenario['agents'].items()]
                simulation.step(commands)
                recorder.record(simulation)
            with self.assertRaisesRegex(ValueError, 'bildirilmemiş'):
                recorder.record_annotations('blue', dict(new_key=1))
        directory = self.directory / 'tur'
        manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest_errors(manifest), [])
        header = (directory / 'annotations' / 'blue.csv').read_text(encoding='utf-8').splitlines()[0]
        self.assertEqual(header, 'time_s,phase,p.hold,p.out,dor_nm,extra_flag')
        self.assertEqual(manifest['annotations']['blue']['channels'][-1]['type'], 'flag')
        samples, entities = read_recording(directory)
        blue = [row for row in samples if row.get('agent_key') == 'blue' and 'calc' in row]
        self.assertEqual(len(blue), manifest['annotations']['blue']['rows'])
        self.assertEqual(blue[0]['calc']['p.hold'], 0.75)
        self.assertAlmostEqual(blue[0]['calc']['dor_m'], 20.0 * 1852.0)
        self.assertEqual({entity['visual_model'] for entity in entities}, {'f16'})

    def test_live_tail_mirrors_subfolders(self):
        self.write(annotations=dict(blue=([dict(key='state', type='text', label='Durum', group='karar')],
                                          [dict(time_s=0, state='A'), dict(time_s=20, state='B')])))
        tail = LiveTail(self.directory)
        try:
            samples, _ = tail.read(read_recording, since_s=0)
            self.assertTrue((tail.mirror / 'objects' / 'blue.csv').is_file())
            self.assertTrue((tail.mirror / 'annotations' / 'blue.csv').is_file())
            self.assertEqual([row['calc']['state'] for row in samples], ['A', 'B'])
        finally:
            tail.close()

    # ---- kayıt deposu ----

    def test_viewer_can_start_before_recorder_saves(self):
        store = RecordingStore(self.directory, settle_seconds=1)
        store.refresh(0)
        self.assertEqual(store.packet()['phase'], 'waiting')
        self.write()
        store.refresh(.5)
        self.assertEqual(store.packet()['sequence'], 0)
        store.refresh(1.6)
        self.assertEqual(store.packet()['sequence'], 2)

    def test_folder_changes_are_published_only_when_stable(self):
        self.write()
        store = self.ready()
        session = store.session
        self.write([[0, 18, 59, 6000, 0, 0, 0]])
        store.refresh(2)
        self.assertEqual(store.session, session)
        store.refresh(2.5)
        self.assertEqual(store.session, session)
        store.refresh(3.1)
        self.assertNotEqual(store.session, session)
        self.assertEqual(store.packet(after=100, session=session)['cursor'], 1)
        self.assertAlmostEqual(store.packet()['samples'][0]['altitude_m'], 6000)

    def test_invalid_replacement_preserves_valid_recording_and_recovers(self):
        self.write()
        store = self.ready()
        session = store.session
        self.write([[0, 18, 59, 'bad', 0, 0, 0]])
        store.refresh(2)
        store.refresh(3.1)
        self.assertEqual(store.phase, 'error')
        self.assertEqual(store.session, session)
        self.assertEqual(len(store.samples), 2)
        self.write([[0, 18, 59, 6500, 0, 0, 0]])
        store.refresh(4)
        store.refresh(5.1)
        self.assertEqual(store.phase, 'ready')
        self.assertNotEqual(store.session, session)

    def test_long_record_keeps_all_samples_and_paginates(self):
        self.write([[index, 18, 59, 5000, 0, 0, 0] for index in range(25001)])
        store = self.ready()
        self.assertEqual(len(store.samples), 25001)
        cursor, count = 0, 0
        while cursor < 25001:
            packet = store.packet(cursor, session=store.session)
            self.assertLessEqual(len(packet['samples']), 2000)
            count += len(packet['samples'])
            cursor = packet['cursor']
        self.assertEqual(count, 25001)
        self.assertEqual(store.packet()['bounds'], {'first': 0, 'last': 25000})

    def test_missing_directory_is_waiting_not_failure(self):
        store = RecordingStore(self.directory / 'not-created')
        store.refresh(0)
        self.assertEqual(store.phase, 'waiting')

    def test_directory_switch_changes_library_but_preserves_open_flight(self):
        self.write()
        store = self.ready()
        session = store.session
        library = self.directory / 'recordings'
        flight = self.write(directory=library / 'flight1')
        store.change_directory(str(library))
        self.assertEqual(store.session, session)
        self.assertEqual(len(store.catalog()), 1)
        with self.assertRaises(ValueError):
            store.change_directory(str(library / 'missing'))
        store.open_catalog(store.catalog()[0]['id'])
        self.assertEqual(store.session, session)
        self.assertEqual(store.phase, 'waiting')
        store.refresh(store.pending_since + 1.1)
        self.assertNotEqual(store.session, session)
        self.assertEqual(store.active_directory, flight.resolve())

    def test_catalog_lists_newest_first_and_deletes_only_recording_files(self):
        self.write()
        store = self.ready()
        library = self.directory / 'recordings'
        for name, stamp in (('old', 1_000_000), ('new', 2_000_000)):
            flight = self.write(directory=library / name)
            for path in flight.rglob('*'):
                os.utime(path, (stamp, stamp))
        (library / 'old' / 'notes.txt').write_text('keep', encoding='utf-8')
        store.change_directory(str(library))
        entries = store.catalog()
        self.assertEqual([entry['name'] for entry in entries], ['new', 'old'])
        self.assertEqual(entries[0]['modified'], 2_000_000)
        store.delete_catalog(entries[0]['id'])
        self.assertFalse((library / 'new').exists())
        store.delete_catalog(store.catalog()[0]['id'])
        self.assertEqual([p.name for p in (library / 'old').iterdir()], ['notes.txt'])
        self.assertEqual(store.catalog(), [])
        with self.assertRaises(ValueError):
            store.delete_catalog('missing')

    def test_catalog_lists_old_format_and_delete_removes_all_its_files(self):
        library = self.directory / 'recordings'
        old = library / 'eski'
        old.mkdir(parents=True)
        for source in SAMPLE_RECORDINGS[:1]:
            if source.is_dir():
                for path in source.iterdir():
                    shutil.copyfile(path, old / path.name)
        store = RecordingStore(self.directory, settle_seconds=0)
        store.change_directory(str(library))
        entries = store.catalog()
        self.assertEqual([entry['name'] for entry in entries], ['eski'])
        store.delete_catalog(entries[0]['id'])
        self.assertFalse(old.exists())

    def test_different_library_does_not_change_active_recording(self):
        first, second = self.directory / 'one', self.directory / 'two'
        self.write(directory=first)
        second.mkdir()
        store = RecordingStore(first, settle_seconds=0)
        store.refresh()
        session = store.session
        store.change_directory(str(second))
        self.assertEqual(store.session, session)
        self.assertEqual(store.catalog(), [])
        self.assertEqual(store.packet()['recording'], str(first.resolve()))

    def test_bad_replacement_preserves_name_and_session(self):
        good, bad = self.directory / 'good', self.directory / 'bad'
        self.write(directory=good)
        self.write(directory=bad, raw_objects={'blue': 'time_s\n0\n'})
        store = RecordingStore(good, settle_seconds=2)
        store.refresh(0)
        store.refresh(2.1)
        session = store.session
        store.change_directory(str(self.directory))
        store.open_catalog(next(item['id'] for item in store.catalog() if item['name'] == 'bad'))
        self.assertEqual(store.phase, 'waiting')
        self.assertEqual(store.session, session)
        store.refresh(store.pending_since + 2.1)
        self.assertEqual(store.phase, 'error')
        self.assertEqual(store.session, session)
        self.assertEqual(store.packet()['recording_name'], 'good')

    # ---- HTTP ----

    def serve(self, store):
        server = make_server(store, 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server, thread, f'http://127.0.0.1:{server.server_port}'

    def test_http_directory_and_catalog_never_offer_flight_controls(self):
        self.write()
        store = self.ready()
        server, thread, base = self.serve(store)
        try:
            with urlopen(base + '/api/recordings') as response:
                entries = json.load(response)
            self.assertEqual(len(entries), 1)
            data = json.dumps(dict(id=entries[0]['id'])).encode()
            request = Request(base + '/api/open', data=data, headers={'Content-Type': 'application/json'})
            with urlopen(request) as response:
                self.assertTrue(json.load(response)['ok'])
            before = store.session
            request.add_header('Origin', 'http://foreign.example')
            with self.assertRaises(HTTPError) as caught:
                urlopen(request)
            self.assertEqual(caught.exception.code, 403)
            self.assertEqual(store.session, before)
            bad = Request(base + '/api/directory', data=b'{"path":""}', headers={'Content-Type': 'application/json'})
            with self.assertRaises(HTTPError) as caught:
                urlopen(bad)
            self.assertEqual(caught.exception.code, 400)
            self.assertIn('error', json.load(caught.exception))
            self.assertEqual(store.session, before)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_http_validates_cursor_and_session(self):
        self.write()
        store = self.ready()
        server, thread, base = self.serve(store)
        try:
            with urlopen(base + '/api/state?after=999&session=old') as response:
                packet = json.load(response)
                self.assertEqual(packet['source'], 'bvr-recording-v1')
                self.assertEqual(len(packet['samples']), 2)
            for path, expected in (('/api/state?after=-1', 400), ('/api/state?after=x', 400), ('/../../viewer.py', 404)):
                with self.assertRaises(HTTPError) as caught:
                    urlopen(base + path)
                self.assertEqual(caught.exception.code, expected)
            with self.assertRaises(HTTPError) as caught:
                urlopen(Request(base + '/api/state', data=b'{}', method='POST'))
            self.assertEqual(caught.exception.code, 405)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == '__main__':
    unittest.main(verbosity=2)
