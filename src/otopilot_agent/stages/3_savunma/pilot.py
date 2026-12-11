"""3. aşama, savunma: kırmızı ilk tick'te atar, pitbull'a kadar crank'le füzesini güdümler, sonra recommit ile yaklaşır
(pump'ta kaçıp vurulamama çelişkisi kaldırıldı: ajan hem savunmayı hem karşı atışla düşürmeyi birlikte öğrenir)."""
import math

from bvr_pilots.maneuvers import LEFT, RIGHT, Pursuit, RecommitPursuit
from bvr_pilots.pilots import AfterLaunchPilot, ManeuverPilot, ShooterPilot


# Atış menzili sonsuz: ilk tick'te atar. Crank tarafı her bölümde rastgele. Füze bitince recommit ile baskıya döner.
def enemy_pilot(rng, exam_flight_index=None):
    crank_side = LEFT if (rng.random() < 0.5) else RIGHT
    pilot = ShooterPilot(math.inf, before_fire=ManeuverPilot(Pursuit("pure")),
                         after_fire=AfterLaunchPilot(crank_side, after_missile=RecommitPursuit()))
    description = f"hemen atar, crank {'sol' if crank_side == LEFT else 'sağ'}, sonra recommit"
    return pilot, description
