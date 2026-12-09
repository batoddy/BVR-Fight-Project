"""5. aşama, tek füzeli normal düşman: 6. aşamanın kırmızısı, tek füzeyle. Yaklaşır, atar, pitbull'a kadar crank'le
destekler, sonra pump ya da baskı; mavinin füzesine notch ya da drag, sonra recommit (füzesi yok, kovalar).
Davranış: KIRMIZI_PILOT.md."""
from otopilot_agent.maneuvers import Notch
from otopilot_agent.pilots import NormalPilot

FIRE_FRACTION_BAND = (0.5, 0.9)      # atış felsefesi: Rmax'ın bu oranında atar (Dantas 2022 yaklaşımı)
DEFENSE_TIME_BAND_S = (20.0, 40.0)   # mavinin füzesinin varmasına bu kadar kala savunur (tasarım tercihi, kaynaksız)
NOTCH_SHARE = 0.5                    # savunmanın notch olma olasılığı (kalanı drag)
PRESS_SHARE = 0.3                    # pitbull'da pump yerine baskıya devam etme olasılığı


# Normal düşman, tek füze (scenario.yaml). Atış oranı, crank tarafı, savunma ve pump/baskı rastgele (6. aşamayla aynı).
def enemy_pilot(rng):
    pilot = NormalPilot(rng, FIRE_FRACTION_BAND, DEFENSE_TIME_BAND_S, NOTCH_SHARE, PRESS_SHARE)
    description = (f"atış Rmax %{pilot.fire_fraction * 100:.0f},"
                   f" ilk savunma {'notch' if isinstance(pilot.defense, Notch) else 'drag'} {pilot.defense_time_s:.0f} s")
    return pilot, description
