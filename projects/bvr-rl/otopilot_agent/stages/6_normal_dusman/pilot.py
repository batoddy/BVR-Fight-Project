"""6. aşama, normal düşman (v3): atış doktrini her atışta yeniden seçilir (wez / dor / nez), dinamik MAR, pitbull
sonrası 2. atış (double-shot), temiz atış açısı (|ATA| ≤ 25°), füzesi bitince seyir gazıyla çekilme, uyarıya dayalı savunma."""
from bvr_pilots.maneuvers import Notch, Out
from bvr_pilots.pilots import NormalPilot, WarningDefense

# Atış doktrinleri, her atıştan sonra yeniden seçilir (sınavda ilk atışınki sırayla: 24 uçuşta 8/8/8).
#   wez : Rmax'ımın 0.65–0.85'inde baskı atışı;   dor : DOR'uma girince at (sonra MAR'da dön);
#   nez : düşmanın kaçamayacağı mesafenin (NEZ) 1.0–1.2 katına kadar bekle, o sırada MAR'ı yok say (risk alan profil).
# Bantlar tasarım seçimi (kaynak yok); NEZ / DOR / MAR: bridge/engagement.py (C++ engagement.cpp ile aynı hesap).
DOCTRINES = (("wez", (0.65, 0.85)), ("dor", (1.0, 1.0)), ("nez", (1.0, 1.2)))
# Uyarıya dayalı savunma: pilot genelde pitbull'da (MAW) döner, bazen atış uyarısında (MLW) erken. Paylar ve bantlar tasarım seçimi.
WARNING_DEFENSE = WarningDefense(maw_share=0.6, mlw_delay_band_s=(0.0, 5.0), maw_delay_band_s=(0.0, 4.0))
NOTCH_SHARE = 0.4                    # %40 notch, %30 out, %30 drag
OUT_SHARE = 0.3
PRESS_SHARE = 0.5                    # pitbull'da pump yerine baskıya devam etme olasılığı


def normal_enemy(rng, exam_flight_index):
    pilot = NormalPilot(rng, DOCTRINES[0][1], None, NOTCH_SHARE, PRESS_SHARE,
                        out_share=OUT_SHARE, double_shot=True, mar_nm=None, fire_ata_limit_deg=25.0,
                        abort_on_winchester=True, doctrines=DOCTRINES, first_doctrine_index=exam_flight_index,
                        warning_defense=WARNING_DEFENSE)
    defense_name = "notch" if isinstance(pilot.defense, Notch) else ("out" if isinstance(pilot.defense, Out) else "drag")
    description = f"{pilot.doctrine} ×{pilot.fire_fraction:.2f}, {defense_name}"
    return pilot, description


def enemy_pilot(rng, exam_flight_index=None):
    pilot, description = normal_enemy(rng, exam_flight_index)
    return pilot, description
