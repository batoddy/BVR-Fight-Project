"""Füze altyapısı: atmosfer, Dünya dönüşümleri, sürükleme eğrisi, atış ve uçuş yaşam döngüsü.

Güdüm/arayıcı/tapa boşken füze güdümsüz uçar; bu testler o haliyle geçer.
"""
import math
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))   # src/

from simulator.data import load_missile
from simulator.physics import atmosphere, earth
from simulator.scenario import load_scenario
from simulator.simulation import Simulation
from simulator.weapons import fuze
from simulator.weapons.missile import max_g_at_density, turn_bleed, zero_lift_drag_coefficient


class AtmosphereTest(unittest.TestCase):
    def test_sea_level(self):                                  # USSA 1976 Tablo 1
        temperature, pressure, density, sound = atmosphere.state(0.0)
        self.assertAlmostEqual(temperature, 288.15, places=2)
        self.assertAlmostEqual(pressure, 101325.0, delta=1.0)
        self.assertAlmostEqual(density, 1.2250, delta=1e-4)
        self.assertAlmostEqual(sound, 340.294, delta=0.01)

    def test_tropopause(self):                                 # 11 km jeopotansiyel = 11019 m geometrik
        z = atmosphere.R0_M * 11000.0 / (atmosphere.R0_M - 11000.0)
        temperature, pressure, density, _ = atmosphere.state(z)
        self.assertAlmostEqual(temperature, 216.65, places=2)
        self.assertAlmostEqual(pressure, 22632.06, delta=1.0)
        self.assertAlmostEqual(density, 0.36392, delta=1e-4)


class EarthTest(unittest.TestCase):
    def test_round_trip(self):
        for lat, lon, alt in ((59.0, 18.0, 10000.0), (-33.9, 151.2, 0.0), (0.0, 0.0, 25000.0)):
            back = earth.ecef_to_geodetic(earth.geodetic_to_ecef(lat, lon, alt))
            self.assertAlmostEqual(back[0], lat, places=8)
            self.assertAlmostEqual(back[1], lon, places=8)
            self.assertAlmostEqual(back[2], alt, delta=1e-3)

    def test_ned_axes_orthonormal(self):
        axes = earth.ned_axes(59.0, 18.0)
        self.assertTrue(np.allclose(axes @ axes.T, np.eye(3)))
        down = earth.ned_to_ecef([0, 0, 1], 59.0, 18.0)
        up_from_center = earth.geodetic_to_ecef(59.0, 18.0, 1000.0) - earth.geodetic_to_ecef(59.0, 18.0, 0.0)
        self.assertAlmostEqual(float(np.dot(down, up_from_center / 1000.0)), -1.0, places=9)


class DragTest(unittest.TestCase):
    def test_curve_continuous(self):                           # OPRF parçalı eğrisi sınırlarda sürekli
        for edge in (0.7, 1.2):
            below = zero_lift_drag_coefficient(edge - 1e-9, 0.3)
            above = zero_lift_drag_coefficient(edge + 1e-9, 0.3)
            self.assertAlmostEqual(below, above, delta=0.01)

    def test_bleed(self):
        self.assertEqual(turn_bleed(0.0, 5000.0), 0.0)
        self.assertGreater(turn_bleed(20.0, 0.0), turn_bleed(20.0, 10000.0))   # alçakta daha çok kayıp (OPRF tablosu)

    def test_max_g_at_density(self):
        rho_0 = atmosphere.state(0.0)[2]
        rho_10k = atmosphere.state(10000.0)[2]
        rho_50k = atmosphere.state(50000.0 * 0.3048)[2]
        self.assertAlmostEqual(max_g_at_density(rho_0, 30.0), 30.0, delta=0.1)
        self.assertAlmostEqual(max_g_at_density(rho_50k, 30.0), 30.0 * 0.5909, delta=0.2)
        self.assertGreater(max_g_at_density(rho_10k, 30.0), 19.0)
        self.assertLess(max_g_at_density(rho_10k, 30.0), 22.0)

    def test_profiles_and_oprf_fuze(self):
        c5 = load_missile("aim120c5")
        b = load_missile("aim120b_oprf")
        self.assertEqual(c5.designation, "AIM-120C")
        self.assertEqual(b.designation, "AIM-120B")
        self.assertEqual(c5.fuze_radius_m, 65.0)
        self.assertEqual(b.fuze_radius_m, 65.0)
        self.assertEqual(fuze.PASS_GATE_M, 250.0)

        class DummyMissile:
            time_s = 5.0
            profile = c5

        # 50 m en yakın geçiş → hit (< 65 m); 100 m geçiş → miss (< 250 m kapı)
        self.assertEqual(fuze.proximity_result(DummyMissile(), np.array([50.0, 10.0, 0.0]), np.array([50.0, -5.0, 0.0])), "hit")
        self.assertEqual(fuze.proximity_result(DummyMissile(), np.array([100.0, 10.0, 0.0]), np.array([100.0, -5.0, 0.0])), "miss")


class MissileLifecycleTest(unittest.TestCase):
    def setUp(self):
        self.simulation = Simulation(load_scenario())
        self.commands = self.simulation.read_flight_commands()

    def weapon(self, owner, slot):
        return self.simulation.read_state()["aircraft"][owner]["weapons"][slot]

    def events(self, owner):
        return self.simulation.read_state()["aircraft"][owner]["events"]

    def test_fire(self):
        blue = self.simulation.aircraft["blue"]
        ammo = blue.ammo
        self.simulation.step(self.commands, [dict(request_id=7, id="blue", target_id="red"),
                                             dict(request_id=8, id="blue", target_id="blue")])
        self.assertEqual(blue.ammo, ammo - 1)
        state = self.weapon("blue", 0)
        self.assertEqual((state["state"], state["target_id"], state["request_id"]), ("in_flight", "red", 7))
        self.assertIsNotNone(state["kinematics"])
        types = [(e["type"], e.get("request_id")) for e in self.events("blue")]
        self.assertIn(("launch_accepted", 7), types)
        self.assertIn(("launch_rejected", 8), types)
        self.assertIn("missile_launch_warning", [e["type"] for e in self.events("red")])
        self.assertEqual(len(self.simulation.read_state()["aircraft"]["red"]["warnings"]), 1)

    def test_burn_and_end(self):
        profile = load_missile()
        self.simulation.fire("blue", "red")
        missile = self.simulation.aircraft["blue"].missiles[0]
        start_speed = np.linalg.norm(missile.velocity)
        while missile.time_s < profile.burn_s + 0.1:
            self.simulation.step(self.commands)
        self.assertGreater(np.linalg.norm(missile.velocity), start_speed + 300.0)   # yanmada hızlanır
        self.assertAlmostEqual(missile.mass_kg, profile.mass_launch_kg - profile.propellant_kg, delta=0.5)
        self.assertGreaterEqual(missile.mass_kg, profile.mass_launch_kg - profile.propellant_kg)
        while missile.state == "in_flight" and not self.simulation.finished():
            self.simulation.step(self.commands)
        self.assertEqual((missile.state, missile.outcome), ("ended", "lost"))     # güdümsüz: isabet yok
        self.assertEqual(self.weapon("blue", 0)["outcome"], "lost")

    def test_dead_aircraft_behavior(self):
        sim = self.simulation
        red = sim.aircraft["red"]
        red.health = 0
        self.assertTrue(sim.finished())                                          # havada füze yok, tek takım kaldı

        # Ölü uçak ateş edemez, ölü hedefe ateş edilemez
        self.assertFalse(sim.fire("red", "blue", request_id=1))
        self.assertFalse(sim.fire("blue", "red", request_id=2))
        self.assertEqual(sim.events["red"][-1]["reason"], "shooter_dead")
        self.assertEqual(sim.events["blue"][-1]["reason"], "target_dead")

        # Ölü uçağın havada füzesi varsa sim bitmez, saat ilerler, ölü uçak hareket etmez
        red.health = 1
        self.assertTrue(sim.fire("red", "blue"))
        red.health = 0
        self.assertFalse(sim.finished())
        pos_before = red.position_ecef().copy()
        t_before = sim.time_s
        sim.step(self.commands)
        self.assertGreater(sim.time_s, t_before)
        self.assertTrue(np.allclose(red.position_ecef(), pos_before))
        self.assertEqual(sim.packet("red")["rwr"], [])
        self.assertEqual(sim.packet("red")["warnings"], [])


if __name__ == "__main__":
    unittest.main()
