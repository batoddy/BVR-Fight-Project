"""RL ajanının giriş noktası. Workspace içinden: .venv\\Scripts\\python.exe src\\otopilot_agent\\main.py

Şimdilik yalnız deneme uçuşunu çalıştırır; ileride train / evaluate / baseline / record komutlarını dağıtacak.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # src/: simulator ve otopilot_agent paketleri bulunsun

from otopilot_agent.bridge.trial_flight import run_trial_flight

if __name__ == "__main__":
    run_trial_flight()
