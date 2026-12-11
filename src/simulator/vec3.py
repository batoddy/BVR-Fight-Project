"""3 elemanlı vektörler ve tek sayılar için küçük yardımcılar.
Vektörler düz Python sayılarından tuple'dır: numpy'nin 3 elemanlı dizide her işleminin sabit maliyeti (~1 µs) hesabın
kendisinden büyük, tuple'la aynı işlem ~6 kat hızlı. Simülatör bunları her fizik adımında milyonlarca kez çağırır.
Girdi numpy dizisi de olabilir (indeksle okunur) ama yavaştır; sıcak yolda dizi önce .tolist() ile çevrilir.
Formüller numpy sürümüyle aynı işlem sırasındadır."""
import math


# a + b
def add3(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


# a − b
def subtract3(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


# −a
def negate3(a):
    return (-a[0], -a[1], -a[2])


# a · k (k tek sayı)
def scale3(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


# a / k (k tek sayı); 1/k ile çarpmak her zaman aynı sonucu vermediği için ayrı
def divide3(a, k):
    return (a[0] / k, a[1] / k, a[2] / k)


# a · b (iç çarpım)
def dot3(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


# a × b
def cross3(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


# |v|
def norm3(v):
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


# Tek sayıyı [low, high] aralığına kırpar.
def clip(x, low, high):
    return min(max(x, low), high)
