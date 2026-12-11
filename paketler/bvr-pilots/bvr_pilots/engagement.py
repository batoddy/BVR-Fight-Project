"""Füze menzili (WEZ): C++ calculations/engagement.cpp wez_nm ile aynı hesap.
Füze profili C++ model/profiles/missile_profiles.hpp'deki AIM-120C satırından (ajanın füzesi: aim120c5).
  Rmax uyumu: yeni sim füzesi (aim120c5, loftsuz) burun buruna erişim taraması, olcumler/faz4_olcum/uyum_sonuc.txt"""
import math
from dataclasses import dataclass

from bvr_pilots import geometry


@dataclass(frozen=True)
class RmaxFit:
    a: float               # NM, füzenin kendi yolunun sabiti
    b: float               # NM, füzenin kendi yolunun ln(h) katsayısı
    c: float               # s, uçuş süresinin sabiti
    d: float               # s, uçuş süresinin ln(h) katsayısı
    k: float               # 1/kt, atan uçağın hızı katsayısı
    launch_ref_kt: float   # kt, k'nın ölçüldüğü referans atış hızı


AIM120C_R_MAX = RmaxFit(a=-3.856, b=15.443, c=-10.21, d=57.09, k=0.000380, launch_ref_kt=583.0)
AIM120C_MIN_RANGE_NM = 1.0      # missile_profiles.hpp: etkin menzil iç sınırı
AIM120C_PITBULL_RANGE_NM = 10.0  # missile_profiles.hpp: arayıcının kendi kilitlendiği füze-hedef mesafesi


# WEZ dış sınırı Rmax, NM: füzenin kendi gittiği yol + füze uçarken düşmanın bana doğru aldığı yol.
#   füzenin kendi yolu = (a + b·ln h) · (1 + k·(benim hızım − referans hız))    h: benim irtifam, km
#   uçuş süresi        = c + d·ln h
# Düşman bana geliyorsa menzil uzar, benden kaçıyorsa kısalır.
def wez_max_nm(own, enemy, fit=AIM120C_R_MAX):
    enemy_closure_kt = geometry.other_closure_kt(own, enemy)
    altitude_km = own.altitude_ft * geometry.METERS_PER_FOOT / 1000.0
    ln_altitude = math.log(altitude_km)
    launch_speed_factor = 1.0 + fit.k * (own.tas_kt - fit.launch_ref_kt)
    missile_path_nm = (fit.a + fit.b * ln_altitude) * launch_speed_factor
    flight_time_s = fit.c + fit.d * ln_altitude
    enemy_approach_nm = enemy_closure_kt * flight_time_s / geometry.SECONDS_PER_HOUR
    max_nm = missile_path_nm + enemy_approach_nm
    return max_nm


# Düşman WEZ'imde mi: en kısa menzilden uzak, Rmax'tan yakın (engagement::in_wez).
def in_wez(own, enemy):
    range_nm = geometry.range_3d_nm(own, enemy)
    is_in_wez = (AIM120C_MIN_RANGE_NM < range_nm <= wez_max_nm(own, enemy))
    return is_in_wez


# Füze yenildi mi: benden yavaş ve bana yaklaşmıyor (kaçtığım sürece yetişemez). Kırmızının savunması ve ajanın gözlemi.
def is_missile_defeated(own, missile_kinematics):
    is_slower = (geometry.speed_kt(missile_kinematics) < geometry.speed_kt(own))
    is_not_closing = (geometry.closure_kt(own, missile_kinematics) <= 0.0)
    is_defeated = (is_slower and is_not_closing)
    return is_defeated


# =====================================================================================================================
# Kaçış hesapları: R_cold, NEZ, MAR, DOR. C++ calculations/engagement.cpp ve turn.cpp ile aynı akış.
# Uçaklar ters verilince düşmanın gözünden hesaplanır: nez_nm(enemy, own) = düşman benim füzemden kaçamaz.
# =====================================================================================================================

@dataclass(frozen=True)
class RColdFit:
    a: float               # birimsiz, 10 km ve 700 kt'de ln(R_cold)
    b: float               # 1/km, irtifa katsayısı
    c: float               # 1/kt, kaçış hızı katsayısı
    d: float               # 1/(km·kt), irtifa–hız etkileşimi
    safety: float          # güvenlik çarpanı


# missile_profiles.hpp AIM120C_R_COLD (yeni sim füzesi aim120c5, kaçan hedefe erişim taraması, 4–10 km).
# Bugünkü sim'le yeniden ölçüldü (2026-12-11, menzil_tarama.boundary): 4–10 km'de 12 noktada ort. fark 0.04 NM;
# 11–12 km'de model %1–4 küçük kalır (güvenlik çarpanı karşılar).
AIM120C_R_COLD = RColdFit(a=2.514, b=0.1109, c=-0.00158, d=0.00002, safety=1.1)
AIM120C_BLAST_RADIUS_FT = 213.0     # missile_profiles.hpp: OPRF max-report-distance 65 m (sim fuze_radius_m)
OUT_OFFSET_NM = 0.5                 # aircraft_profiles.hpp F16 out_offset_nm: MAR'a eklenen out payı
OUT_G = 4.0                         # maneuvers.Out.G_LIMIT (C++ profil out_g 6 g; Python Out 4 g ile uçar)
RECOMMIT_G = 4.0                    # maneuvers.Recommit.G_LIMIT
RECOMMIT_FIRE_ATA_DEG = 30.0        # profiles.F16.recommit_fire_ata_deg
DOR_MARGIN_NM = 0.5                 # engagement.cpp dor_nm: sabit pay
GRAVITY_MPS2 = 9.80665
FEET_PER_NM = geometry.METERS_PER_NM / geometry.METERS_PER_FOOT


# Sabit g'li seviye dönüşün yarıçapı, m (turn.cpp radius_m): r = V² / (g·√(n²−1)).
def turn_radius_m(speed_kt, load_factor_g):
    speed_mps = speed_kt * geometry.METERS_PER_NM / geometry.SECONDS_PER_HOUR
    turning_accel_mps2 = GRAVITY_MPS2 * math.sqrt(load_factor_g * load_factor_g - 1.0)
    radius_m = speed_mps * speed_mps / turning_accel_mps2
    return radius_m


# Dönüş süresi, s (turn.cpp time_s): yay uzunluğu / hız.
def turn_time_s(turn_deg, radius_m, speed_kt):
    speed_mps = speed_kt * geometry.METERS_PER_NM / geometry.SECONDS_PER_HOUR
    duration_s = math.radians(abs(turn_deg)) * radius_m / max(speed_mps, 1e-6)
    return duration_s


# Dönüş sonu yer değişimi, NM (kuzey, doğu) (turn.cpp displacement_nm). turn_deg + sağa, − sola.
def turn_displacement_nm(start_heading_deg, turn_deg, radius_m):
    side = 1.0 if (turn_deg >= 0.0) else -1.0
    start_rad = math.radians(start_heading_deg)
    end_rad = math.radians(geometry.wrap_180(start_heading_deg + turn_deg))
    radius_nm = radius_m / geometry.METERS_PER_NM
    displacement = (side * radius_nm * (math.sin(end_rad) - math.sin(start_rad)),
                    side * radius_nm * (math.cos(start_rad) - math.cos(end_rad)))
    return displacement


@dataclass(frozen=True)
class OutPlan:
    escape_kt: float       # kaçış hızı (şimdilik dönüşte hız korunur: şu anki TAS)
    turn_time_s: float     # düşmana sırt dönme süresi
    approach_nm: float     # dönüşte düşmana yaklaşmam (+ yaklaştım)


# Out planı (engagement.cpp out_plan): burnum düşmana ata_deg açıdayken düşmana sırt dönmek, out_g ile.
def out_plan(own, enemy, ata_deg):
    escape_kt = own.tas_kt
    bearing = geometry.bearing_deg(own, enemy)
    planned_heading_deg = bearing - ata_deg
    turn_deg = geometry.wrap_180((bearing + 180.0) - planned_heading_deg)
    radius_m = turn_radius_m(escape_kt, OUT_G)
    north_nm, east_nm, _ = geometry.los_nm(own, enemy)
    moved_north_nm, moved_east_nm = turn_displacement_nm(planned_heading_deg, turn_deg, radius_m)
    range_now_nm = math.hypot(north_nm, east_nm)
    range_after_nm = math.hypot(north_nm - moved_north_nm, east_nm - moved_east_nm)
    plan = OutPlan(escape_kt=escape_kt, turn_time_s=turn_time_s(turn_deg, radius_m, escape_kt),
                   approach_nm=range_now_nm - range_after_nm)
    return plan


# R_cold, NM (engagement.cpp r_cold_nm): kuyruğumu dönmüş kaçarken düşman füzesinin bana yetişebileceği en büyük mesafe.
#   R_cold = güvenlik × e^(a + b·x + c·y + d·x·y),  x = benim irtifam − 10 km,  y = kaçış hızım − 700 kt
def r_cold_nm(own, fit=AIM120C_R_COLD):
    x = own.altitude_ft * geometry.METERS_PER_FOOT / 1000.0 - 10.0
    y = own.tas_kt - 700.0
    max_reach_nm = fit.safety * math.exp(fit.a + fit.b * x + fit.c * y + fit.d * x * y)
    return max_reach_nm


# NEZ, NM (engagement.cpp nez_nm): düşman füzesi out dönüşümün başında atılırsa bunun içinde kaçamam.
#   NEZ = R_cold + dönüşte yaklaşmam + dönerken kaçamadığım yol (kaçış hızı × dönüş süresi)
def nez_nm(own, enemy, ata_deg=None):
    ata = geometry.ata_deg(own, enemy) if (ata_deg is None) else ata_deg
    plan = out_plan(own, enemy, ata)
    lost_while_turning_nm = plan.escape_kt * plan.turn_time_s / geometry.SECONDS_PER_HOUR
    no_escape_range_nm = r_cold_nm(own) + plan.approach_nm + lost_while_turning_nm
    return no_escape_range_nm


# MAR, NM (engagement.cpp mar_nm): dönüşün herhangi bir anında atılan füzeden kaçabileceğim en kısa mesafe.
#   en kötüsü(dönüş başında atış = NEZ, dönüş sonunda atış = R_cold + yaklaşmam + düşmanın yaklaşması)
#   + patlama yarıçapı + out payı
def mar_nm(own, enemy, ata_deg=None):
    ata = geometry.ata_deg(own, enemy) if (ata_deg is None) else ata_deg
    plan = out_plan(own, enemy, ata)
    enemy_approach_nm = geometry.other_closure_kt(own, enemy) * plan.turn_time_s / geometry.SECONDS_PER_HOUR
    fire_at_end_nm = r_cold_nm(own) + plan.approach_nm + enemy_approach_nm
    worst_case_nm = max(nez_nm(own, enemy, ata), fire_at_end_nm)
    minimum_abort_range_nm = worst_case_nm + AIM120C_BLAST_RADIUS_FT / FEET_PER_NM + OUT_OFFSET_NM
    return minimum_abort_range_nm


# Recommit dönüşü süresi, s (engagement.cpp recommit_turn_s): (180 − recommit atış ATA'sı)°, şu anki hızımla.
def recommit_turn_s(own):
    radius_m = turn_radius_m(own.tas_kt, RECOMMIT_G)
    duration_s = turn_time_s(180.0 - RECOMMIT_FIRE_ATA_DEG, radius_m, own.tas_kt)
    return duration_s


# DOR, NM (engagement.cpp dor_nm): MAR + recommit dönüşüm boyunca düşmanın TAS'ıyla yaklaşması + 0.5 NM.
def dor_nm(own, enemy, ata_deg=None):
    enemy_approach_nm = enemy.tas_kt * recommit_turn_s(own) / geometry.SECONDS_PER_HOUR
    out_decision_range_nm = mar_nm(own, enemy, ata_deg) + enemy_approach_nm + DOR_MARGIN_NM
    return out_decision_range_nm
