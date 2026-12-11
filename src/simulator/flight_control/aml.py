"""NASA AML uçuş kontrolü: yön/irtifa/g komutundan yatış hızı ve yük komutu (TASARIM.md katman 1–5).

Akış (her fizik adımında):
  1. istenen yön vektörü D: komut yönü (iz açısının en fazla 90° önü) + irtifa hatasından uçuş yolu açısı
  2. hata açısı ε = ∠(V̂, D); istenen dik ivme a = V·K_POINT·ε, D'ye doğru (işaret etme)
  3. L = a − g⊥ g_limit'i aşıyorsa manevra düzlemi: dikey bileşen korunur, kalan yük yanala, |L| = g_limit
  4. φ_d = L'nin V̂ çevresindeki açısı → bang-bang + doğrusal yatış hızı komutu
  5. n_d = |L|/g → FBW adaptörü
"""
import math

from simulator.flight_control import parameters as P
from simulator.flight_control.fbw import FBWAdapter
from simulator.flight_control.geometry import (DOWN, bank_angle, body_axes, direction, level_frame,
                                               perpendicular, unit, wrap_pi)
from simulator.physics.jsbsim_model import PHYSICS_DT_S
from simulator.vec3 import add3, clip, divide3, dot3, negate3, norm3, scale3, subtract3


class AMLController:
    def __init__(self):
        self.fbw = FBWAdapter()

    def update(self, command, model):
        g_limit = command.g_limit if command.g_limit is not None else P.DEFAULT_G_LIMIT
        velocity = model.velocity_ned_mps
        speed = norm3(velocity)
        v_hat = divide3(velocity, speed)
        _, right, down = body_axes(*(math.radians(a) for a in (model.roll_deg, model.pitch_deg, model.yaw_deg)))

        if (command.mode == "direct"):                     # yatış + g doğrudan: üst katmanlar atlanır, aynı yatış/g döngüleri
            bank_error = wrap_pi(math.radians(command.bank_deg) - bank_angle(negate3(down), v_hat, right))
            self.fbw.update(model, roll_rate_command(bank_error, model.qbar_pa), command.g, command.throttle, PHYSICS_DT_S)
        else:
            track = math.radians(model.flight_path_deg[1])                    # iz açısı χ: hız vektörünün yönü
            target = desired_direction(math.radians(command.heading_deg), track,
                                       desired_gamma(command.altitude_m - model.alt_m, speed))
            g_plane = g_limit                                  # manevra düzleminin kurulduğu yük
            if self.fbw.load_unreachable():                    # F-16 FBW yüksek irtifada g_limit'e çıkamıyor (AML §4.3'teki sorun)
                g_plane = clip(model.load_factor, 1.0, g_limit)
            lift, maneuver_plane = lift_command(v_hat, speed, target, g_plane, right)

            bank_target, bank_now = bank_angle(lift, v_hat, right), bank_angle(negate3(down), v_hat, right)
            bank_error = wrap_pi(bank_target - bank_now)
            roll_rate = math.radians(model.body_rates_dps[0])
            load_desired = g_limit if maneuver_plane else clip(norm3(lift) / P.G0_MPS2, P.N_MIN, g_limit)
            load_cmd = pitch_slowly(load_desired, model.load_factor, bank_error, roll_rate)
            load_cmd = roll_in_limit(load_cmd, norm3(lift) / P.G0_MPS2 * math.cos(bank_target), bank_now)
            self.fbw.update(model, roll_rate_command(bank_error, model.qbar_pa), load_cmd, command.throttle, PHYSICS_DT_S)


# =============================================================================
# 1. İSTENEN YÖN VEKTÖRÜ
# =============================================================================

def desired_gamma(altitude_error_m, speed_mps):
    """İrtifa hatasından istenen uçuş yolu açısı, rad (yukarı +)."""
    climb = clip(P.K_H * altitude_error_m, -P.VZ_DOWN_MAX, P.VZ_UP_MAX)
    return math.atan2(climb, speed_mps)


def desired_direction(heading_cmd, track, gamma_d):
    """İstenen yön vektörü D. Yön farkı ±HEADING_LEAD_MAX ile kırpılır: dönüş yönü en kısa yoldan,
    180°'lik dönüşte de düzlem yatay kalır (yoksa D ≈ −V̂ olur, düzlemi irtifa gürültüsü seçer: takla)."""
    lead = math.radians(P.HEADING_LEAD_MAX_DEG)
    return direction(track + clip(wrap_pi(heading_cmd - track), -lead, lead), gamma_d)


# =============================================================================
# 2–3. İŞARET ETME VE MANEVRA DÜZLEMİ
# =============================================================================

def lift_command(v_hat, speed_mps, target, g_limit, right):
    """İstenen kaldırma ivmesi (NED, m/s²) ve manevra düzlemi kipinde olup olmadığı.

    İşaret etme: a = V·K_POINT·ε ê (ê: D'ye doğru, V̂'ye dik). Yukarı bileşeni A_UP/A_DOWN ile kırpılır
    (irtifa değişimi için ters dönüp çekmesin). L = a − g⊥. |L| g_limit'i aşarsa manevra düzlemi
    (AML: büyük hatada azami yük): yerçekiminin GRAVITY_COMPENSATION kadarı dengelenir (1: irtifa korunur,
    0: AML orijinali, kaldırma tamamen D'ye doğru), kalan yük yanal bileşene verilir.
    """
    error_angle = math.acos(clip(dot3(v_hat, target), -1.0, 1.0))
    accel = scale3(unit(perpendicular(target, v_hat)), speed_mps * P.K_POINT * error_angle)
    down_level, _ = level_frame(v_hat, right)
    up = negate3(down_level)                               # yatışsız kaldırma yönü
    lateral = subtract3(accel, scale3(up, dot3(accel, up)))
    accel_up = clip(dot3(accel, up), -P.A_DOWN_MAX, P.A_UP_MAX)                # irtifa değişimi için dikey ivme
    gravity_up = P.G0_MPS2 * dot3(DOWN, down_level)                            # g·cosγ
    side_lift = norm3(lateral)
    limit = g_limit * P.G0_MPS2
    if (math.hypot(accel_up + gravity_up, side_lift) <= limit):                # işaret etme
        lift = add3(scale3(up, accel_up + gravity_up), scale3(unit(lateral), side_lift))
        is_maneuver_plane = False
    else:
        up_lift = min(accel_up + P.GRAVITY_COMPENSATION * gravity_up, limit)  # manevra düzlemi
        side_lift = math.sqrt(max(limit * limit - up_lift * up_lift, 0.0))
        lift = add3(scale3(up, up_lift), scale3(unit(lateral), side_lift))
        is_maneuver_plane = True
    return lift, is_maneuver_plane


# =============================================================================
# 4. YATIŞ HIZI KOMUTU (CR-145004)
# =============================================================================

def roll_rate_command(bank_error, qbar_pa):
    """p_kom = sign(φe)·min(p_max, √(2·ṗ_max·|φe|), Kφ·|φe|), rad/s. ṗ_max dinamik basınçla ölçeklenir."""
    pdot_max = math.radians(P.PDOT_PER_QBAR * qbar_pa / 1000.0)
    size = abs(bank_error)
    return math.copysign(min(math.radians(P.P_MAX_DPS), math.sqrt(2.0 * pdot_max * size), P.K_PHI * size), bank_error)


# =============================================================================
# 5. YÜK KOMUTU
# =============================================================================

def roll_in_limit(load_cmd, vertical_target, bank_now):
    """Yatış oturmadan çekilen yük fazla dikey kaldırma üretir (out başında tırmanma).
    Yükün dikey bileşeni istenenden fazla olmasın: n·cos(φ_şimdi) ≤ n_d·cos(φ_d) (uçuş mekaniği, ayar sayısı yok).
    Ters yatışta (cos ≤ 0) sınır uygulanmaz."""
    cos_now = math.cos(bank_now)
    if vertical_target <= 0.0 or cos_now <= 0.0:
        return load_cmd
    return max(min(load_cmd, vertical_target / cos_now), P.N_MIN)


def pitch_slowly(load_desired, load_now, bank_error, roll_rate):
    """CR-145004 s.60: büyük yatış sürerken yunuslama hedefi şimdiki ile istenenin ortası."""
    if (abs(bank_error) > math.radians(P.PITCH_SLOW_ROLL_ERROR_DEG)
            and abs(roll_rate) > math.radians(P.PITCH_SLOW_ROLL_RATE_DPS)):
        return max(0.5 * (load_now + load_desired), P.N_MIN)
    return load_desired
