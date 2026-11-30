"""İsabet kararı: yakınlık tapası (OPRF ile aynı akış, değerler kullanıcı kararı).

OPRF kaynağı (scratchpad/oprf/missile-code.nas): proximity_detection() (~4220), satır 2027 mesajı.
Parametreler: profile.fuze_radius_m, profile.arming_s, PASS_GATE_M.

OPRF akışı:
  proximity_detection():
    if life_time > arming_time:
        if crc_range[0] > crc_range[1] and crc_range[0] < 250:      # mesafe artmaya başladı = hedefin yanından geçti
            subframeClosestRangeCoord()                               # iki adım arası en yakın geçiş mesafesi
            explode("Passed target.", ..., crc_closestRange)
  explode():
    if range < reportDist  → isabet ("exploded: X meters from")
    else                   → "missed"
"""
import numpy as np

PASS_GATE_M = 60.0    # kullanıcı kararı 2026-11-30, kaynaksız (OPRF 250): mesafe bu kapının içinde artmaya başlarsa füze geçmiştir


def proximity_result(missile, relative_now, relative_previous):
    """Füze bu adımda hedefin yanından geçti mi; geçtiyse isabet mi ıska mı.

    Girdi:
      missile            weapons.missile.Missile: time_s (uçuş süresi), profile
      relative_now       hedef − füze (ECEF, m), bu adım
      relative_previous  aynı vektör, önceki adım; ilk adımda None
    Çıktı: None → devam; "hit" → isabet; "miss" → geçti, yarıçap dışında (OPRF "missed").
    """
    if relative_previous is None:                                  # OPRF: crc_range[1] == nil
        return None
    if missile.time_s <= missile.profile.arming_s:                 # OPRF: life_time > arming_time
        return None
    range_now_m = float(np.linalg.norm(relative_now))
    if not (range_now_m > float(np.linalg.norm(relative_previous)) and range_now_m < PASS_GATE_M):
        return None
    step = relative_now - relative_previous                        # OPRF subframeClosestRangeCoord: iki adım arası doğrusal
    fraction = float(np.clip(-np.dot(relative_previous, step) / max(float(np.dot(step, step)), 1e-9), 0.0, 1.0))
    closest_range_m = float(np.linalg.norm(relative_previous + fraction * step))
    return "hit" if closest_range_m < missile.profile.fuze_radius_m else "miss"   # OPRF explode(): range < reportDist
