"""Uçak ve gaz sabitleri: C++ model/profiles/aircraft_profiles.hpp (F16 satırı) ve model/flight_command.hpp (throttle::).
Kaynaklar (aircraft_profiles.hpp'deki notlar):
  max_g, radar menzili ve gimbal: açık kaynak (F-16C Block 50/52, AN/APG-68)
  out_g: yaklaşık simülasyon ayarı, ölçülmüş performans verisi değil
  crank_gimbal_offset_deg: kaynaksız, geçici (eski Crank::OFFSET_DEG)
"""
from dataclasses import dataclass

THROTTLE_IDLE = 0.1        # rölanti. Gaz 0..1; F-16 modeli ×2 uygular: 0.5 askeri güç, üstü art yakıcı
THROTTLE_CRANK = 0.40
THROTTLE_DEFAULT = 0.45    # seyir: askeri gücün biraz altı
THROTTLE_MRT = 0.5         # askeri güç: art yakıcısız en yüksek
THROTTLE_MAX = 1.0         # tam art yakıcı


@dataclass(frozen=True)
class AircraftProfile:
    type: str
    max_g: float                      # g, yapısal sınır: komuttaki g_limit bunu aşamaz
    radar_range_nm: float
    radar_gimbal_deg: float           # yarım açı: burundan sağa ve sola (60 = ±60)
    crank_gimbal_offset_deg: float    # crank'te düşman gimbal sınırının bu kadar içinde tutulur
    out_g: float                      # out, drag ve recommit dönüşünün g'si
    recommit_fire_ata_deg: float      # recommit'te atışın yapıldığı ATA

    @property
    def crank_ata_deg(self):
        crank_ata = self.radar_gimbal_deg - self.crank_gimbal_offset_deg   # engagement::crank_ata_deg
        return crank_ata


F16 = AircraftProfile(type="F16", max_g=9.0, radar_range_nm=200.0, radar_gimbal_deg=60.0,
                      crank_gimbal_offset_deg=3.0, out_g=6.0, recommit_fire_ata_deg=30.0)
PROFILES = {F16.type: F16}


def aircraft_profile(aircraft_type):
    if (aircraft_type not in PROFILES):
        raise ValueError(f"Bilinmeyen uçak tipi: {aircraft_type} (profiles.py'ye ekle)")
    profile = PROFILES[aircraft_type]
    return profile
