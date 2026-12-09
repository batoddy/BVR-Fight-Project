"""3. aşama, savunma: kırmızı ilk tick'te atar, sonra crank'le füzesini güdümler."""
import math

from otopilot_agent.maneuvers import LEFT, RIGHT, Crank, Pursuit
from otopilot_agent.pilots import ManeuverPilot, ShooterPilot


# Atış menzili sonsuz: ilk tick'te atar. Crank tarafı her bölümde rastgele.
def enemy_pilot(rng):
    crank_side = LEFT if (rng.random() < 0.5) else RIGHT
    pilot = ShooterPilot(math.inf, before_fire=ManeuverPilot(Pursuit("pure")), after_fire=ManeuverPilot(Crank(crank_side)))
    description = f"hemen atar, crank {'sol' if crank_side == LEFT else 'sağ'}"
    return pilot, description
