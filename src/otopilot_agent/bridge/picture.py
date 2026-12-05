"""Bir uçağın bölüm boyunca dünya görüntüsü: C++ model/picture.hpp + world.cpp'nin geometri kısmının karşılığı.
Her tick update(paket) ile güncellenir. Füze yuvaları tickler arasında hafıza tutar:
  own_missiles   : yuva = kendi silah slotum (paketteki weapons listesi slot sıralı)
  enemy_missiles : yuva = bana atılan k'ıncı görülen füze (missile_id yuvaya bağlamak için; ajana gitmez)
Yuva sayısı sabit (max_missile_slots): gözlem boyu senaryodan bağımsız kalır.
"""
from dataclasses import dataclass

from otopilot_agent.bridge import geometry
from otopilot_agent.bridge.geometry import Kinematics
from otopilot_agent.bridge.profiles import aircraft_profile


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


@dataclass
class EnemyMissile:
    slot: int
    missile_id: str | None = None    # sim kimliği, örn. red/missile/0
    state: str = "unseen"            # unseen / in_flight / ended (uyarı listesinden düştü: isabet ya da kayıp)
    is_active: bool = False          # pitbull: kendi arayıcısıyla güdülüyor
    flight_time_s: float = 0.0
    kinematics: Kinematics | None = None


class Picture:
    def __init__(self, max_missile_slots):
        self.max_missile_slots = max_missile_slots
        self.own_id = None
        self.profile = None                # AircraftProfile: paketteki uçak tipinden (C++'ta hello'daki tip)
        self.own = None                    # Kinematics
        self.health = 1
        self.applied_command = None        # sim'in son uyguladığı komut (paket biçimi, SI); manevralar buradan başlar
        self.events = []                   # son step'in olayları
        self.enemy_id = None
        self.enemy = None                  # Kinematics; görülmüyorsa None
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

    @property
    def has_enemy(self):
        return (self.enemy is not None)

    @property
    def primary_threat(self):
        """Manevraların kaçtığı füze: uçuştaki ilk yuva. L0'da tek füze var; C++ threats::incoming
        tehlike sıralaması (uçuş tablosuyla) çok füzeli aşamada eklenecek."""
        in_flight = [missile for missile in self.enemy_missiles if missile.state == "in_flight"]
        threat = in_flight[0] if in_flight else None
        return threat

    def update(self, packet):
        own = packet["own"]
        self.own_id = own["id"]
        self.profile = aircraft_profile(own["type"])
        self.own = Kinematics.from_packet(own["kinematics"])
        self.health = own["health"]
        self.applied_command = own["applied_command"]
        self.events = packet["events"]
        self._update_enemy(packet["contacts"])
        self._update_own_missiles(packet["weapons"])
        self._update_enemy_missiles(packet["warnings"])

    def _update_enemy(self, contacts):
        """1v1: ilk iz düşmandır. Sensörsüz kipte iz gerçek konumdur."""
        self.enemy = None
        if (contacts):
            contact = contacts[0]
            self.enemy_id = contact["id"]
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
            missile.state = weapon["state"]
            missile.guidance_mode = weapon["guidance_mode"]
            missile.is_pitbull = weapon["is_pitbull"]
            missile.flight_time_s = weapon["flight_time_s"] or 0.0      # hazırken None
            missile.target_id = weapon["target_id"]
            missile.outcome = weapon["outcome"]
            missile.kinematics = Kinematics.from_packet(weapon["kinematics"]) if weapon["kinematics"] else None

    def _update_enemy_missiles(self, warnings):
        """Uyarıdaki füzeyi kendi yuvasına yaz; ilk kez görülen ilk boş yuvaya girer. Listeden düşen uçuştaki füze biter."""
        warned_ids = {warning["missile_id"] for warning in warnings}
        for warning in warnings:
            missile = self._enemy_slot_for(warning["missile_id"])
            missile.state = "in_flight"
            missile.is_active = warning["is_active"]
            missile.flight_time_s = warning["flight_time_s"]
            missile.kinematics = Kinematics.from_packet(warning["kinematics"])
        for missile in self.enemy_missiles:
            if (missile.state == "in_flight" and missile.missile_id not in warned_ids):
                missile.state = "ended"                                  # isabet ettiyse hit_received olayı ayrıca gelir

    def _enemy_slot_for(self, missile_id):
        known = [missile for missile in self.enemy_missiles if missile.missile_id == missile_id]
        unseen = [missile for missile in self.enemy_missiles if missile.state == "unseen"]
        if (not known and not unseen):
            raise ValueError(f"{self.own_id}: düşman füzesi için boş yuva yok (config max_missile_slots).")
        slot_missile = known[0] if known else unseen[0]
        slot_missile.missile_id = missile_id
        return slot_missile
