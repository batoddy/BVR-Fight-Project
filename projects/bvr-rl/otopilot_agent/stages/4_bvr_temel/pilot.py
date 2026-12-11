"""4. aşama, BVR temel (köprü): orta seviye NormalPilot.
- 2-3 füze (tek füzeyi bekleyip dibine yürüme açığı yok)
- Erken/orta atış (0.50-0.75 Rmax): mavi beklerse kırmızı ilk atar
- Geç savunma (6-11 s) ve double_shot=False: mavinin 0.55-0.70 Rmax BVR ilk atışı + crank'i yüksek başarıyla düşürür."""
from bvr_pilots.maneuvers import Notch, Out
from bvr_pilots.pilots import NormalPilot, WarningDefense

FIRE_FRACTION_BAND = (0.50, 0.75)    # baskı kurar, 0.35 pusu kurmaz
# Uyarıya dayalı geç savunma: çoğunlukla pitbull'da (MAW) ve gecikmeli; mavinin füzeleri daha çok vurur, atış
# ödüllendirilir (ateş kararı çökmesin). Paylar ve bantlar tasarım seçimi.
WARNING_DEFENSE = WarningDefense(maw_share=0.8, mlw_delay_band_s=(0.0, 5.0), maw_delay_band_s=(2.0, 6.0))
NOTCH_SHARE = 0.4                    # %40 notch, %25 out, %35 drag
OUT_SHARE = 0.25
PRESS_SHARE = 0.3


def enemy_pilot(rng, exam_flight_index=None):
    pilot = NormalPilot(rng, FIRE_FRACTION_BAND, None, NOTCH_SHARE, PRESS_SHARE,
                        out_share=OUT_SHARE, double_shot=False, mar_nm=12.0, fire_ata_limit_deg=25.0,
                        abort_on_winchester=True, warning_defense=WARNING_DEFENSE)
    defense_name = "notch" if isinstance(pilot.defense, Notch) else ("out" if isinstance(pilot.defense, Out) else "drag")
    description = f"temel Rmax %{pilot.fire_fraction * 100:.0f}, {defense_name}, MAW %{WARNING_DEFENSE.maw_share * 100:.0f}"
    return pilot, description
