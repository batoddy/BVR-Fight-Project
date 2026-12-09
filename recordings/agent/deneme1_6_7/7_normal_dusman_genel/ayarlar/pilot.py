"""7. aşama, normal düşman, rastgele geometri: kırmızı yaklaşır, Rmax'ının %f'sinde atar, crank'le füzesini destekler,
mavinin füzesi T saniyeye gelince notch ya da drag yapar, tehdit geçince recommit."""
from otopilot_agent.maneuvers import LEFT, RIGHT, Drag, Notch
from otopilot_agent.pilots import NormalPilot

FIRE_FRACTION_BAND = (0.5, 0.9)      # atış felsefesi: Rmax'ın bu oranında atar (Dantas 2022 yaklaşımı)
DEFENSE_TIME_BAND_S = (20.0, 40.0)   # mavinin füzesinin varmasına bu kadar kala savunur (tasarım tercihi, kaynaksız)


# Normal düşman. Atış oranı, savunma türü ve zamanı, crank tarafı her bölümde rastgele: ajan tek bir düşmanı ezberlemez.
def enemy_pilot(rng):
    fire_fraction = float(rng.uniform(*FIRE_FRACTION_BAND))
    is_notch = (rng.random() < 0.5)
    defense_time_s = float(rng.uniform(*DEFENSE_TIME_BAND_S))
    pilot = NormalPilot(fire_fraction=fire_fraction, defense=Notch() if is_notch else Drag(), defense_time_s=defense_time_s,
                        crank_side=LEFT if (rng.random() < 0.5) else RIGHT)
    description = f"Rmax %{fire_fraction * 100:.0f}, {'notch' if is_notch else 'drag'} {defense_time_s:.0f} s"
    return pilot, description
