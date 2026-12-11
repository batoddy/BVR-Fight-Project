"""2. aşama, atış menzili: kırmızı maviyi kovalar; füzesi yok, mavinin füzesi gelince savunur, sonra geri döner.
Davranış: KIRMIZI_PILOT.md (normal pilotun füzesiz hâli)."""
from bvr_pilots.maneuvers import Notch, Out
from bvr_pilots.pilots import NormalPilot

DEFENSE_TIME_BAND_S = (10.0, 18.0)   # gerçekçi BVR savunma penceresi (Seçenek B)
NOTCH_SHARE = 0.4                    # %40 notch, %25 out, %35 drag
OUT_SHARE = 0.25


# Normal düşmanın füzesiz hâli: atış oranı ve pump kullanılmaz (füzesi yok). Savunma türü ve zamanı her gelen füzede rastgele.
def enemy_pilot(rng, exam_flight_index=None):
    pilot = NormalPilot(rng, fire_fraction_band=(1.0, 1.0), defense_time_band_s=DEFENSE_TIME_BAND_S,
                        notch_share=NOTCH_SHARE, press_share=0.0, out_share=OUT_SHARE,
                        mar_nm=0.0, abort_on_winchester=False)
    defense_name = "notch" if isinstance(pilot.defense, Notch) else ("out" if isinstance(pilot.defense, Out) else "drag")
    description = f"ilk savunma {defense_name} {pilot.defense_time_s:.0f} s"
    return pilot, description
