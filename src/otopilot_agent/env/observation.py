"""Ajanın gözlemi: mavinin Picture'ından üretilen sabit boylu sayı vektörü. Ağın gördüğü tek şey budur.

Vektörün düzeni (her parça aşağıda kendi fonksiyonunda):
  kendim            10 sayı   irtifa, Mach, gaz, g, yatış sin/cos, tırmanma, dönüş hızı, ileri ivme, manevra yerine oturdu mu
  düşman uçak       12 sayı   cisim özellikleri (9) + TA sin/cos + radar payı
  düşman füzeleri   17 sayı × yuva sayısı   cisim özellikleri (9) + uçuş süresi, pitbull, kapanma, çarpmaya kalan süre,
                                            füzenin burnunun bana açısı sin/cos, ivme + beni ıskaladı mı
  kendi füzelerim   10 sayı × yuva sayısı   hazır, havada, vurdu, ıska + uçuş süresi, güdümlü, pitbull,
                                            hedefe menzil, hedefe kapanma, hedefe kalan süre
  son eylem         manevra sayısı kadar 0/1 (one-hot) + son ateş kararı (0/1)
  L0'da: 10 + 12 + 17 × 6 + 10 × 6 + 19 + 1 = 204 sayı

Açılar sin/cos olarak verilir: 179° ile −179° birbirine yakın görünür, ±180 sıçraması olmaz.
Ölçekler normalizasyon ayarıdır, veri değil: değerleri kabaca −1..1 aralığına getirir."""
import math

import numpy as np

from otopilot_agent.bridge import geometry

ALTITUDE_SCALE_FT = 40000.0
ALTITUDE_DIFFERENCE_SCALE_FT = 10000.0
MACH_SCALE = 2.0
RANGE_SCALE_NM = 100.0
AIRCRAFT_SPEED_SCALE_KT = 1000.0
MISSILE_SPEED_SCALE_KT = 2500.0
FLIGHT_TIME_SCALE_S = 200.0
TURN_RATE_SCALE_DPS = 20.0
CLOSURE_SCALE_KT = 2500.0
TIME_TO_GO_SCALE_S = 60.0
TIME_TO_GO_CAP_S = 120.0                 # füze yaklaşmıyorsa (kapanma ≤ 0) çarpmaya kalan süre bu değerde tutulur
MISSILE_ACCELERATION_SCALE_KT_S = 100.0

OWN_SIZE = 10
OBJECT_SIZE = 9
ENEMY_AIRCRAFT_SIZE = OBJECT_SIZE + 3
MISSILE_SIZE = OBJECT_SIZE + 8
OWN_MISSILE_STATUS_SIZE = 4
OWN_MISSILE_FLIGHT_SIZE = 6
OWN_MISSILE_SIZE = OWN_MISSILE_STATUS_SIZE + OWN_MISSILE_FLIGHT_SIZE
GUIDED_MODES = ("datalink", "seeker")    # füze hedefin güncel konumunu alıyor; inertial ise son bilinen konuma gidiyor


# Gözlem vektörünün boyu. Ortam bunu observation_space'e yazar; kütüphane ağın giriş katmanını bu boyla kurar.
# Son eylem bloğu: manevra one-hot'u + 1 (son ateş kararı).
def observation_size(missile_slot_count, action_count):
    size = (OWN_SIZE + ENEMY_AIRCRAFT_SIZE + (MISSILE_SIZE + OWN_MISSILE_SIZE) * missile_slot_count
            + action_count + 1)
    return size


# Gözlemin tamamı: parçalar yukarıdaki düzende uç uca eklenir, float32 dizisine çevrilir.
# Ortam bunu reset() ve step()'in dönüşünde ajana verir.
# last_action: bölümün ilk gözleminde None (henüz eylem seçilmedi). last_fire: son adımda ateş kararı verildi mi.
# is_maneuver_satisfied: seçili manevra yerine oturdu mu (AgentPilot.is_maneuver_satisfied); ilk gözlemde False.
def build_observation(picture, last_action, last_fire, action_count, is_maneuver_satisfied):
    values = (own_features(picture, is_maneuver_satisfied)
              + enemy_aircraft_features(picture)
              + enemy_missile_features(picture)
              + own_missile_features(picture)
              + last_action_features(last_action, last_fire, action_count))
    observation = np.array(values, dtype=np.float32)
    return observation


# Kendim (10):
#   irtifa, Mach, sim'in son uyguladığı gaz (0..1)
#   g / profilin yapısal sınırı, yatış sin/cos (+ sağa yatık), tırmanma (uçuş yolu açısının sinüsü)
#   dönüş hızı (+ sağa), ileri ivme (g; + hızlanıyor), manevra yerine oturdu mu (0/1)
def own_features(picture, is_maneuver_satisfied):
    own = picture.own
    roll_rad = math.radians(own.roll_deg)
    features = [own.altitude_ft / ALTITUDE_SCALE_FT,
                own.mach / MACH_SCALE,
                picture.applied_command["throttle"],
                picture.load_factor_g / picture.profile.max_g,
                math.sin(roll_rad), math.cos(roll_rad),
                climb_sine(own),
                picture.turn_rate_dps / TURN_RATE_SCALE_DPS,
                picture.longitudinal_accel_g,
                float(is_maneuver_satisfied)]
    return features


# Düşman uçak (12): cisim özellikleri (9) + TA sin/cos + radar payı.
#   TA: düşmanın burnuna göre benim açım (0 burnu bende, + onun sağındayım).
#   Radar payı = (gimbal − |TA|) / gimbal: 1 burnu tam bende, 0 radar sınırında, − beni radarında tutamıyor
#   (füzesini datalink'le güdemez). Düşman görünmüyorsa hepsi 0; "var mı" da 0 olduğu için ağ bunu ayırt eder.
def enemy_aircraft_features(picture):
    features = [0.0] * ENEMY_AIRCRAFT_SIZE
    if (picture.has_enemy):
        ta_rad = math.radians(picture.ta_deg)
        gimbal_deg = picture.enemy_profile.radar_gimbal_deg
        radar_margin = (gimbal_deg - abs(picture.ta_deg)) / gimbal_deg
        features = (object_features(picture.own, picture.enemy, AIRCRAFT_SPEED_SCALE_KT)
                    + [math.sin(ta_rad), math.cos(ta_rad), radar_margin])
    return features


# Düşman füzeleri (yuva başına 17): cisim özellikleri (9) + füzeye özgü 7 sayı + beni ıskaladı mı (0/1).
# Yuva sırası sabittir: yuva k = bana atılan k'ıncı füze. Atılmamış ya da bitmiş füzenin ilk 16 sayısı 0;
# bitmiş füze ıskaladıysa son sayı 1 kalır (sim'in kararı: yanımdan geçti, kendini imha etti, hızı düştü...).
def enemy_missile_features(picture):
    features = []
    for missile in picture.enemy_missiles:
        flight_features = [0.0] * (MISSILE_SIZE - 1)
        if (missile.state == "in_flight"):
            flight_features = (object_features(picture.own, missile.kinematics, MISSILE_SPEED_SCALE_KT)
                               + missile_threat_features(picture.own, missile))
        features += flight_features + [float(missile.outcome == "lost")]
    return features


# Füzeye özgü 7 sayı:
#   uçuş süresi, pitbull (0/1: kendi arayıcısıyla güdülüyor)
#   kapanma hızı (+ bana yaklaşıyor; − ise füze yenildi), çarpmaya kalan süre
#   füzenin burnunun bana açısı sin/cos (0 bana nişanlı; büyüdükçe önümden ya da yanımdan geçiyor)
#   ivme (+ motor yanıyor, − enerji kaybediyor)
def missile_threat_features(own, missile):
    closure_kt = geometry.closure_kt(own, missile.kinematics)
    aspect_rad = math.radians(geometry.ta_deg(own, missile.kinematics))     # füzenin heading'i = hız vektörünün yönü
    features = [missile.flight_time_s / FLIGHT_TIME_SCALE_S,
                float(missile.is_active),
                closure_kt / CLOSURE_SCALE_KT,
                time_to_go_s(own, missile.kinematics, closure_kt) / TIME_TO_GO_SCALE_S,
                math.sin(aspect_rad), math.cos(aspect_rad),
                missile.acceleration_kt_s / MISSILE_ACCELERATION_SCALE_KT_S]
    return features


# Çarpmaya kalan süre = menzil / kapanma hızı. Füze yaklaşmıyorsa üst sınırda tutulur (sonsuz yerine).
def time_to_go_s(own, missile_kinematics, closure_kt):
    remaining_s = TIME_TO_GO_CAP_S
    if (closure_kt > 0.0):
        range_nm = geometry.range_3d_nm(own, missile_kinematics)
        remaining_s = min(range_nm / closure_kt * geometry.SECONDS_PER_HOUR, TIME_TO_GO_CAP_S)
    return remaining_s


# Kendi füzelerim (yuva başına 10). Yuva = silah slotum.
#   durum (4): hazır (rafta), havada, vurdu, ıska (0/1). Bitmiş füzenin sonucu yuvada kalır: hangisi vurdu, hangisi ıskaladı.
#   uçuş (6): yalnız havadaysa ve hedef görünüyorsa; yoksa 0.
def own_missile_features(picture):
    features = []
    for missile in picture.own_missiles:
        flight_features = [0.0] * OWN_MISSILE_FLIGHT_SIZE
        if (missile.state == "in_flight" and picture.has_enemy):
            flight_features = missile_attack_features(picture.enemy, missile)
        features += own_missile_status_features(missile) + flight_features
    return features


# Füzemin durumu: hazır, havada, vurdu, ıska (0/1). Sonuç sim'in kararı: tapa yarıçapı dışında yanından geçti,
# kendini imha etti, yere düştü ya da motor bitip hızı güdüm sınırının altına indi → ıska.
def own_missile_status_features(missile):
    features = [float(missile.state == "ready"),
                float(missile.state == "in_flight"),
                float(missile.outcome == "hit"),
                float(missile.outcome == "lost")]
    return features


# Havadaki füzemin hedefe göre durumu (6): düşman füzesindeki hesabın aynısı, bu kez "ben" yerine hedef var.
#   uçuş süresi, güdümlü (0/1: datalink ya da kendi arayıcısı; 0 ise son bilinen konuma kör gidiyor), pitbull (0/1)
#   hedefe menzil, hedefe kapanma hızı (+ yaklaşıyor), hedefe kalan süre
def missile_attack_features(target, missile):
    closure_kt = geometry.closure_kt(target, missile.kinematics)
    is_guided = (missile.guidance_mode in GUIDED_MODES)
    features = [missile.flight_time_s / FLIGHT_TIME_SCALE_S,
                float(is_guided),
                float(missile.is_pitbull),
                geometry.range_3d_nm(target, missile.kinematics) / RANGE_SCALE_NM,
                closure_kt / CLOSURE_SCALE_KT,
                time_to_go_s(target, missile.kinematics, closure_kt) / TIME_TO_GO_SCALE_S]
    return features


# Son eylem: manevra one-hot'u (manevra sayısı kadar 0, son seçilenin yeri 1) + son ateş kararı (0/1).
# Ajan şu an ne uçtuğunu ve son adımda ateş emri verip vermediğini böyle bilir.
def last_action_features(last_action, last_fire, action_count):
    features = [0.0] * action_count
    if (last_action is not None):
        features[last_action] = 1.0
    features.append(float(last_fire))
    return features


# Bana göre başka bir cisim (uçak ya da füze), 9 sayı:
#   var mı (1)
#   nerede : menzil, ATA sin/cos (0° burnumda, + sağımda), irtifa farkı (+ benden yüksekte)
#   nereye : hız vektörünün burnuma göre yönü sin/cos (0° benimle aynı yöne, 180° bana karşı),
#            tırmanma (uçuş yolu açısının sinüsü), hız büyüklüğü
def object_features(own, other, speed_scale_kt):
    ata_rad = math.radians(geometry.ata_deg(own, other))
    velocity_off_my_nose_rad = math.radians(velocity_off_nose_deg(own, other))
    features = [1.0,
                geometry.range_3d_nm(own, other) / RANGE_SCALE_NM,
                math.sin(ata_rad), math.cos(ata_rad),
                (other.altitude_ft - own.altitude_ft) / ALTITUDE_DIFFERENCE_SCALE_FT,
                math.sin(velocity_off_my_nose_rad), math.cos(velocity_off_my_nose_rad),
                climb_sine(other),
                geometry.speed_kt(other) / speed_scale_kt]
    return features


# Diğerinin hız vektörünün yatay yönü, benim burnuma göre (±180).
# Hız yönü kuzeyden saat yönünde ölçülür, sonra benim burun yönüm çıkarılır.
def velocity_off_nose_deg(own, other):
    north_kt, east_kt, _ = other.velocity_ned_kt
    velocity_heading_deg = math.degrees(math.atan2(east_kt, north_kt))
    off_nose_deg = geometry.wrap_180(velocity_heading_deg - own.heading_deg)
    return off_nose_deg


# Uçuş yolu açısının sinüsü: + tırmanıyor, − alçalıyor; cisim duruyorsa 0.
# NED'de aşağı yön + olduğu için işaret çevrilir.
def climb_sine(kinematics):
    sine = 0.0
    speed = geometry.speed_kt(kinematics)
    if (speed > 0.0):
        sine = -kinematics.velocity_ned_kt[2] / speed
    return sine
