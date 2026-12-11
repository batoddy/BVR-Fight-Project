"""Füze: 3-DOF nokta kütle (ECEF), itki, sürükleme, dönüş kaybı, yerçekimi; atış ve uçuş sonu.

Hedef bilgisi (seeker), güdüm (guidance) ve isabet (fuze) ayrı modüllerdedir.
Her fizik adımında: hedef bilgisi → güdüm ivmesi (G sınırlı) → kuvvetler → hareket → isabet / bitiş.
Varsayım: ECEF'te yalnız yerçekimi; Dünya dönüşünün Coriolis/merkezkaç etkisi ihmal (≤0.2 m/s²). Hava Dünya'ya göre durgun.
"""
import math


from simulator.physics import atmosphere, earth
from simulator.weapons import fuze, guidance
from simulator.weapons.seeker import Seeker
from simulator.vec3 import add3, divide3, dot3, norm3, scale3, subtract3

G0 = 9.80665
METERS_PER_FOOT = 0.3048
SLUG_FT3_TO_KG_M3 = 515.3788184
RHO_SEA_LEVEL = 0.0023769 * SLUG_FT3_TO_KG_M3    # kg/m³, OPRF maxG() 0 ft yoğunluğu (1.2250)
RHO_50KFT = 0.00036159 * SLUG_FT3_TO_KG_M3       # kg/m³, OPRF maxG() 50000 ft yoğunluğu (0.18636)
MAX_G_50KFT_RATIO = 0.5909                       # OPRF maxG(): 50000 ft'te deniz seviyesi G'nin oranı (13/22)
BLEED_ALT_FT = 32800.0                           # OPRF energyBleed tablosunun üst irtifası
BLEED_SEA_LEVEL = 750.0 / 7.0 - 950.0 / 22.0     # m/s², 25 g'de ek hız kaybı, deniz seviyesi (OPRF bleed0at25g − bleed0at0g)
BLEED_HIGH = 240.0 / 3.5 - 330.0 / 15.0          # m/s², aynı, 32800 ft (OPRF bleed32800at25g − bleed32800at0g)
ZERO = (0.0, 0.0, 0.0)
BLEED_G = 25.0                               # OPRF tablosunun g noktası


def zero_lift_drag_coefficient(mach, base):
    """OPRF missile-code.nas drag(): ses altı / ses civarı / ses üstü parçalı Cd0(M) × 5 × drag-coeff."""
    if mach < 0.7:
        shape = 0.0125 * mach + 0.20
    elif mach < 1.2:
        shape = 0.3742 * mach ** 2 - 0.252 * mach + 0.0021 + 0.2
    else:
        shape = 0.2965 * mach ** -1.1506 + 0.2
    return shape * 5.0 * base


def max_g_at_density(density_kg_m3, max_g_sealevel):
    """OPRF missile-code.nas maxG(rho, max_g_sealevel): hava yoğunluğuna göre azami G sınırı."""
    ratio = (density_kg_m3 - RHO_SEA_LEVEL) / (RHO_50KFT - RHO_SEA_LEVEL)
    g_limit = max_g_sealevel + ratio * (max_g_sealevel * MAX_G_50KFT_RATIO - max_g_sealevel)
    return min(max(g_limit, 0.25), 100.0)


def turn_bleed(g_lateral, alt_m):
    """Dönüşün ek hız kaybı (m/s², pozitif): OPRF energyBleed() tablosu, g ve irtifada doğrusal (irtifada dış değer)."""
    alt_ft = alt_m / METERS_PER_FOOT
    at_25g = BLEED_SEA_LEVEL + alt_ft / BLEED_ALT_FT * (BLEED_HIGH - BLEED_SEA_LEVEL)
    return max(g_lateral / BLEED_G * at_25g, 0.0)


class Missile:
    def __init__(self, profile, slot):
        self.profile = profile
        self.slot = slot
        self.state = "ready"            # ready / in_flight / ended
        self.outcome = None             # hit / lost
        self.target_key = None
        self.request_id = None          # C++ atış emrinin numarası (protokol v2)
        self.seeker = Seeker(profile)
        self.time_s = 0.0               # uçuş süresi
        self.position = ZERO            # ECEF, m (3'lü tuple, simulator/vec3.py)
        self.velocity = ZERO            # ECEF, m/s
        self.mass_kg = profile.mass_launch_kg
        self.dry_mass_kg = profile.mass_launch_kg - profile.propellant_kg
        self.lateral_g = 0.0            # son adımdaki güdüm yükü (kayıt için)
        self.target_relative = None     # hedef − füze (ECEF, m), son adım; tapa için
        self._air_cache = None          # (konum dizisi, irtifa, atmosfer durumu): aynı konum için yeniden hesaplanmaz
        self.area_m2 = math.pi * profile.diameter_m ** 2 / 4.0
        impulse = profile.thrust_n * profile.burn_s + profile.sustain_thrust_n * profile.sustain_s
        self.burn_rate_per_impulse = profile.propellant_kg / impulse   # kg/(N·s): itici, verilen itkiyle orantılı tükenir

    # =========================================================================
    # ATIŞ VE ADIM
    # =========================================================================

    def launch(self, launcher_model, target_key):
        """Atan uçağın konumu ve hızıyla başlat."""
        self.position = tuple(earth.geodetic_to_ecef(launcher_model.lat_deg, launcher_model.lon_deg,
                                                     launcher_model.alt_m).tolist())
        self.velocity = tuple(earth.ned_to_ecef(launcher_model.velocity_ned_mps, launcher_model.lat_deg,
                                                launcher_model.lon_deg).tolist())
        self.target_key = target_key
        self.state = "in_flight"

    def step(self, dt, launcher, target):
        """Bir fizik adımı. launcher/target: aircraft.Aircraft."""
        alt, air = self._air_at_position()
        _, _, density, sound_mps = air
        speed = norm3(self.velocity)
        v_hat = divide3(self.velocity, speed) if (speed > 1e-6) else ZERO
        mach = speed / sound_mps

        command = ZERO
        estimate = self.seeker.update(self, launcher, target)
        if estimate is not None and mach >= self.profile.min_guide_mach and speed > 1e-6:
            command = guidance.acceleration_command(self, estimate)
        command = subtract3(command, scale3(v_hat, dot3(command, v_hat)))   # yalnız yön değiştiren bileşen
        limit = max_g_at_density(density, self.profile.max_g) * G0
        cmd_norm = norm3(command)
        if cmd_norm > limit:
            command = scale3(command, limit / cmd_norm)
        self.lateral_g = norm3(command) / G0

        thrust = self.thrust_n()
        cd = zero_lift_drag_coefficient(mach, self.profile.drag_coeff_base)
        if thrust > 0.0:
            cd *= self.profile.plume_drag_factor
        drag = 0.5 * density * speed ** 2 * self.area_m2 * cd
        along = (thrust - drag) / self.mass_kg - turn_bleed(self.lateral_g, alt)
        acceleration = add3(add3(scale3(v_hat, along), command), earth.gravity_ecef(self.position))

        self.velocity = add3(self.velocity, scale3(acceleration, dt))        # yarı örtük Euler
        self.position = add3(self.position, scale3(self.velocity, dt))
        self.mass_kg = max(self.mass_kg - thrust * dt * self.burn_rate_per_impulse, self.dry_mass_kg)
        self.time_s += dt
        alt_after, air_after = self._air_at_position()
        mach_after = norm3(self.velocity) / air_after[3]
        self._check_end(target, mach_after, alt_after)

    def _air_at_position(self):
        """Füzenin şu anki konumunda (irtifa m, atmosfer durumu). Bir adımın sonunda hesaplanan, sonraki adımın başında
        aynı konum için yeniden kullanılır (konum arada değişmez; her adım yeni tuple atandığı için kimlik karşılaştırılır)."""
        if ((self._air_cache is None) or (self._air_cache[0] is not self.position)):
            _, _, alt = earth.ecef_to_geodetic(self.position)
            self._air_cache = (self.position, alt, atmosphere.state(alt))
        result = (self._air_cache[1], self._air_cache[2])
        return result

    def thrust_n(self):
        p = self.profile
        if self.time_s < p.burn_s:
            return p.thrust_n
        if self.time_s < p.burn_s + p.sustain_s:
            return p.sustain_thrust_n
        return 0.0

    def _check_end(self, target, mach, alt):
        previous = self.target_relative
        self.target_relative = subtract3(tuple(target.position_ecef().tolist()), self.position)
        if target.is_alive:
            result = fuze.proximity_result(self, self.target_relative, previous)
            if result == "hit":
                self.state, self.outcome = "ended", "hit"
                target.health = max(0, target.health - 1)
                return
            if result == "miss":
                self.state, self.outcome = "ended", "lost"                    # yanından geçti, yarıçap dışında (OPRF "missed")
                return
        burned_out = self.time_s >= self.profile.burn_s + self.profile.sustain_s
        if (self.time_s >= self.profile.self_destruct_s or alt <= 0.0
                or (burned_out and mach < self.profile.min_guide_mach)):
            if (target.is_alive and self.time_s > self.profile.arming_s
                    and norm3(self.target_relative) < self.profile.fuze_radius_m):
                self.state, self.outcome = "ended", "hit"
                target.health = max(0, target.health - 1)
                return
            self.state, self.outcome = "ended", "lost"

    # =========================================================================
    # ÖLÇÜM
    # =========================================================================

    def kinematics(self):
        """C++'a giden alanlar (uçaktakiyle aynı adlar); roll yok."""
        lat, lon, alt = earth.ecef_to_geodetic(self.position)
        north, east, down = earth.ecef_to_ned(self.velocity, lat, lon)
        speed = norm3(self.velocity)
        return dict(lat_deg=lat, lon_deg=lon, alt_m=alt,
                    yaw_deg=math.degrees(math.atan2(east, north)) % 360.0,
                    pitch_deg=math.degrees(math.atan2(-down, math.hypot(north, east))), roll_deg=0.0,
                    tas_mps=speed, mach=speed / atmosphere.state(alt)[3],
                    velocity_ned_mps=[float(north), float(east), float(down)])
