"""C++ calculations/geometry.cpp'nin birebir karşılığı. Saf fonksiyonlar; birimler C++ ile aynı: NM, kt, ft, derece.
Düz dünya yaklaşımı (geometry.cpp): 90 km'de ~300 m hata; WEZ gibi km'lik sınırlar için yeterli.
  ATA = bearing − own heading:                0 tam önümde, + sağımda, − solumda, ±180 arkamda
  TA  = bearing(other → own) − other heading: 0 hot (burnu bana dönük), ±90 beam, 180 cold; + ben onun sağındayım
"""
import math
from dataclasses import dataclass

METERS_PER_NM = 1852.0                          # common/units.hpp
METERS_PER_FOOT = 0.3048
SECONDS_PER_HOUR = 3600.0
EARTH_RADIUS_NM = 6371000.0 / METERS_PER_NM     # geometry.cpp: ortalama Dünya yarıçapı
SAME_POINT_NM = 1.0 / METERS_PER_NM             # 1 m'den yakınsa aynı nokta: yön tanımsız
MIN_GUIDANCE_SPEED_KT = 1e-9                    # flank: yönü tanımsız sayılan sıfıra yakın hız


def wrap_180(angle_deg):
    """(-180, 180]: 270 → -90, -200 → 160 (common/angles.hpp)."""
    wrapped_deg = math.fmod(angle_deg, 360.0)   # C++ fmod ile aynı işaret
    if (wrapped_deg > 180.0):
        wrapped_deg -= 360.0
    if (wrapped_deg <= -180.0):
        wrapped_deg += 360.0
    return wrapped_deg


def wrap_360(angle_deg):
    """[0, 360): -90 → 270 (common/angles.hpp). Yalnız sim'e yön gönderirken."""
    wrapped_deg = math.fmod(angle_deg, 360.0)
    if (wrapped_deg < 0.0):
        wrapped_deg += 360.0
    return wrapped_deg


@dataclass
class Kinematics:
    """C++ model/kinematics.hpp: uçak da füze de olabilir."""
    lat_deg: float
    lon_deg: float
    altitude_ft: float
    heading_deg: float                # ±180, 0 kuzey, + doğu
    pitch_deg: float
    roll_deg: float                   # yatış: + sağa; füzede 0
    tas_kt: float
    mach: float
    velocity_ned_kt: tuple            # (kuzey, doğu, aşağı)

    @classmethod
    def from_packet(cls, packet_kinematics):
        """Protokol v2 KIN (SI) → C++ birimleri; state_reader.cpp read_kinematics ile aynı dönüşüm."""
        meters_per_second_to_kt = SECONDS_PER_HOUR / METERS_PER_NM
        north_mps, east_mps, down_mps = packet_kinematics["velocity_ned_mps"]
        kinematics = cls(lat_deg=packet_kinematics["lat_deg"], lon_deg=packet_kinematics["lon_deg"],
                         altitude_ft=packet_kinematics["alt_m"] / METERS_PER_FOOT,
                         heading_deg=wrap_180(packet_kinematics["yaw_deg"]),      # 0..360 → ±180
                         pitch_deg=packet_kinematics["pitch_deg"],
                         roll_deg=packet_kinematics["roll_deg"],
                         tas_kt=packet_kinematics["tas_mps"] * meters_per_second_to_kt,
                         mach=packet_kinematics["mach"],
                         velocity_ned_kt=(north_mps * meters_per_second_to_kt, east_mps * meters_per_second_to_kt,
                                          down_mps * meters_per_second_to_kt))
        return kinematics


def los_nm(own, other):
    """own'dan other'a vektör, NM (kuzey, doğu, aşağı). Doğu: boylam farkı × cos(ortalama enlem); aşağı: other alçaksa +."""
    mean_lat_rad = math.radians((own.lat_deg + other.lat_deg) / 2.0)
    north_nm = math.radians(other.lat_deg - own.lat_deg) * EARTH_RADIUS_NM
    east_nm = math.radians(other.lon_deg - own.lon_deg) * EARTH_RADIUS_NM * math.cos(mean_lat_rad)
    down_nm = (own.altitude_ft - other.altitude_ft) * METERS_PER_FOOT / METERS_PER_NM
    return (north_nm, east_nm, down_nm)


def los_unit(own, other):
    """LOS yönü, birimsiz; aynı noktadalarsa sıfır vektör."""
    north_nm, east_nm, down_nm = los_nm(own, other)
    length_nm = math.sqrt(north_nm ** 2 + east_nm ** 2 + down_nm ** 2)
    unit = (0.0, 0.0, 0.0)
    if (length_nm >= SAME_POINT_NM):
        unit = (north_nm / length_nm, east_nm / length_nm, down_nm / length_nm)
    return unit


def range_2d_nm(own, other):
    north_nm, east_nm, _ = los_nm(own, other)
    horizontal_range_nm = math.sqrt(north_nm ** 2 + east_nm ** 2)   # irtifa farkı yok sayılır
    return horizontal_range_nm


def range_3d_nm(own, other):
    north_nm, east_nm, down_nm = los_nm(own, other)
    slant_range_nm = math.sqrt(north_nm ** 2 + east_nm ** 2 + down_nm ** 2)
    return slant_range_nm


def bearing_deg(own, other):
    north_nm, east_nm, _ = los_nm(own, other)
    bearing_to_other_deg = math.degrees(math.atan2(east_nm, north_nm))   # kuzeyden saat yönünde: 0 kuzey, +90 doğu
    return bearing_to_other_deg


def ata_deg(own, other):
    other_angle_off_my_nose_deg = wrap_180(bearing_deg(own, other) - own.heading_deg)
    return other_angle_off_my_nose_deg


def ta_deg(own, other):
    my_angle_off_other_nose_deg = wrap_180(bearing_deg(other, own) - other.heading_deg)   # other'ın gözünden ATA
    return my_angle_off_other_nose_deg


def closure_kt(own, other):
    """Aradaki mesafenin azalma hızı; + yaklaşıyoruz (ikimizin hareketi)."""
    unit = los_unit(own, other)
    closure_between_us_kt = dot(own.velocity_ned_kt, unit) - dot(other.velocity_ned_kt, unit)
    return closure_between_us_kt


def other_closure_kt(own, other):
    """Yalnız other'ın bana doğru hızı; + bana geliyor."""
    other_speed_toward_me_kt = -dot(other.velocity_ned_kt, los_unit(own, other))
    return other_speed_toward_me_kt


def los_rate_deg_s(own, other):
    """Bearing'in yatay değişim hızı; + saat yönünde; aynı noktada 0. LOS hızı = dik bağıl hız / menzil."""
    range_nm = range_2d_nm(own, other)
    rate_deg_s = 0.0
    if (range_nm >= SAME_POINT_NM):
        north_nm, east_nm, _ = los_nm(own, other)
        relative_north_kt = other.velocity_ned_kt[0] - own.velocity_ned_kt[0]
        relative_east_kt = other.velocity_ned_kt[1] - own.velocity_ned_kt[1]
        perpendicular_kt = (north_nm * relative_east_kt - east_nm * relative_north_kt) / range_nm
        rate_deg_s = math.degrees(perpendicular_kt / range_nm / SECONDS_PER_HOUR)
    return rate_deg_s


def flank_heading_deg(own, picture, target_ta_deg, range_nm, response_s):
    """Düşmanın verilen yan açısındaki (TA) noktaya, range_nm mesafede, response_s içinde varacak yön.
    Hedef nokta = düşman + range_nm × (düşman yönü + hedef TA); istenen hız = düşman hızı + konum hatası / tepki süresi."""
    if (not math.isfinite(response_s) or response_s <= 0.0):
        raise ValueError("Flank tepki süresi pozitif ve sonlu olmalı.")
    enemy_heading_deg = wrap_180(picture.bearing_deg + 180.0 - picture.ta_deg)
    target_bearing_rad = math.radians(enemy_heading_deg + target_ta_deg)
    target_north_nm = picture.los_nm[0] + range_nm * math.cos(target_bearing_rad)
    target_east_nm = picture.los_nm[1] + range_nm * math.sin(target_bearing_rad)
    desired_north_kt = picture.enemy_velocity_ned_kt[0] + target_north_nm / response_s * SECONDS_PER_HOUR
    desired_east_kt = picture.enemy_velocity_ned_kt[1] + target_east_nm / response_s * SECONDS_PER_HOUR
    heading_deg = own.heading_deg
    if (abs(desired_north_kt) >= MIN_GUIDANCE_SPEED_KT or abs(desired_east_kt) >= MIN_GUIDANCE_SPEED_KT):
        heading_deg = math.degrees(math.atan2(desired_east_kt, desired_north_kt))
    return heading_deg


def time_to_impact_s(own, other):
    """other'ın bana varmasına kalan süre, s: menzil / kapanma hızı. Yaklaşmıyorsa sonsuz."""
    closure = closure_kt(own, other)
    remaining_s = math.inf
    if (closure > 0.0):
        remaining_s = range_3d_nm(own, other) / closure * SECONDS_PER_HOUR
    return remaining_s


def speed_kt(kinematics):
    """Hız vektörünün büyüklüğü (3B), kt."""
    north_kt, east_kt, down_kt = kinematics.velocity_ned_kt
    speed = math.sqrt(north_kt ** 2 + east_kt ** 2 + down_kt ** 2)
    return speed


def dot(first, second):
    product = first[0] * second[0] + first[1] * second[1] + first[2] * second[2]
    return product
