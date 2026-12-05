"""RL ajanının giriş noktası. Workspace içinden:
  .venv\\Scripts\\python.exe src\\otopilot_agent\\main.py trial                deneme uçuşu (kayıtlı)
  .venv\\Scripts\\python.exe src\\otopilot_agent\\main.py train <deney adı>    eğitim → recordings/agent/<deney adı>/
İleride evaluate ve baseline komutları da buraya eklenecek."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # src/: simulator ve otopilot_agent paketleri bulunsun

from otopilot_agent.bridge.trial_flight import run_trial_flight
from otopilot_agent.config.settings import SETTINGS_PATH
from otopilot_agent.training.train import train


# Komut satırı: hangi komut, hangi deney adı, hangi ayar dosyası.
def parse_arguments():
    parser = argparse.ArgumentParser(description="RL ajanı (otopilot_agent)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("trial", help="deneme uçuşu: mavi düz, kırmızı atar; kayıtlı")
    train_parser = commands.add_parser("train", help="PPO eğitimi")
    train_parser.add_argument("experiment", help="deney adı: sonuçlar recordings/agent/<deney adı>/ altına")
    train_parser.add_argument("--settings", default=str(SETTINGS_PATH), help="ayar dosyası (varsayılan config/agent.yaml)")
    arguments = parser.parse_args()
    return arguments


def main():
    arguments = parse_arguments()
    if (arguments.command == "trial"):
        run_trial_flight()
    elif (arguments.command == "train"):
        train(arguments.experiment, Path(arguments.settings))


# Windows'ta paralel ortamlar bu dosyayı yeniden içe aktararak başlar; bu koruma olmazsa her alt işlem yeniden eğitim başlatır.
if __name__ == "__main__":
    main()
