"""5. aşama, akıllı atan düşman: kırmızı kendi Rmax'ının %f'sinde atar, crank'le güdümler; mavinin füzesinden kaçmaz."""
from otopilot_agent.maneuvers import LEFT, RIGHT
from otopilot_agent.pilots import NormalPilot

FIRE_FRACTION_BAND = (0.5, 0.9)   # atış felsefesi: Rmax'ın bu oranında atar (Dantas 2022 yaklaşımı)


# Normal düşmanın savunmasız hâli. Atış oranı ve crank tarafı her bölümde rastgele.
def enemy_pilot(rng):
    fire_fraction = float(rng.uniform(*FIRE_FRACTION_BAND))
    pilot = NormalPilot(fire_fraction=fire_fraction, defense=None, defense_time_s=0.0,
                        crank_side=LEFT if (rng.random() < 0.5) else RIGHT)
    description = f"Rmax %{fire_fraction * 100:.0f}"
    return pilot, description
