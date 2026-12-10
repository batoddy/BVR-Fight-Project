"""3. aşama, savunma: kırmızı ilk tick'te atar, pitbull'a kadar crank'le füzesini güdümler, sonra pump'ta kalır.
Davranış: KIRMIZI_PILOT.md."""
import math

from otopilot_agent.maneuvers import LEFT, RIGHT, Pump, Pursuit
from otopilot_agent.pilots import AfterLaunchPilot, ManeuverPilot, ShooterPilot


# Atış menzili sonsuz: ilk tick'te atar. Crank tarafı her bölümde rastgele. Füze bitince de pump'ta kalır (aşamanın konusu savunma).
def enemy_pilot(rng):
    crank_side = LEFT if (rng.random() < 0.5) else RIGHT
    pilot = ShooterPilot(math.inf, before_fire=ManeuverPilot(Pursuit("pure")),
                         after_fire=AfterLaunchPilot(crank_side, after_missile=Pump()))
    description = f"hemen atar, crank {'sol' if crank_side == LEFT else 'sağ'}"
    return pilot, description
