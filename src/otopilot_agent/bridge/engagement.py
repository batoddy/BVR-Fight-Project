"""Füze menzili (WEZ): C++ calculations/engagement.cpp wez_nm ile aynı hesap.
Füze profili C++ model/profiles/missile_profiles.hpp'deki AIM-120C satırından (ajanın füzesi: aim120c5).
  Rmax uyumu: yeni sim füzesi (aim120c5, loftsuz) burun buruna erişim taraması, olcumler/faz4_olcum/uyum_sonuc.txt"""
import math
from dataclasses import dataclass

from otopilot_agent.bridge import geometry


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
