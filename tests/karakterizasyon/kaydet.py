"""Karakterizasyon başvurusunu (altin/) alır. Yalnız bilerek davranış değiştirildiğinde yeniden koşulur.

Workspace-moduler içinden: .venv/Scripts/python.exe tests/karakterizasyon/kaydet.py
altin/ varsa üzerine yazmaz; önce eskisini kaldırın.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from uretim import GOLDEN_DIRECTORY, produce_all

if __name__ == "__main__":
    produce_all(GOLDEN_DIRECTORY)
    print("Başvuru yazıldı:", GOLDEN_DIRECTORY)
