"""Güdüm komutu.

OPRF kaynağı (scratchpad/oprf/missile-code.nas): guide() içinde guidanceLaw "PN" ile yönlendirme sinyali
(track_signal_e / track_signal_h), steering_speed_G() ve limitG(). Parametre: profile.navigation_constant.
Vektörler 3'lü tuple (simulator/vec3.py).
"""
import math

from simulator.vec3 import add3, clip, cross3, divide3, dot3, norm3, scale3, subtract3

G0 = 9.80665  # Standart yerçekimi ivmesi (m/s²)
ZERO = (0.0, 0.0, 0.0)


def acceleration_command(missile, estimate):
    """Füzenin hedef bilgisine yönelmesi için istenen ivme (ECEF, m/s²).

    Girdi:
      missile   weapons.missile.Missile: position, velocity (ECEF), profile
      estimate  seeker.TargetEstimate: hedefin bilinen/tahmin edilen konumu ve hızı
    Çıktı: 3'lü tuple. Hız yönündeki bileşeni ve G sınırını missile.py kendisi atar;
           yerçekimi missile.py'de ayrıca uygulanır (gerekirse telafisi bu fonksiyonun işidir).

    Ne yapmalı: OPRF'teki "PN" güdüm yasasının karşılığı.
    """
    command = ZERO
    if ((estimate is not None) and (getattr(estimate, "position", None) is not None)):
        r_m = missile.position
        v_m = missile.velocity
        r_t = estimate.position
        v_t = estimate.velocity if (getattr(estimate, "velocity", None) is not None) else ZERO

        # Hedefe olan bağıl konum (LOS vektörü) ve mesafe
        r_tm = subtract3(r_t, r_m)
        dist_sq = dot3(r_tm, r_tm)
        if (dist_sq >= 1e-6):
            command = proportional_navigation(missile, r_m, v_m, r_tm, v_t, dist_sq)
    return command


def proportional_navigation(missile, r_m, v_m, r_tm, v_t, dist_sq):
    """PN ivmesi + toBody düzeltmesi + yerçekimi telafisi (acceleration_command'ın hesabı)."""
    dist = math.sqrt(dist_sq)
    los_unit = divide3(r_tm, dist)

    # Bağıl hız ve yaklaşma hızı (closing speed)
    # OPRF APN() içinde negatif yaklaşma hızında ters yönlendirmeyi önlemek için mutlak değer kullanılır:
    # math.abs(me.horz_closing_rate_fps) / math.abs(me.vert_closing_rate_fps)
    v_tm = subtract3(v_t, v_m)
    closing_speed = abs(-dot3(v_tm, los_unit))

    # Bakış hattı açısal hız vektörü (LOS rate, rad/s): Omega = (r_tm x v_tm) / |r_tm|^2
    omega = divide3(cross3(r_tm, v_tm), dist_sq)

    # Navigasyon sabiti (OPRF'teki pro_constant; varsayılan 3.0)
    nav_const = float(getattr(missile.profile, "navigation_constant", 3.0))

    # LOS'a dik PN ivme komutu: a_los_perp = N * |V_c| * (Omega x los_unit)
    a_pn = scale3(cross3(omega, los_unit), nav_const * closing_speed)

    # OPRF'teki toBody = cos(curr_deviation) düzeltmesi:
    # LOS'a dik ivmeyi füze gövde/hız dik eksenine ölçekler (1 / cos(sapma_acisi))
    speed_m = norm3(v_m)
    if (speed_m > 1e-3):
        vel_unit = divide3(v_m, speed_m)
        to_body = dot3(vel_unit, los_unit)
        # Aşırı sapmalarda sıfıra bölünmeyi ve aşırı kazancı sınırla
        to_body = clip(abs(to_body), 0.2, 1.0)
        a_pn = divide3(a_pn, to_body)

    # Yerçekimi telafisi (OPRF'teki gravComp = -attitudePN karşılığı):
    # ECEF koordinatlarında yerçekimi merkeze doğrudur (-r_m / |r_m| * g0).
    # İrtifa/yunuslama düşüşünü dengelemek için yerel yukarı yönlü (+r_m / |r_m| * g0) ivme eklenir.
    r_m_norm = norm3(r_m)
    a_grav_comp = scale3(divide3(r_m, r_m_norm), G0) if (r_m_norm > 1e-3) else ZERO

    command = add3(a_pn, a_grav_comp)
    return command
