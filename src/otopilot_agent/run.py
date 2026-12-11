"""Koşu dosyası: müfredatın hangi modelle başlayacağı ve hangi aşamaların sırayla eğitileceği.
Workspace içinden:
  .venv\\Scripts\\python.exe src\\otopilot_agent\\run.py <deney adı>      → recordings/agent/<deney adı>/<aşama>/
Tek aşama koşmak için diğer aşamaların satırlarını yoruma alın. Aşamaların ayarları: stages/<aşama>/, ortak ayarlar: common.yaml."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # src/: simulator ve otopilot_agent paketleri bulunsun

from otopilot_agent.training.train import run_curriculum

MODEL = "recordings/agent/main_test_6/4_bvr_temel/modeller/best_model.zip"                        # gözlem 114 girdi (NEZ/MAR/DOR oranları): eski modeller yüklenmez, sıfırdan
                                    # None: sıfırdan. Ya da başlangıç modeli (Workspace'e göre yol), ör.:
                                    # "recordings/agent/deneme/3_savunma/modeller/final_model.zip"
NEXT_STAGE_MODEL = "best_model"     # bir aşamadan sonrakine geçen model: "final_model" (son) ya da "best_model" (sınavda en iyi)

STAGES = [
    # "1_atis",                       # kırmızı kovalar, füzeye crank'le tepki verir: WEZ'de at, crank'le güdümle
    # "3_savunma",                    # kırmızı 25-55 NM'de hemen atar, sonra recommit: savun ve karşı atışla düşür
    # "4_bvr_temel",                  # köprü: 2-3 füze, 0.50-0.75 Rmax atış, uyarıya dayalı geç savunma (BVR ilk atış + crank)
    "6_normal_dusman",              # doktrinli NormalPilot (2-5 füze; her atışta wez/dor/nez, dinamik MAR, uyarıya dayalı savunma)
    "7_normal_dusman_genel",        # doktrinli NormalPilot (4v4 eşit), rastgele menzil, yön, irtifa ve hız
    "8_self_play",                  # %70 kendi önceki modellerine (7-8. aşama) + %30 doktrinli çapa rakibine karşı
]


def main():
    if (len(sys.argv) != 2):
        raise SystemExit("Kullanım: run.py <deney adı>")
    run_curriculum(sys.argv[1], STAGES, MODEL, NEXT_STAGE_MODEL)


# Windows'ta paralel ortamlar bu dosyayı yeniden içe aktararak başlar; bu koruma olmazsa her alt işlem yeniden eğitim başlatır.
if __name__ == "__main__":
    main()
