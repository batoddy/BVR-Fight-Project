"""4. aşama, rastgele atan düşman: kırmızı maviyi kovalar, rastgele bir menzilde bir kez atar, crank'le güdümler."""
from otopilot_agent.maneuvers import Crank, Pursuit
from otopilot_agent.pilots import ManeuverPilot, ShooterPilot

FIRE_RANGE_BAND_NM = (10.0, 60.0)   # burun buruna Rmax ≈ 51 NM: 51-60 NM'lik atış menzil dışı (kolay)


# Atış menzili her bölümde bandından rastgele.
def enemy_pilot(rng):
    fire_range_nm = float(rng.uniform(*FIRE_RANGE_BAND_NM))
    pilot = ShooterPilot(fire_range_nm, before_fire=ManeuverPilot(Pursuit("pure")), after_fire=ManeuverPilot(Crank()))
    description = f"{fire_range_nm:.0f} NM'de atar"
    return pilot, description
