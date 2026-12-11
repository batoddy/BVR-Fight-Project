"""Radar: bir uçak diğerini görüyor mu? Kurallar ve kaynaklar: data/aircraft/f16.yaml, protokol §v2.1.

Görme koşulları (hepsi):
  1. menzil ≤ ref_range · (σ_hedef / ref_rcs)^(1/4)            (OPRF apg-68.nas)
  2. hedef burna göre azimut ve yükseliş ±field_of_regard içinde (anten yatışta dengeli kabul)
  3. notch değil: hedef benden alçaktaysa (aşağı bakış, düz yer) |v_hedef · LOS| ≥ notch_speed  (OPRF checkClutter)
Arazi, tarama süresi, RCS'in açıya bağlılığı yok (sadeleştirme).
"""
import math

import numpy as np

from simulator.physics import earth
from simulator.vec3 import norm3

NM_TO_M = 1852.0
KT_TO_MPS = 1852.0 / 3600.0


class Radar:
    def __init__(self, settings):
        self.ref_range_m = settings["ref_range_nm"] * NM_TO_M
        self.ref_rcs_m2 = settings["ref_rcs_m2"]
        self.max_az_deg = settings["field_of_regard_az_deg"]
        self.max_el_deg = settings["field_of_regard_el_deg"]
        self.notch_speed_mps = settings["notch_speed_kt"] * KT_TO_MPS
        self.realistic = True          # False (world.sensors kapalı): yalnız görüş alanı açısı; menzil ve notch yok
        self._sees_cache = {}          # hedef anahtarı → (durum, sonuç): aynı fizik adımında aynı soru yeniden hesaplanmaz

    def detection_range_m(self, rcs_m2):
        return self.ref_range_m * (rcs_m2 / self.ref_rcs_m2) ** 0.25

    def sees(self, own, target):
        """own, target: aircraft.Aircraft. Gerçek konumlardan karar verir; ölçüm gürültüsü yok.
        İki uçak da bu arada ilerlemediyse (state_version) ve sağlıkları aynıysa sonuç aynıdır: saklanan döner.
        Havadaki her füze her fizik adımında atanın radarına sorar; tick sonu taraması ve RWR da aynı soruyu sorar."""
        situation = (own.state_version, target.state_version, own.health, target.health, self.realistic)
        cached = self._sees_cache.get(target.key)
        if ((cached is None) or (cached[0] != situation)):
            cached = (situation, self._compute_sees(own, target))
            self._sees_cache[target.key] = cached
        result = cached[1]
        return result

    def _compute_sees(self, own, target):
        """sees'in hesabı (saklamasız)."""
        if not own.is_alive or not target.is_alive:
            return False
        los_ecef = target.position_ecef() - own.position_ecef()
        distance = norm3(los_ecef)
        if distance < 1e-6:
            return False
        los_ned = earth.ecef_to_ned(los_ecef, own.model.lat_deg, own.model.lon_deg)
        azimuth, elevation = self.angles_deg(own, los_ned)
        if abs(azimuth) > self.max_az_deg or abs(elevation) > self.max_el_deg:
            return False
        if not self.realistic:
            return True
        if distance > self.detection_range_m(target.rcs_m2):
            return False
        return not self.in_notch(own, target, los_ecef / distance)

    @staticmethod
    def angles_deg(own, los_ned):
        """Görüş hattının roll-stabilize burun eksenine göre azimut (+ sağ) ve yükseliş (+ yukarı) açısı, derece."""
        north, east, down = los_ned
        yaw, pitch = math.radians(own.model.yaw_deg), math.radians(own.model.pitch_deg)
        cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
        x1 = cy * north + sy * east
        y1 = -sy * north + cy * east
        x_ant = cp * x1 - sp * down
        y_ant = y1
        z_ant = sp * x1 + cp * down
        azimuth = math.degrees(math.atan2(y_ant, x_ant))
        elevation = math.degrees(math.atan2(-z_ant, math.hypot(x_ant, y_ant)))
        return azimuth, elevation

    def in_notch(self, own, target, los_unit_ecef):
        """OPRF checkClutter: arkada yer varsa (hedef alçakta) ve hedefin görüş hattı boyunca hızı eşikten küçükse."""
        if target.model.alt_m >= own.model.alt_m:
            return False                                                       # yukarı bakış: arka plan gökyüzü
        radial = float(np.dot(target.velocity_ecef(), los_unit_ecef))          # yere göre, ECEF (tek çerçeve)
        return abs(radial) < self.notch_speed_mps
