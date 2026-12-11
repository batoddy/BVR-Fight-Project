"""İsabet kararı: yakınlık tapası (OPRF ile birebir aynı akış ve değerler).

OPRF kaynağı (missile-code.nas): proximity_detection() (~4220), satır 2027 mesajı.
Parametreler: profile.fuze_radius_m (OPRF 65 m), profile.arming_s (1.6 s), PASS_GATE_M (OPRF 250 m).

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
from simulator.vec3 import add3, clip, dot3, norm3, scale3, subtract3

PASS_GATE_M = 250.0   # OPRF missile-code.nas satır 4267: mesafe bu kapının içinde artmaya başlarsa füze geçmiştir


def proximity_result(missile, relative_now, relative_previous):
    """Füze bu adımda hedefin yanından geçti mi; geçtiyse isabet mi ıska mı.

    Girdi:
      missile            weapons.missile.Missile: time_s (uçuş süresi), profile
      relative_now       hedef − füze (ECEF, m), bu adım
      relative_previous  aynı vektör, önceki adım; ilk adımda None
    Çıktı: None → devam; "hit" → isabet; "miss" → geçti, yarıçap dışında (OPRF "missed").
    """
    result = None
    if ((relative_previous is not None)                            # OPRF: crc_range[1] == nil
            and (missile.time_s > missile.profile.arming_s)):      # OPRF: life_time > arming_time
        range_now_m = norm3(relative_now)
        if ((range_now_m > norm3(relative_previous)) and (range_now_m < PASS_GATE_M)):
            step = subtract3(relative_now, relative_previous)     # OPRF subframeClosestRangeCoord: iki adım arası doğrusal
            fraction = clip(-dot3(relative_previous, step) / max(dot3(step, step), 1e-9), 0.0, 1.0)
            closest_range_m = norm3(add3(relative_previous, scale3(step, fraction)))
            result = "hit" if (closest_range_m < missile.profile.fuze_radius_m) else "miss"   # OPRF explode(): range < reportDist
    return result
