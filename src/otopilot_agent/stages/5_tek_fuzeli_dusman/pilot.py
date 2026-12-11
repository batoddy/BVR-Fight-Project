"""5. aşama, tek füzeli normal düşman: 6. aşamanın kırmızısı, tek füzeyle. Yaklaşır, atar, pitbull'a kadar crank'le
destekler, sonra pump ya da baskı; mavinin füzesine notch/drag/out, sonra recommit."""
from bvr_pilots.maneuvers import Notch, Out
from bvr_pilots.pilots import NormalPilot

FIRE_FRACTION_BAND = (0.40, 0.85)    # atış felsefesi: Rmax'ın bu oranında atar
DEFENSE_TIME_BAND_S = (10.0, 18.0)   # gerçekçi BVR savunma penceresi (Seçenek B)
NOTCH_SHARE = 0.4                    # %40 notch, %30 out, %30 drag
OUT_SHARE = 0.3
PRESS_SHARE = 0.4                    # pitbull'da pump yerine baskıya devam etme olasılığı


# Normal düşman, tek füze (scenario.yaml). Tek füzeli geçiş aşaması olduğu için winchester→out kapalı.
def enemy_pilot(rng, exam_flight_index=None):
    pilot = NormalPilot(rng, FIRE_FRACTION_BAND, DEFENSE_TIME_BAND_S, NOTCH_SHARE, PRESS_SHARE,
                        out_share=OUT_SHARE, double_shot=True, mar_nm=12.0, fire_ata_limit_deg=25.0,
                        abort_on_winchester=False)
    defense_name = "notch" if isinstance(pilot.defense, Notch) else ("out" if isinstance(pilot.defense, Out) else "drag")
    description = f"atış Rmax %{pilot.fire_fraction * 100:.0f}, ilk savunma {defense_name} {pilot.defense_time_s:.0f} s"
    return pilot, description
