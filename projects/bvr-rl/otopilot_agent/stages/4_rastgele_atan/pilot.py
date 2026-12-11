"""4. aşama, rastgele atan düşman: kırmızı maviyi kovalar, rastgele bir menzilde bir kez atar, pitbull'a kadar crank'le
güdümler, sonra füzesi bitene kadar pump, füzesi bitince recommit. Davranış: KIRMIZI_PILOT.md."""
from bvr_pilots.maneuvers import LEFT, RIGHT, Pursuit, RecommitPursuit
from bvr_pilots.pilots import AfterLaunchPilot, ManeuverPilot, ShooterPilot

FIRE_RANGE_BAND_NM = (10.0, 60.0)   # burun buruna Rmax ≈ 51 NM: 51-60 NM'lik atış menzil dışı (kolay)


# Atış menzili ve crank tarafı her bölümde rastgele (tek atış).
def enemy_pilot(rng, exam_flight_index=None):
    fire_range_nm = float(rng.uniform(*FIRE_RANGE_BAND_NM))
    crank_side = LEFT if (rng.random() < 0.5) else RIGHT
    pilot = ShooterPilot(fire_range_nm, before_fire=ManeuverPilot(Pursuit("pure")),
                         after_fire=AfterLaunchPilot(crank_side, after_missile=RecommitPursuit()))
    description = f"{fire_range_nm:.0f} NM'de atar"
    return pilot, description
