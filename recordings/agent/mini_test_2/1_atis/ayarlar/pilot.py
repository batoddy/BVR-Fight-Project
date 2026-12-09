"""1. aşama, atış: kırmızı maviyi kovalar; füzesi yok, mavinin füzesinden kaçmaz."""
from otopilot_agent.maneuvers import Pursuit
from otopilot_agent.pilots import ManeuverPilot


# Kırmızının pilotu ve rapor için açıklaması. rng: bölümün rastgele üreteci (sınavda sabit tohumlu).
def enemy_pilot(rng):
    pilot = ManeuverPilot(Pursuit("pure"))
    description = "kovalar"
    return pilot, description
