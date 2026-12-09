"""6. aşama, normal düşman: kırmızı yaklaşır, atar, pitbull'a kadar crank'le destekler, sonra pump ya da baskı;
mavinin füzesine notch ya da drag, sonra recommit ve yeniden atış (2-3 füze).
Davranış: KIRMIZI_PILOT.md."""
from otopilot_agent.maneuvers import Notch
from otopilot_agent.pilots import NormalPilot

FIRE_FRACTION_BAND = (0.5, 0.9)      # atış felsefesi: Rmax'ın bu oranında atar (Dantas 2022 yaklaşımı); her atışta yeniden seçilir
DEFENSE_TIME_BAND_S = (20.0, 40.0)   # mavinin füzesinin varmasına bu kadar kala savunur (tasarım tercihi, kaynaksız)
NOTCH_SHARE = 0.5                    # savunmanın notch olma olasılığı (kalanı drag)
PRESS_SHARE = 0.3                    # pitbull'da pump yerine baskıya devam etme olasılığı


# Normal düşman. Atış oranı ve crank tarafı her atışta, savunma her gelen füzede, pump/baskı her pitbull'da rastgele:
# ajan tek bir düşmanı ezberlemez. Füze sayısı episode.yaml enemy_missiles'tan.
def enemy_pilot(rng):
    pilot = NormalPilot(rng, FIRE_FRACTION_BAND, DEFENSE_TIME_BAND_S, NOTCH_SHARE, PRESS_SHARE)
    description = (f"ilk atış Rmax %{pilot.fire_fraction * 100:.0f},"
                   f" ilk savunma {'notch' if isinstance(pilot.defense, Notch) else 'drag'} {pilot.defense_time_s:.0f} s")
    return pilot, description
