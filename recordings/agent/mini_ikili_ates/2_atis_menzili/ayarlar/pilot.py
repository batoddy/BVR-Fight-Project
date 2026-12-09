"""2. aşama, atış menzili: kırmızı maviyi kovalar; füzesi yok, mavinin füzesi gelince savunur, sonra geri döner.
Davranış: KIRMIZI_PILOT.md (normal pilotun füzesiz hâli)."""
from otopilot_agent.maneuvers import Notch
from otopilot_agent.pilots import NormalPilot

DEFENSE_TIME_BAND_S = (20.0, 40.0)   # mavinin füzesinin varmasına bu kadar kala savunur (tasarım tercihi, kaynaksız)
NOTCH_SHARE = 0.5                    # savunmanın notch olma olasılığı (kalanı drag)


# Normal düşmanın füzesiz hâli: atış oranı ve pump kullanılmaz (füzesi yok). Savunma türü ve zamanı her gelen füzede rastgele.
def enemy_pilot(rng):
    pilot = NormalPilot(rng, fire_fraction_band=(1.0, 1.0), defense_time_band_s=DEFENSE_TIME_BAND_S,
                        notch_share=NOTCH_SHARE, press_share=0.0)
    description = f"ilk savunma {'notch' if isinstance(pilot.defense, Notch) else 'drag'} {pilot.defense_time_s:.0f} s"
    return pilot, description
