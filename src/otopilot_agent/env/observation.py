"""Ajanın gözlemi: mavinin Picture'ından üretilen sabit boylu sayı vektörü.

Vektörün düzeni (her parça aşağıda kendi fonksiyonunda):
  kendim             3 sayı   irtifa, Mach, gaz
  düşman uçak        9 sayı   var mı, menzil, ATA sin/cos, irtifa farkı, hız yönü sin/cos, tırmanma, hız
  düşman füzeleri   10 sayı × yuva sayısı   uçaktakilerin aynısı + uçuş süresi
  son eylem          eylem sayısı kadar 0/1 (one-hot)

Açılar sin/cos olarak verilir: 179° ile −179° birbirine yakın görünür, ±180 sıçraması olmaz.
Ölçekler normalizasyon ayarıdır, veri değil: değerleri kabaca −1..1 aralığına getirir.
Füzenin kilit (pitbull) bilgisi bilerek yok."""
import math

import numpy as np

from otopilot_agent.bridge import geometry

ALTITUDE_SCALE_FT = 40000.0
ALTITUDE_DIFFERENCE_SCALE_FT = 10000.0
MACH_SCALE = 2.0
RANGE_SCALE_NM = 50.0
AIRCRAFT_SPEED_SCALE_KT = 1000.0
MISSILE_SPEED_SCALE_KT = 2500.0
FLIGHT_TIME_SCALE_S = 100.0

OWN_SIZE = 3
OBJECT_SIZE = 9
MISSILE_SIZE = OBJECT_SIZE + 1


def observation_size(missile_slot_count, action_count):
    size = OWN_SIZE + OBJECT_SIZE + MISSILE_SIZE * missile_slot_count + action_count
    return size


def build_observation(picture, last_action, action_count):
    """last_action: bölümün ilk gözleminde None (henüz eylem seçilmedi)."""
    values = (own_features(picture)
              + enemy_aircraft_features(picture)
              + enemy_missile_features(picture)
              + last_action_features(last_action, action_count))
    observation = np.array(values, dtype=np.float32)
    return observation


def own_features(picture):
    own = picture.own
    features = [own.altitude_ft / ALTITUDE_SCALE_FT,
                own.mach / MACH_SCALE,
                picture.applied_command["throttle"]]           # zaten 0..1
    return features


def enemy_aircraft_features(picture):
    features = [0.0] * OBJECT_SIZE                             # düşman görünmüyorsa hepsi 0 ("var mı" da 0)
    if (picture.has_enemy):
        features = object_features(picture.own, picture.enemy, AIRCRAFT_SPEED_SCALE_KT)
    return features


def enemy_missile_features(picture):
    """Her yuva için 10 sayı; yuva sırası sabit (k'ıncı görülen füze). Atılmamış ya da bitmiş füzenin yuvası hep 0."""
    features = []
    for missile in picture.enemy_missiles:
        slot_features = [0.0] * MISSILE_SIZE
        if (missile.state == "in_flight"):
            slot_features = (object_features(picture.own, missile.kinematics, MISSILE_SPEED_SCALE_KT)
                             + [missile.flight_time_s / FLIGHT_TIME_SCALE_S])
        features += slot_features
    return features


def last_action_features(last_action, action_count):
    features = [0.0] * action_count
    if (last_action is not None):
        features[last_action] = 1.0
    return features


def object_features(own, other, speed_scale_kt):
    """Bana göre başka bir cisim (uçak ya da füze): nerede ve nereye gidiyor."""
    ata_rad = math.radians(geometry.ata_deg(own, other))                     # nerede: 0 burnumda, + sağımda
    velocity_off_my_nose_rad = math.radians(velocity_off_nose_deg(own, other))   # nereye: 0 benimle aynı yöne, 180 bana karşı
    features = [1.0,                                                         # var mı
                geometry.range_3d_nm(own, other) / RANGE_SCALE_NM,
                math.sin(ata_rad), math.cos(ata_rad),
                (other.altitude_ft - own.altitude_ft) / ALTITUDE_DIFFERENCE_SCALE_FT,   # + benden yüksekte
                math.sin(velocity_off_my_nose_rad), math.cos(velocity_off_my_nose_rad),
                climb_sine(other),
                speed_kt(other) / speed_scale_kt]
    return features


def velocity_off_nose_deg(own, other):
    """Diğerinin hız vektörünün yatay yönü, benim burnuma göre (±180)."""
    north_kt, east_kt, _ = other.velocity_ned_kt
    velocity_heading_deg = math.degrees(math.atan2(east_kt, north_kt))       # kuzeyden saat yönünde
    off_nose_deg = geometry.wrap_180(velocity_heading_deg - own.heading_deg)
    return off_nose_deg


def climb_sine(kinematics):
    """Uçuş yolu açısının sinüsü: + tırmanıyor, − alçalıyor; duruyorsa 0."""
    sine = 0.0
    if (speed_kt(kinematics) > 0.0):
        sine = -kinematics.velocity_ned_kt[2] / speed_kt(kinematics)         # NED'de aşağı +: işaret çevrilir
    return sine


def speed_kt(kinematics):
    north_kt, east_kt, down_kt = kinematics.velocity_ned_kt
    speed = math.sqrt(north_kt ** 2 + east_kt ** 2 + down_kt ** 2)
    return speed
