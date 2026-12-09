"""Koşu dosyası: müfredatın hangi modelle başlayacağı ve hangi aşamaların sırayla eğitileceği.
Workspace içinden:
  .venv\\Scripts\\python.exe src\\otopilot_agent\\run.py <deney adı>      → recordings/agent/<deney adı>/<aşama>/
Tek aşama koşmak için diğer aşamaların satırlarını yoruma alın. Aşamaların ayarları: stages/<aşama>/, ortak ayarlar: common.yaml."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # src/: simulator ve otopilot_agent paketleri bulunsun

from otopilot_agent.training.train import run_curriculum

MODEL = None                        # gözlem 6 füze yuvasıyla büyüdü: eski modeller yüklenmez, sıfırdan
                                    # None: sıfırdan. Ya da başlangıç modeli (Workspace'e göre yol), ör.:
                                    # "recordings/agent/deneme/3_savunma/modeller/final_model.zip"
NEXT_STAGE_MODEL = "best_model"     # bir aşamadan sonrakine geçen model: "final_model" (son) ya da "best_model" (sınavda en iyi)

STAGES = [
    "1_atis",                       # kırmızı kovalar, füzesi yok, savunmaz: WEZ'de at, crank'le güdümle
    "2_atis_menzili",               # kırmızı mavinin füzesine notch/drag: yakından at
    "3_savunma",                    # kırmızı hemen atar, pitbull'da pump: notch/drag/out, karşı atış
    "4_rastgele_atan",              # kırmızı 10-60 NM'de rastgele bir kez atar, sonra pump ve recommit
    "5_tek_fuzeli_dusman",          # normal düşman tek füzeyle: savunan düşmanı vurmak
    "6_normal_dusman",              # normal düşman (2-3 füze): atar, destekler, pump/baskı, savunur, geri döner
    "7_normal_dusman_genel",        # normal düşman (2-4 füze), rastgele menzil, yön, irtifa ve hız
]


def main():
    if (len(sys.argv) != 2):
        raise SystemExit("Kullanım: run.py <deney adı>")
    run_curriculum(sys.argv[1], STAGES, MODEL, NEXT_STAGE_MODEL)


# Windows'ta paralel ortamlar bu dosyayı yeniden içe aktararak başlar; bu koruma olmazsa her alt işlem yeniden eğitim başlatır.
if __name__ == "__main__":
    main()
