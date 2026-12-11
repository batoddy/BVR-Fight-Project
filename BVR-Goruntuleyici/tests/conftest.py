"""Görüntüleyici modülleri (recordings, server ...) her testten önce bulunsun: Workspace kökündeki recordings/ kayıt
klasörü aynı adla bir ad alanı paketi gibi görünür ve testler toplanırken onu içe aktarmasın."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
