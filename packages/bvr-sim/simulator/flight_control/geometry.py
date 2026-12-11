"""NED vektör geometrisi: gövde eksenleri, istenen yön, hız vektörü çevresinde yatış açısı.

NED: x kuzey, y doğu, z aşağı. Açılar radyan (aksi adında belirtilir). Vektörler 3'lü tuple (simulator/vec3.py).
"""
import math

from simulator.vec3 import cross3, divide3, dot3, norm3, scale3, subtract3

DOWN = (0.0, 0.0, 1.0)
ZERO = (0.0, 0.0, 0.0)


def wrap_pi(angle):
    """Açıyı −π..π aralığına getir."""
    return (angle + math.pi) % (2.0 * math.pi) - math.pi


def unit(vector):
    norm = norm3(vector)
    result = divide3(vector, norm) if (norm > 1e-9) else ZERO
    return result


def direction(heading, gamma):
    """Yön (kuzeyden saat yönü) ve uçuş yolu açısından (yukarı +) birim NED vektör."""
    return (math.cos(gamma) * math.cos(heading), math.cos(gamma) * math.sin(heading), -math.sin(gamma))


def body_axes(roll, pitch, yaw):
    """Euler açılarından gövde x (burun), y (sağ kanat), z (aşağı) eksenleri, NED'de."""
    cr, sr, cp, sp, cy, sy = math.cos(roll), math.sin(roll), math.cos(pitch), math.sin(pitch), math.cos(yaw), math.sin(yaw)
    x = (cp * cy, cp * sy, -sp)
    y = (sr * sp * cy - cr * sy, sr * sp * sy + cr * cy, sr * cp)
    z = (cr * sp * cy + sr * sy, cr * sp * sy - sr * cy, cr * cp)
    return x, y, z


def perpendicular(vector, v_hat):
    """Vektörün v_hat'e dik bileşeni."""
    return subtract3(vector, scale3(v_hat, dot3(vector, v_hat)))


def level_frame(v_hat, fallback_right):
    """Yatışsız rüzgâr ekseni: z = aşağının V̂'ye dik bileşeni, y = z × x (sağ). Dikey uçuşta y yerine fallback."""
    z = unit(perpendicular(DOWN, v_hat))
    if (any(z)):
        frame = (z, cross3(z, v_hat))
    else:                                                # V̂ dikey: aşağı yönü tanımsız
        y = unit(perpendicular(fallback_right, v_hat))
        frame = (cross3(v_hat, y), y)
    return frame


def bank_angle(lift, v_hat, fallback_right):
    """Kaldırma yönünün V̂ çevresindeki açısı; 0: yukarı, +: sağa yatış (gövde yatış açısıyla aynı işaret)."""
    z, y = level_frame(v_hat, fallback_right)
    return math.atan2(dot3(lift, y), -dot3(lift, z))
