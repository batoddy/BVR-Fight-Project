"""Bugünkü davranış korunuyor mu: C++ koşusunu ve RL bölümlerini yeniden üretir, altin/ başvurusuyla karşılaştırır.

Koşma: .venv/Scripts/python.exe -m pytest tests/karakterizasyon -q   (birkaç dakika sürer)
Fark çıkarsa ilk farklar yazılır. Fark bilerek yapılmış bir değişikliktense başvuru kaydet.py ile yenilenir.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from uretim import GOLDEN_DIRECTORY, compare_directories, produce_cpp_run, produce_rl_runs

SHOWN_DIFFERENCE_COUNT = 20


@pytest.mark.skipif(not GOLDEN_DIRECTORY.exists(), reason="başvuru yok: önce kaydet.py")
def test_cpp_kosusu_ayni(tmp_path):
    produce_cpp_run(tmp_path / "cpp")
    differences = compare_directories(GOLDEN_DIRECTORY / "cpp", tmp_path / "cpp")
    assert differences == [], "\n".join(differences[:SHOWN_DIFFERENCE_COUNT])


@pytest.mark.skipif(not GOLDEN_DIRECTORY.exists(), reason="başvuru yok: önce kaydet.py")
def test_rl_bolumleri_ayni(tmp_path):
    produce_rl_runs(tmp_path / "rl")
    differences = compare_directories(GOLDEN_DIRECTORY / "rl", tmp_path / "rl")
    assert differences == [], "\n".join(differences[:SHOWN_DIFFERENCE_COUNT])
