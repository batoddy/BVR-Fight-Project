"""Bir uçağın bölüm boyunca dünya görüntüsü: C++ model/picture.hpp + world.cpp'nin geometri kısmının karşılığı.
Her tick update(paket) ile güncellenir. Füze yuvaları tickler arasında hafıza tutar:
  own_missiles   : yuva = kendi silah slotum (paketteki weapons listesi slot sıralı)
  enemy_missiles : yuva = bana atılan k'ıncı görülen füze (missile_id yuvaya bağlamak için; ajana gitmez)
Yuva sayısı sabit (max_missile_slots): gözlem boyu senaryodan bağımsız kalır.
"""
from dataclasses import dataclass

from bvr_pilots import geometry
from bvr_pilots.geometry import Kinematics
from bvr_pilots.profiles import aircraft_profile


@dataclass
class OwnMissile:
    slot: int
    state: str = "none"              # none (bu slotta füze yok) / ready / in_flight / ended
    guidance_mode: str = "none"      # none / datalink / inertial / seeker
    is_pitbull: bool = False
    flight_time_s: float = 0.0
    target_id: str | None = None
    outcome: str | None = None       # hit / lost (ended olunca)
    kinematics: Kinematics | None = None
    has_lost_datalink: bool = False  # pitbull'dan önce datalink'ten ataletsel güdüme düştü mü (bir kez olunca kalır)


@dataclass
class EnemyMissile:
    slot: int
    missile_id: str | None = None    # sim kimliği, örn. red/missile/0
    state: str = "unseen"            # unseen / in_flight / ended (uyarı listesinden düştü: isabet ya da kayıp)
    is_active: bool = False          # pitbull: kendi arayıcısıyla güdülüyor
    flight_time_s: float = 0.0
    kinematics: Kinematics | None = None
    acceleration_kt_s: float = 0.0   # hız değişimi (iki tick arası hız farkı / süre); + hızlanıyor (motor yanıyor)
    previous_speed_kt: float = 0.0   # bir önceki tick'teki hız: ivme için hafıza
    outcome: str | None = None       # hit / lost (ended olunca): bana isabet etti mi


class Picture:
    # aircraft_types: {uçak id: tip}, senaryodan. Düşmanın profili (radar gimbal'i) buradan bulunur.
    def __init__(self, max_missile_slots, aircraft_types):
        self.max_missile_slots = max_missile_slots
        self.aircraft_types = aircraft_types
        self.own_id = None
        self.profile = None                # AircraftProfile: paketteki uçak tipinden (C++'ta hello'daki tip)
        self.own = None                    # Kinematics
        self.health = 1
        self.load_factor_g = 1.0           # paketten: yediğim g (JSBSim gövde normal yükü)
        self.turn_rate_dps = 0.0           # paketten: heading değişim hızı, + sağa
        self.longitudinal_accel_g = 0.0    # paketten: gövde ekseni boyunca ivme, g
        self.fuel_kg = 0.0                 # paketten: kalan yakıt, kg
        self.initial_fuel_kg = None        # ilk paketteki başlangıç yakıtı, kg (yakıt oranı için)
        self.time_s = None                 # son paketin zamanı: füze ivmesinin süre farkı için
        self.applied_command = None        # sim'in son uyguladığı komut (paket biçimi, SI); manevralar buradan başlar
        self.events = []                   # son step'in olayları
        self.enemy_id = None
        self.enemy = None                  # Kinematics; görülmüyorsa None
        self.enemy_tracked = False         # hedef şu an izleniyor ve hayatta mı (contacts → tracked)
        self.enemy_profile = None          # AircraftProfile: düşmanın tipinden
        self.range_2d_nm = 0.0             # aşağıdaki alanlar world.cpp compute_picture ile aynı
        self.range_3d_nm = 0.0
        self.bearing_deg = 0.0
        self.ata_deg = 0.0
        self.ta_deg = 0.0
        self.los_nm = (0.0, 0.0, 0.0)
        self.closure_kt = 0.0
        self.enemy_closure_kt = 0.0
        self.los_rate_deg_s = 0.0
        self.enemy_velocity_ned_kt = (0.0, 0.0, 0.0)
        self.own_missiles = [OwnMissile(slot) for slot in range(max_missile_slots)]
        self.enemy_missiles = [EnemyMissile(slot) for slot in range(max_missile_slots)]
        self.escape_missile_id = None      # pilotun kaçtığı füze (NormalPilot her tick seçer); None: en kısa TTI'li füze
        self.combat_altitude_ft = None     # savaş irtifası: ilk paketteki irtifa (manevralar out dışında buraya döner)

    @property
    def has_enemy(self):
        return (self.enemy is not None)

    @property
    def primary_threat(self):
        """Manevraların kaçtığı füze: pilot seçtiyse o (uçuştaysa), yoksa uçuştakiler içinde bana varmasına en az süre kalan.
        Uçuşta füze yoksa None."""
        in_flight = [missile for missile in self.enemy_missiles if missile.state == "in_flight"]
        chosen = [missile for missile in in_flight if (missile.missile_id == self.escape_missile_id)]
        threat = min(in_flight, key=lambda missile: geometry.time_to_impact_s(self.own, missile.kinematics), default=None)
        if (chosen):
            threat = chosen[0]
        return threat

    @property
    def fuel_fraction(self):
        """Kalan yakıt oranı (0..1); başlangıç yakıtı bilinmiyorsa 1.0."""
        if (self.initial_fuel_kg is None or self.initial_fuel_kg <= 0.0):
            return 1.0
        return max(0.0, min(self.fuel_kg / self.initial_fuel_kg, 1.0))

    # Her tick koşucu çağırır. time_s: bu paketin zamanı (füze ivmesi iki tick arasındaki farktan hesaplanır).
    def update(self, packet, time_s):
        previous_time_s = self.time_s
        self.time_s = time_s
        own = packet["own"]
        self.own_id = own["id"]
        self.profile = aircraft_profile(own["type"])
        self.own = Kinematics.from_packet(own["kinematics"])
        if (self.combat_altitude_ft is None):
            self.combat_altitude_ft = self.own.altitude_ft
        self.health = own["health"]
        self.load_factor_g = own["load_factor_g"]
        self.turn_rate_dps = own["turn_rate_dps"]
        self.longitudinal_accel_g = own["longitudinal_accel_g"]
        self.fuel_kg = float(own.get("fuel_kg", 0.0))
        if (self.initial_fuel_kg is None and self.fuel_kg > 0.0):
            self.initial_fuel_kg = self.fuel_kg
        self.applied_command = own["applied_command"]
        self.events = packet["events"]
        self._update_enemy(packet["contacts"])
        self._update_own_missiles(packet["weapons"])
        self._update_enemy_missiles(packet["warnings"], previous_time_s)

    def _update_enemy(self, contacts):
        """1v1: ilk iz düşmandır. Sensörsüz kipte iz gerçek konumdur; hedef ölünce tracked=False olur."""
        self.enemy = None
        self.enemy_tracked = False
        if (contacts):
            contact = contacts[0]
            self.enemy_id = contact["id"]
            self.enemy_tracked = bool(contact.get("tracked", True))
            self.enemy_profile = aircraft_profile(self.aircraft_types[self.enemy_id])
            self.enemy = Kinematics.from_packet(contact["kinematics"])
            self.range_2d_nm = geometry.range_2d_nm(self.own, self.enemy)
            self.range_3d_nm = geometry.range_3d_nm(self.own, self.enemy)
            self.bearing_deg = geometry.bearing_deg(self.own, self.enemy)
            self.ata_deg = geometry.ata_deg(self.own, self.enemy)
            self.ta_deg = geometry.ta_deg(self.own, self.enemy)
            self.los_nm = geometry.los_nm(self.own, self.enemy)
            self.closure_kt = geometry.closure_kt(self.own, self.enemy)
            self.enemy_closure_kt = geometry.other_closure_kt(self.own, self.enemy)
            self.los_rate_deg_s = geometry.los_rate_deg_s(self.own, self.enemy)
            self.enemy_velocity_ned_kt = self.enemy.velocity_ned_kt

    def _update_own_missiles(self, weapons):
        if (len(weapons) > self.max_missile_slots):
            raise ValueError(f"{self.own_id}: {len(weapons)} füze var, yuva sınırı {self.max_missile_slots} (config max_missile_slots).")
        for weapon in weapons:
            missile = self.own_missiles[weapon["slot"]]
            previous_guidance_mode = missile.guidance_mode
            missile.state = weapon["state"]
            missile.guidance_mode = weapon["guidance_mode"]
            missile.is_pitbull = weapon["is_pitbull"]
            missile.flight_time_s = weapon["flight_time_s"] or 0.0      # hazırken None
            missile.target_id = weapon["target_id"]
            missile.outcome = weapon["outcome"]
            missile.kinematics = Kinematics.from_packet(weapon["kinematics"]) if weapon["kinematics"] else None
            is_datalink_lost = (previous_guidance_mode == "datalink" and missile.guidance_mode == "inertial")
            missile.has_lost_datalink = (missile.has_lost_datalink or is_datalink_lost)

    # Uyarıdaki füzeyi kendi yuvasına yaz; ilk kez görülen ilk boş yuvaya girer. Listeden düşen uçuştaki füze biter.
    # Füze ivmesi: füze bir önceki tick'te de uçuştaysa hız farkı / süre; ilk görüldüğü tick'te 0.
    # Biten füzenin sonucu: aynı pakette onun hit_received olayı varsa hit, yoksa lost (ıskaladı).
    def _update_enemy_missiles(self, warnings, previous_time_s):
        warned_ids = {warning["missile_id"] for warning in warnings}
        for warning in warnings:
            missile = self._enemy_slot_for(warning["missile_id"])
            was_in_flight = (missile.state == "in_flight")
            missile.state = "in_flight"
            missile.is_active = warning["is_active"]
            missile.flight_time_s = warning["flight_time_s"]
            missile.kinematics = Kinematics.from_packet(warning["kinematics"])
            speed_kt = geometry.speed_kt(missile.kinematics)
            missile.acceleration_kt_s = 0.0
            if (was_in_flight and previous_time_s is not None and self.time_s > previous_time_s):
                missile.acceleration_kt_s = (speed_kt - missile.previous_speed_kt) / (self.time_s - previous_time_s)
            missile.previous_speed_kt = speed_kt
        hit_missile_ids = {event["missile_id"] for event in self.events if event["type"] == "hit_received"}
        for missile in self.enemy_missiles:
            if (missile.state == "in_flight" and missile.missile_id not in warned_ids):
                missile.state = "ended"
                missile.outcome = "hit" if (missile.missile_id in hit_missile_ids) else "lost"

    def _enemy_slot_for(self, missile_id):
        known = [missile for missile in self.enemy_missiles if missile.missile_id == missile_id]
        unseen = [missile for missile in self.enemy_missiles if missile.state == "unseen"]
        if (not known and not unseen):
            raise ValueError(f"{self.own_id}: düşman füzesi için boş yuva yok (config max_missile_slots).")
        slot_missile = known[0] if known else unseen[0]
        slot_missile.missile_id = missile_id
        return slot_missile
