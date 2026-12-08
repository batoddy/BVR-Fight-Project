"""3 elemanlı vektörler ve tek sayılar için küçük yardımcılar.
numpy'nin np.cross / np.linalg.norm / np.clip'i büyük diziler için yazılmış; 3 elemanlı vektörde
ve tek sayıda her çağrının sabit maliyeti hesabın kendisinden büyük. Simülatör bunları her fizik
adımında milyonlarca kez çağırdığı için bu sürümler kullanılır. Sonuç aynıdır (aynı formül)."""
import math

import numpy as np


# a × b (3 elemanlı vektörler).
def cross3(a, b):
    return np.array([a[1] * b[2] - a[2] * b[1],
                     a[2] * b[0] - a[0] * b[2],
                     a[0] * b[1] - a[1] * b[0]])


# |v| (3 elemanlı vektör).
def norm3(v):
    return math.sqrt(np.dot(v, v))


# Tek sayıyı [low, high] aralığına kırpar.
def clip(x, low, high):
    return min(max(x, low), high)
