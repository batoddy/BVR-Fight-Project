"""Hareket tahmini: kayıtlı hız vektörü, konumdan türetilen hız, envanter. Kayıtlar v1 biçiminde (v1_ornek)."""
import math
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from recordings import RecordingStore, read_recording
from telemetry import standard_temperature
from v1_ornek import aircraft, missile, write_recording


def point(time_s, lon, lat, alt_m, **extra):
    row = dict(time_s=time_s, lon_deg=lon, lat_deg=lat, alt_m=alt_m)
    row.update(extra)
    return row


def read_objects(objects):
    with tempfile.TemporaryDirectory() as temporary:
        write_recording(temporary, objects)
        result = read_recording(temporary)
    return result


class TelemetryTests(unittest.TestCase):
    def test_recorded_ned_velocity_is_used_even_when_position_and_heading_disagree(self):
        rows = [point(t, 18, 59, 5000, yaw_deg=180, vel_north_fps=100, vel_east_fps=200, vel_down_fps=-50) for t in (0, 1)]
        samples, _ = read_objects([aircraft("blue", rows)])
        for row in samples:
            self.assertEqual(row['velocity_source'], 'recorded')
            self.assertAlmostEqual(row['velocity_north_mps'], 30.48)
            self.assertAlmostEqual(row['velocity_east_mps'], 60.96)
            self.assertAlmostEqual(row['velocity_up_mps'], 15.24)

    def test_vector_without_recorded_velocity_comes_from_position_not_attitude(self):
        samples, _ = read_objects([aircraft("blue", [point(0, 18, 59, 5000, yaw_deg=0), point(2, 18.01, 59, 5020, yaw_deg=0)])])
        for row in samples:
            self.assertEqual(row['velocity_source'], 'position')
            self.assertAlmostEqual(row['velocity_east_mps'], (samples[1]['east_m'] - samples[0]['east_m']) / 2)
            self.assertGreater(row['velocity_east_mps'], 200)
            self.assertAlmostEqual(row['velocity_up_mps'], 10)

    def test_single_sample_cannot_invent_direction_from_tas_or_yaw(self):
        samples, _ = read_objects([aircraft("blue", [point(0, 18, 59, 5000, yaw_deg=90, tas_mps=250)])])
        self.assertIsNone(samples[0]['velocity_source'])
        self.assertTrue(all(samples[0][key] is None for key in ('velocity_north_mps', 'velocity_east_mps', 'velocity_up_mps')))

    def test_missile_velocity_fallback_uses_actual_displacement(self):
        samples, _ = read_objects([missile("blue", 0, [point(10, 18, 59, 7000), point(12, 18.02, 59, 7100)])])
        self.assertTrue(all(row['velocity_source'] == 'position' for row in samples))
        self.assertTrue(all(abs(row['velocity_up_mps'] - 50) < 1e-6 for row in samples))
        self.assertGreater(samples[0]['velocity_east_mps'], 500)

    def test_velocity_rotates_from_each_objects_local_frame_to_recording_frame(self):
        blue = aircraft("blue", [point(0, 18, 59, 5000, vel_north_fps=0, vel_east_fps=100, vel_down_fps=0)])
        red = aircraft("red", [point(0, 19, 59, 5000, vel_north_fps=0, vel_east_fps=100, vel_down_fps=0)], team="Red")
        samples, _ = read_objects([blue, red])
        other = next(row for row in samples if row['team'] == 'red')
        self.assertAlmostEqual(other['velocity_east_mps'], 30.48 * math.cos(math.radians(1)))
        self.assertAlmostEqual(other['velocity_north_mps'], 30.48 * math.sin(math.radians(59)) * math.sin(math.radians(1)))

    def test_speed_uses_true_elapsed_time_and_initial_sample_is_not_false_zero(self):
        samples, _ = read_objects([aircraft("blue", [point(0, 18, 59, 5000), point(0.2, 18, 59, 5002), point(1.7, 18, 59, 5017)])])
        for row in samples:
            self.assertAlmostEqual(row['position_speed_mps'], 10, delta=1e-6)
            self.assertIsNone(row['true_airspeed_mps'])
            self.assertIsNone(row['mach'])
            self.assertGreater(row['estimated_mach'], 0)

    def test_recorded_tas_and_mach_take_precedence(self):
        rows = [point(0, 18, 59, 5000, tas_mps=250, mach=0.8), point(2, 18.01, 59, 5000, tas_mps=260, mach=0.9)]
        samples, _ = read_objects([aircraft("blue", rows)])
        self.assertEqual([round(row['true_airspeed_mps'], 9) for row in samples], [250, 260])
        self.assertEqual([row['mach'] for row in samples], [.8, .9])
        self.assertTrue(all(row['position_speed_mps'] is None and row['estimated_mach'] is None for row in samples))

    def test_single_sample_stays_unknown_and_stationary_track_is_zero(self):
        samples, _ = read_objects([aircraft("blue", [point(0, 18, 59, 5000)])])
        self.assertIsNone(samples[0]['position_speed_mps'])
        samples, _ = read_objects([aircraft("blue", [point(0, 18, 59, 5000), point(1, 18, 59, 5000)])])
        self.assertEqual(samples[0]['position_speed_mps'], 0)
        self.assertEqual(samples[1]['estimated_mach'], 0)

    def test_inventory_preserves_unfired_missiles_without_spawning_them(self):
        objects = [aircraft("blue", [point(0, 18, 59, 5000), point(10, 18.01, 59, 5000)]),
                   missile("blue", 0, [point(3, 18, 59, 5000), point(5, 18.01, 59, 5000)]),
                   missile("blue", 1, [])]
        samples, entities = read_objects(objects)
        self.assertEqual(len(entities), 2)
        inventory = next(entity for entity in entities if entity['kind'] == 'aircraft')['inventory']
        self.assertEqual(len(inventory), 2)
        self.assertEqual(inventory[0]['owner_id'], 'blue.csv')
        self.assertEqual(inventory[0]['ownership_source'], 'manifest')
        self.assertEqual((inventory[0]['record_start_s'], inventory[0]['record_end_s']), (3, 5))
        self.assertFalse(inventory[1]['has_track'])
        self.assertTrue(all(row['id'] != inventory[1]['id'] for row in samples))
        with tempfile.TemporaryDirectory() as temporary:
            write_recording(temporary, objects)
            store = RecordingStore(temporary, settle_seconds=0)
            store.refresh()
            self.assertEqual(len(store.packet()['inventory']['blue.csv']), 2)

    def test_missile_without_stated_carrier_is_not_assigned_by_team(self):
        objects = [aircraft("blue", [point(0, 18, 59, 5000)]), aircraft("wingman", [point(0, 18.1, 59, 5000)]),
                   missile("ghost", 0, [])]
        _, entities = read_objects(objects)
        self.assertTrue(all(not entity['inventory'] for entity in entities if entity['kind'] == 'aircraft'))
        self.assertIsNone(entities[0]['unassigned_inventory'][0]['owner_id'])

    def test_standard_atmosphere_boundaries_and_limits(self):
        self.assertAlmostEqual(standard_temperature(11000), 216.65)
        self.assertAlmostEqual(standard_temperature(20000), 216.65)
        self.assertAlmostEqual(standard_temperature(32000), 228.65)
        self.assertIsNone(standard_temperature(90000))


if __name__ == '__main__':
    unittest.main()
