"""Ajanın gözlemi: mavinin Picture'ından üretilen sabit boylu sayı vektörü. Ağın gördüğü tek şey budur.

Vektörün düzeni (her parça aşağıda kendi fonksiyonunda):
  kendim            15 sayı   irtifa, Mach, gaz, g, yatış sin/cos, tırmanma, dönüş hızı, ileri ivme, manevra yerine oturdu mu,
                              geçen süre / süre sınırı, atış bekleme (cooldown / sınır), tetik açık mı (0/1),
                              yakıt oranı (0..1), savaş irtifasına göre irtifa
  düşman uçak       19 sayı   cisim özellikleri (9) + TA sin/cos + radar payı + WEZ'imde mi + menzil / Rmax'ım
                              + menzil / düşmanın Rmax'ı + menzil / NEZ'im + menzil / düşmanın NEZ'i + menzil / MAR'ım
                              + menzil / DOR'um (aviyoniğin DLZ işaretleri: bridge/engagement.py, C++ engagement.cpp)
  düşman füzeleri   17 sayı × 3 yuva   havadakiler, bana varma süresine (TTI) göre sıralı: 1. yuva her zaman en tehlikelisi.
                                       cisim özellikleri (9) + uçuş süresi, pitbull, kapanma, çarpmaya kalan süre,
                                       füzenin burnunun bana açısı sin/cos, ivme + yenildi mi (benden yavaş, yaklaşmıyor)
  füze sayıları      5 sayı   düşmanın attığı, düşmanın ıskalayan, rafımdaki hazır, attığım, ıskalayan (/ 6)
  kendi füzelerim    7 sayı × 2 yuva   havadakiler, hedefe kalan süreye göre sıralı: var mı + uçuş süresi, güdümlü,
                                       pitbull, hedefe menzil, hedefe kapanma, hedefe kalan süre
  son eylem         manevra sayısı kadar 0/1 (one-hot)
  10 manevra: 15 + 19 + 17 × 3 + 5 + 7 × 2 + 10 = 114 sayı

Yuvalar atış sırasına değil tehlikeye göre dolar: ağ aynı şeyi her yuva için ayrı öğrenmez, bitmiş füzeler yuva tutmaz
(sonuçları sayılarda). Yuvadan taşan füze (havada aynı anda 3'ten çok düşman, 2'den çok kendi füzem) gözleme girmez.
Açılar sin/cos olarak verilir: 179° ile −179° birbirine yakın görünür, ±180 sıçraması olmaz.
Ölçekler normalizasyon ayarıdır, veri değil: değerleri kabaca −1..1 aralığına getirir."""
import math

import numpy as np

from bvr_pilots import engagement, geometry

# Gözlem tanımının sürüm adı: eğitilen modelin yanına yazılır (model_bilgisi.json). Gözlemin düzeni, ölçeği ya da bir girdinin
# anlamı değişince sürüm de değişmeli; eski sürümle eğitilmiş modelleri açık tutmak için eski dosya
# env/observation_versions/'a o sürümün adıyla kopyalanır (env/observation_versions/__init__.py).
OBSERVATION_VERSION = "bvr-gozlem-1"     # 114 girdi (10 manevra): DLZ oranları, 3 tehdit yuvası, 2 kendi füze yuvası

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
MISSILE_COUNT_SCALE = 6.0                # füze sayıları bu sayıya bölünür (en çok 6 füze)
DLZ_RATIO_CAP = 5.0                      # menzil / NEZ, MAR, DOR oranlarının tavanı (uzakta hepsi "çok uzak")

OWN_SIZE = 15
CAN_FIRE_INDEX = 12                                  # "tetik açık mı" (0/1) bayrağının gözlemdeki yeri (MaskedPolicy maskesi)
OBJECT_SIZE = 9
ENEMY_AIRCRAFT_SIZE = OBJECT_SIZE + 10
WEZ_FLAG_INDEX = OWN_SIZE + OBJECT_SIZE + 3          # "düşman WEZ'imde mi" sayısının gözlemdeki yeri
ENEMY_SEEN_INDEX = OWN_SIZE                          # "düşman görünüyor mu"
ENEMY_ATA_SINE_INDEX = OWN_SIZE + 2                  # düşmanın burnuma açısı (ATA) sin/cos
ENEMY_ATA_COSINE_INDEX = OWN_SIZE + 3
RANGE_TO_MY_MAX_INDEX = OWN_SIZE + OBJECT_SIZE + 4   # menzil / Rmax'ım
ENEMY_MISSILE_SLOTS = 3
MISSILE_SIZE = OBJECT_SIZE + 8
MISSILE_COUNT_SIZE = 5
OWN_MISSILE_SLOTS = 2
OWN_MISSILE_SIZE = 7
GUIDED_MODES = ("datalink", "seeker")    # füze hedefin güncel konumunu alıyor; inertial ise son bilinen konuma gidiyor
FIRED_STATES = ("in_flight", "ended")


# Gözlem vektörünün boyu. Ortam bunu observation_space'e yazar; kütüphane ağın giriş katmanını bu boyla kurar.
def observation_size(action_count):
    size = (OWN_SIZE + ENEMY_AIRCRAFT_SIZE + MISSILE_SIZE * ENEMY_MISSILE_SLOTS + MISSILE_COUNT_SIZE
            + OWN_MISSILE_SIZE * OWN_MISSILE_SLOTS + action_count)
    return size


# Gözlemdeki her sayının adı ve grubu, sırasıyla (önem analizi: "karar en çok hangi girdiye bakıyor").
# Sıra aşağıdaki fonksiyonlarla birebir aynı olmalı; boyu observation_size ile karşılaştırılır.
def observation_feature_names(action_names):
    object_names = ["var mı", "menzil", "ATA sin", "ATA cos", "irtifa farkı", "hız yönü sin", "hız yönü cos",
                    "tırmanma", "hız"]
    own = ["irtifa", "Mach", "gaz", "g", "yatış sin", "yatış cos", "tırmanma", "dönüş hızı", "ileri ivme",
           "manevra oturdu", "geçen süre", "atış bekleme", "tetik açık", "yakıt oranı", "savaş irtifasına göre"]
    enemy = object_names + ["TA sin", "TA cos", "radar payı", "WEZ'imde", "menzil / Rmax'ım", "menzil / düşmanın Rmax'ı",
                            "menzil / NEZ'im", "menzil / düşmanın NEZ'i", "menzil / MAR'ım", "menzil / DOR'um"]
    enemy_missile = object_names + ["uçuş süresi", "pitbull", "kapanma", "kalan süre", "burun açısı sin",
                                    "burun açısı cos", "ivme", "yenildi"]
    counts = ["düşmanın attığı", "düşmanın ıskalayan", "rafımda hazır", "attığım", "ıskalayan"]
    own_missile = ["var mı", "uçuş süresi", "güdümlü", "pitbull", "hedefe menzil", "hedefe kapanma", "hedefe kalan süre"]
    named_features = ([("kendim", f"ben: {name}") for name in own]
                      + [("düşman uçak", f"düşman: {name}") for name in enemy]
                      + [("düşman füzeleri", f"tehdit {slot + 1} {name}")
                         for slot in range(ENEMY_MISSILE_SLOTS) for name in enemy_missile]
                      + [("füze sayıları", f"sayı: {name}") for name in counts]
                      + [("kendi füzelerim", f"füzem {slot + 1} {name}")
                         for slot in range(OWN_MISSILE_SLOTS) for name in own_missile]
                      + [("son eylem", f"son: {name}") for name in action_names])
    if (len(named_features) != observation_size(len(action_names))):
        raise ValueError("Gözlem adları gözlem boyuyla uyuşmuyor (observation.py).")
    return named_features


# Gözlemin tamamı: parçalar yukarıdaki düzende uç uca eklenir, float32 dizisine çevrilir.
# Ortam bunu reset() ve step()'in dönüşünde ajana verir.
# last_action: son seçilen manevra numarası; bölümün ilk gözleminde None.
# is_maneuver_satisfied: seçili manevra yerine oturdu mu (AgentPilot.is_maneuver_satisfied); ilk gözlemde False.
# time_fraction: geçen süre / bölümün süre sınırı (süre sınırında bitebilen bölümde ajan saati görsün).
# cooldown_fraction: kalan atış bekleme süresi / bekleme sınırı (0..1); can_fire_now: tetik açık mı (0/1).
def build_observation(picture, last_action, action_count, is_maneuver_satisfied, time_fraction,
                      cooldown_fraction=0.0, can_fire_now=False):
    values = (own_features(picture, is_maneuver_satisfied, time_fraction, cooldown_fraction, can_fire_now)
              + enemy_aircraft_features(picture)
              + enemy_missile_features(picture)
              + missile_count_features(picture)
              + own_missile_features(picture)
              + last_action_features(last_action, action_count))
    observation = np.array(values, dtype=np.float32)
    return observation


# Kendim (15):
#   irtifa, Mach, sim'in son uyguladığı gaz (0..1)
#   g / profilin yapısal sınırı, yatış sin/cos (+ sağa yatık), tırmanma (uçuş yolu açısının sinüsü)
#   dönüş hızı (+ sağa), ileri ivme (g; + hızlanıyor), manevra yerine oturdu mu (0/1)
#   geçen süre / süre sınırı (1'i geçebilir: süre dolunca havadaki füzeler beklenir)
#   atış bekleme (kalan salvo cooldown / sınır, 0..1), tetik açık mı (0/1, MaskedPolicy buradan maskeler)
#   yakıt oranı (0..1)
#   savaş irtifasına göre irtifa (+ yukarıdayım; out'tan sonra manevralar savaş irtifasına döner)
def own_features(picture, is_maneuver_satisfied, time_fraction, cooldown_fraction, can_fire_now):
    own = picture.own
    roll_rad = math.radians(own.roll_deg)
    combat_altitude_ft = own.altitude_ft if (picture.combat_altitude_ft is None) else picture.combat_altitude_ft
    features = [own.altitude_ft / ALTITUDE_SCALE_FT,
                own.mach / MACH_SCALE,
                picture.applied_command["throttle"],
                picture.load_factor_g / picture.profile.max_g,
                math.sin(roll_rad), math.cos(roll_rad),
                climb_sine(own),
                picture.turn_rate_dps / TURN_RATE_SCALE_DPS,
                picture.longitudinal_accel_g,
                float(is_maneuver_satisfied),
                time_fraction,
                float(cooldown_fraction),
                float(can_fire_now),
                picture.fuel_fraction,
                (own.altitude_ft - combat_altitude_ft) / ALTITUDE_DIFFERENCE_SCALE_FT]
    return features


# Düşman uçak (19): cisim özellikleri (9) + TA sin/cos + radar payı + WEZ'imde mi + iki Rmax oranı + dört DLZ oranı.
#   TA: düşmanın burnuna göre benim açım (0 burnu bende, + onun sağındayım).
#   Radar payı = (gimbal − |TA|) / gimbal: 1 burnu tam bende, 0 radar sınırında, − beni radarında tutamıyor
#   (füzesini datalink'le güdemez).
#   WEZ'imde mi (0/1): en kısa menzilden uzak, Rmax'tan yakın (bridge/engagement.py).
#   Menzil / Rmax'ım: 1 WEZ kenarı, küçüldükçe daha derinde (yakından atış).
#   Menzil / düşmanın Rmax'ı: düşmanın füzesi (aynı AIM-120C) bana göre; 1'in altı: ben onun WEZ'indeyim.
#   Menzil / NEZ'im: ≤ 1 ise şimdi atarsam düşman out yapsa da kaçamaz (engagement.nez_nm(düşman, ben)).
#   Menzil / düşmanın NEZ'i: ≤ 1 ise düşman şimdi atarsa ben kaçamam (engagement.nez_nm(ben, düşman)).
#   Menzil / MAR'ım: ≤ 1 ise dönüp kaçma emniyetimi kaybettim; menzil / DOR'um: ≤ 1 ise dönmek için son konforlu mesafe.
#   Dört oran DLZ_RATIO_CAP'te tavanlanır.
#   Düşman görünmüyorsa hepsi 0; "var mı" da 0 olduğu için ağ bunu ayırt eder.
def enemy_aircraft_features(picture):
    features = [0.0] * ENEMY_AIRCRAFT_SIZE
    if (picture.has_enemy):
        ta_rad = math.radians(picture.ta_deg)
        gimbal_deg = picture.enemy_profile.radar_gimbal_deg
        radar_margin = (gimbal_deg - abs(picture.ta_deg)) / gimbal_deg
        is_in_wez = engagement.in_wez(picture.own, picture.enemy)
        range_to_my_max = picture.range_3d_nm / engagement.wez_max_nm(picture.own, picture.enemy)
        range_to_enemy_max = picture.range_3d_nm / engagement.wez_max_nm(picture.enemy, picture.own)
        dlz_ranges_nm = (engagement.nez_nm(picture.enemy, picture.own), engagement.nez_nm(picture.own, picture.enemy),
                         engagement.mar_nm(picture.own, picture.enemy), engagement.dor_nm(picture.own, picture.enemy))
        dlz_ratios = [min(picture.range_3d_nm / max(zone_nm, 1e-3), DLZ_RATIO_CAP) for zone_nm in dlz_ranges_nm]
        features = (object_features(picture.own, picture.enemy, AIRCRAFT_SPEED_SCALE_KT)
                    + [math.sin(ta_rad), math.cos(ta_rad), radar_margin, float(is_in_wez),
                       range_to_my_max, range_to_enemy_max] + dlz_ratios)
    return features


# Düşman füzeleri (3 yuva × 17): havadakiler bana varma süresine göre sıralı (yaklaşmayan en sona), boş yuva 0.
# Her yuva: cisim özellikleri (9) + füzeye özgü 7 sayı + yenildi mi (0/1: benden yavaş ve bana yaklaşmıyor).
def enemy_missile_features(picture):
    in_flight = [missile for missile in picture.enemy_missiles if (missile.state == "in_flight")]
    by_threat = sorted(in_flight, key=lambda missile: (time_to_go_s(picture.own, missile.kinematics),
                                                       geometry.range_3d_nm(picture.own, missile.kinematics)))
    features = []
    for slot in range(ENEMY_MISSILE_SLOTS):
        slot_features = [0.0] * MISSILE_SIZE
        if (slot < len(by_threat)):
            missile = by_threat[slot]
            is_defeated = engagement.is_missile_defeated(picture.own, missile.kinematics)
            slot_features = (object_features(picture.own, missile.kinematics, MISSILE_SPEED_SCALE_KT)
                             + missile_threat_features(picture.own, missile) + [float(is_defeated)])
        features += slot_features
    return features


# Füzeye özgü 7 sayı:
#   uçuş süresi, pitbull (0/1: kendi arayıcısıyla güdülüyor)
#   kapanma hızı (+ bana yaklaşıyor; − ise uzaklaşıyor), çarpmaya kalan süre
#   füzenin burnunun bana açısı sin/cos (0 bana nişanlı; büyüdükçe önümden ya da yanımdan geçiyor)
#   ivme (+ motor yanıyor, − enerji kaybediyor)
def missile_threat_features(own, missile):
    closure_kt = geometry.closure_kt(own, missile.kinematics)
    aspect_rad = math.radians(geometry.ta_deg(own, missile.kinematics))     # füzenin heading'i = hız vektörünün yönü
    features = [missile.flight_time_s / FLIGHT_TIME_SCALE_S,
                float(missile.is_active),
                closure_kt / CLOSURE_SCALE_KT,
                time_to_go_s(own, missile.kinematics) / TIME_TO_GO_SCALE_S,
                math.sin(aspect_rad), math.cos(aspect_rad),
                missile.acceleration_kt_s / MISSILE_ACCELERATION_SCALE_KT_S]
    return features


# Çarpmaya kalan süre = menzil / kapanma hızı. Füze yaklaşmıyorsa üst sınırda tutulur (sonsuz yerine).
def time_to_go_s(own, missile_kinematics):
    remaining_s = min(geometry.time_to_impact_s(own, missile_kinematics), TIME_TO_GO_CAP_S)
    return remaining_s


# Füze sayıları (5): düşmanın bana attığı, bunlardan ıskalayan; rafımdaki hazır, attığım, ıskalayan (her biri / 6).
# Bitmiş füzenin sonucu yuvada değil burada kalır (sim'in kararı: yanından geçti, kendini imha etti, hızı düştü → ıska).
def missile_count_features(picture):
    enemy_launched = sum(1 for missile in picture.enemy_missiles if (missile.state in FIRED_STATES))
    enemy_missed = sum(1 for missile in picture.enemy_missiles if (missile.outcome == "lost"))
    own_ready = sum(1 for missile in picture.own_missiles if (missile.state == "ready"))
    own_launched = sum(1 for missile in picture.own_missiles if (missile.state in FIRED_STATES))
    own_missed = sum(1 for missile in picture.own_missiles if (missile.outcome == "lost"))
    features = [count / MISSILE_COUNT_SCALE for count in (enemy_launched, enemy_missed, own_ready, own_launched, own_missed)]
    return features


# Kendi füzelerim (2 yuva × 7): havadakiler hedefe kalan süreye göre sıralı (en yakın vuracak önde), boş yuva 0.
# Her yuva: var mı (1) + uçuş (6). Uçuş sayıları yalnız hedef görünüyorsa; yoksa 0.
def own_missile_features(picture):
    in_flight = [missile for missile in picture.own_missiles if (missile.state == "in_flight")]
    by_arrival = in_flight
    if (picture.has_enemy):
        by_arrival = sorted(in_flight, key=lambda missile: time_to_go_s(picture.enemy, missile.kinematics))
    features = []
    for slot in range(OWN_MISSILE_SLOTS):
        slot_features = [0.0] * OWN_MISSILE_SIZE
        if (slot < len(by_arrival)):
            flight_features = [0.0] * (OWN_MISSILE_SIZE - 1)
            if (picture.has_enemy):
                flight_features = missile_attack_features(picture.enemy, by_arrival[slot])
            slot_features = [1.0] + flight_features
        features += slot_features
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
                time_to_go_s(target, missile.kinematics) / TIME_TO_GO_SCALE_S]
    return features


# Son eylem: manevra one-hot'u (son seçilenin yeri 1). Ajan şu an ne uçtuğunu buradan bilir.
def last_action_features(last_action, action_count):
    features = [0.0] * action_count
    if (last_action is not None):
        features[last_action] = 1.0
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
