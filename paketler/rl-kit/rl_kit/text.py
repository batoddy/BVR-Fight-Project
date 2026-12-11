"""Rapor ve terminal için yazı biçimleri (Türkçe): süre, binlik ayraçlı sayı, yüzde, olasılık, oran, Excel sayısı."""
import numpy as np


# TensorBoard etiketi: boşluksuz.
def tag(name):
    text = name.replace(" ", "_")
    return text


def mean_or_none(values):
    mean = float(np.mean(values)) if (len(values) > 0) else None
    return mean


# Süre, okunur: "38 s", "12 dk 5 s", "2 sa 14 dk".
def duration_text(seconds):
    total_seconds = int(round(seconds))
    hours, remainder = divmod(total_seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    if (hours > 0):
        text = f"{hours} sa {minutes} dk"
    elif (minutes > 0):
        text = f"{minutes} dk {secs} s"
    else:
        text = f"{secs} s"
    return text


# Büyük sayı, binlik ayracı noktalı: 45056 → "45.056".
def count_text(count):
    text = f"{count:,}".replace(",", ".")
    return text


def percent_text(rate):
    text = "-" if (rate is None) else f"%{rate * 100:.0f}"
    return text


# Olasılık yüzde, bir ondalıkla (%1.9); küçük değişim de görünsün. Değer yoksa "-".
def probability_text(probability):
    text = "-" if (probability is None) else f"%{probability * 100:.1f}"
    return text


def ratio_text(ratio):
    text = "-" if (ratio is None) else f"{ratio:.2f}"
    return text


def excel_number(value, decimals=1):
    text = f"{value:.{decimals}f}".replace(".", ",")
    return text
