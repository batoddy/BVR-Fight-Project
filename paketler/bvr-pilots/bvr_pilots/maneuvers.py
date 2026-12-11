"""C++ control/maneuvers/ manevralarının Python karşılığı. Geometri ve sabitler C++ ile aynı; aşağıdaki üç fark dışında.
Manevra yalnız "bu durumda nasıl uçarım" sorusunu cevaplar; hangisinin uçacağını pilot (ajan ya da kural) seçer.
  enter(picture)  : manevraya geçilince bir kez; girişe bağlı hedefleri kilitler
  update(picture) : her tick; son uygulanan komuttan başlayıp yeni komutu döner
  status(picture) : RUNNING / SATISFIED (istenen koşul şu an sağlanıyor) / DONE (kendi hedefine ulaştı)
Taraf: C++ ManeuverSide gibi uçağın döndüğü taraf. side=None: C++'taki otomatik seçim; LEFT/RIGHT: zorlanır (ajan için).
Drag ve Notch bana gelen ana füzeden kaçar (picture.primary_threat); füze yoksa düşman uçaktan.

C++'tan farklar (RL ajanı ve kırmızı birlikte kullanır):
  savaş irtifası : out dışındaki manevralar girişteki irtifa yerine savaş irtifasını (picture.combat_altitude_ft, bölümün
                   başlangıç irtifası) tutar. Out yine alçalır; ondan sonraki manevra uçağı geri tırmandırır.
                   C++'ta her manevra girişteki irtifayı kilitler: out'tan sonra irtifa hiç geri gelmez.
  gaz            : art yakıcı yok: bütün manevralar askeri güç (0.50), winchester çekilmesi seyir gazı (0.45).
                   C++'ta seyir gazı (0.45), out ve recommit dönüşte art yakıcı.
  g sınırları    : crank 2 g (C++: 3 g), out, drag ve recommit 4 g (C++: out_g 6 g); askeri güçte 2 g her irtifada hızı korur.
  Turn           : ajana özgü sürekli dönüş (C++'ta yok); RecommitPursuit ve Pump da Python'a özgü.
"""
import math

from bvr_pilots import geometry
from bvr_pilots.geometry import wrap_180, wrap_360
from bvr_pilots.profiles import THROTTLE_DEFAULT, THROTTLE_MRT

METERS_PER_FOOT = 0.3048

RUNNING = "running"
SATISFIED = "satisfied"
DONE = "done"
LEFT = "left"
RIGHT = "right"


class FlightCommand:
    """C++ model/flight_command.hpp, target modu. Birimler C++ ile aynı (derece ±180, ft); sim'e to_sim() ile gider."""

    def __init__(self, heading_deg, altitude_ft, throttle):
        self.heading_deg = wrap_180(heading_deg)
        self.altitude_ft = altitude_ft
        self.throttle = throttle
        self.g_limit = None                                # her tick boş başlar, manevra koyar (state_reader.cpp)

    @classmethod
    def from_applied(cls, applied_command):
        """Sim'in son uyguladığı komut (paket, SI) → C++ birimleri; state_reader.cpp read_flight_command ile aynı."""
        command = cls(applied_command["heading_deg"], applied_command["altitude_m"] / METERS_PER_FOOT,
                      applied_command["throttle"])
        return command

    def set_heading_deg(self, heading_deg):
        self.heading_deg = wrap_180(heading_deg)
        return self

    def set_altitude_ft(self, altitude_ft):
        self.altitude_ft = altitude_ft
        return self

    def set_throttle(self, throttle):
        self.throttle = min(max(throttle, 0.0), 1.0)       # aralık dışı en yakın sınıra
        return self

    def set_g_limit(self, g_limit, max_g):
        self.g_limit = min(g_limit, max_g)                 # profilin yapısal sınırını aşamaz
        return self

    def to_sim(self, aircraft_id):
        """Sim'in target komut biçimi (command_writer.cpp to_json): yön 0..360, irtifa m."""
        sim_command = dict(id=aircraft_id, heading_deg=wrap_360(self.heading_deg),
                           altitude_m=self.altitude_ft * METERS_PER_FOOT, throttle=self.throttle)
        if (self.g_limit is not None):
            sim_command["g_limit"] = self.g_limit
        return sim_command


class Maneuver:
    phase = ""                                             # görüntüleyicide ve kayıtta görünen ad (C++ phase_name)

    def __init__(self):
        self.target_altitude_ft = None

    def enter(self, picture):
        self.target_altitude_ft = combat_altitude_ft(picture)

    def hold_altitude(self, command, picture):
        if (self.target_altitude_ft is None):
            self.target_altitude_ft = combat_altitude_ft(picture)
        command.set_altitude_ft(self.target_altitude_ft)
        return command

    def update(self, picture):
        raise NotImplementedError

    def status(self, picture):
        maneuver_status = RUNNING
        return maneuver_status


# Savaş irtifası: bölümün başlangıç irtifası (Picture ilk pakette saklar); bilinmiyorsa şu anki irtifa.
def combat_altitude_ft(picture):
    altitude_ft = picture.own.altitude_ft
    if (picture.combat_altitude_ft is not None):
        altitude_ft = picture.combat_altitude_ft
    return altitude_ft



class ManeuverRunner:
    """C++ Maneuvers::fly: manevra değiştiyse enter() bir kez, sonra komut."""

    def __init__(self):
        self.active = None

    def fly(self, maneuver, picture):
        if (maneuver is not self.active):
            maneuver.enter(picture)
            self.active = maneuver
        command = maneuver.update(picture)
        return command


def check_side(side, allow_auto=True):
    allowed = (LEFT, RIGHT, None) if allow_auto else (LEFT, RIGHT)
    if (side not in allowed):
        raise ValueError(f"Taraf {allowed} olmalı: {side}")
    return side


def escape_bearing_deg(picture):
    """Kaçılan yön: bana gelen ana füze varsa füze, yoksa düşman uçak (drag.cpp / notch.cpp)."""
    threat = picture.primary_threat
    threat_bearing_deg = picture.bearing_deg
    if (threat is not None):
        threat_bearing_deg = geometry.bearing_deg(picture.own, threat.kinematics)
    return threat_bearing_deg


def escape_ata_deg(picture):
    threat = picture.primary_threat
    threat_ata_deg = picture.ata_deg
    if (threat is not None):
        threat_ata_deg = geometry.ata_deg(picture.own, threat.kinematics)
    return threat_ata_deg


class Hold(Maneuver):
    """hold.cpp: girişteki yönü koru; irtifa savaş irtifası."""
    phase = "HOLD"
    G_LIMIT = 4.0
    ANGLE_TOLERANCE_DEG = 2.0
    ALTITUDE_TOLERANCE_FT = 100.0

    def __init__(self):
        self.target_heading_deg = 0.0
        self.target_altitude_ft = 0.0
        self.has_target = False

    def enter(self, picture):
        self.target_heading_deg = picture.own.heading_deg
        self.target_altitude_ft = combat_altitude_ft(picture)
        self.has_target = True

    def update(self, picture):
        if (not self.has_target):
            self.enter(picture)
        command = FlightCommand.from_applied(picture.applied_command)
        command.set_heading_deg(self.target_heading_deg).set_altitude_ft(self.target_altitude_ft) \
               .set_throttle(THROTTLE_MRT).set_g_limit(self.G_LIMIT, picture.profile.max_g)
        return command

    def status(self, picture):
        heading_error_deg = wrap_180(self.target_heading_deg - picture.own.heading_deg)
        altitude_error_ft = self.target_altitude_ft - picture.own.altitude_ft
        maneuver_status = RUNNING
        if (self.has_target and abs(heading_error_deg) <= self.ANGLE_TOLERANCE_DEG
                and abs(altitude_error_ft) <= self.ALTITUDE_TOLERANCE_FT):
            maneuver_status = SATISFIED
        return maneuver_status


class Out(Maneuver):
    """out.cpp: düşmana kuyruk dön ve alçal; askeri güç (art yakıcı yok; C++'ta dönüşte ve düşman yaklaşırken art yakıcı).
    Ölçüm (sim, Mach 0.9'dan): art yakıcısız out ilk 30 s'de 70–150 kt yavaş, 120 s'de fark 20–50 kt (alçalma hız kazandırır)."""
    phase = "OUT"
    DESCEND_FT = 3300.0                   # out'ta ne kadar alçalınacak
    FLOOR_FT = 10000.0                    # bunun altına indirmez
    DONE_ATA_DEG = 177.0                  # |ATA| bunu geçince düşman arkada
    G_LIMIT = 4.0                         # C++: profilin out_g'si (6 g)

    def __init__(self):
        self.target_altitude_ft = 0.0

    def enter(self, picture):
        entry_ft = picture.own.altitude_ft
        self.target_altitude_ft = min(entry_ft, max(entry_ft - self.DESCEND_FT, self.FLOOR_FT))   # alçal; tabanın altındaysam tırmanmam

    def update(self, picture):
        away_from_enemy_deg = picture.bearing_deg - 180.0
        command = FlightCommand.from_applied(picture.applied_command)
        command.set_heading_deg(away_from_enemy_deg).set_altitude_ft(self.target_altitude_ft) \
               .set_throttle(THROTTLE_MRT).set_g_limit(self.G_LIMIT, picture.profile.max_g)
        return command

    def status(self, picture):
        maneuver_status = RUNNING
        if (abs(picture.ata_deg) > self.DONE_ATA_DEG):
            maneuver_status = DONE
        return maneuver_status


class Commit(Maneuver):
    """commit.cpp: düşmana doğru düz uç; irtifa aynı."""
    phase = "COMMIT"
    G_LIMIT = 4.0
    ANGLE_TOLERANCE_DEG = 2.0

    def update(self, picture):
        command = FlightCommand.from_applied(picture.applied_command)
        self.hold_altitude(command, picture)
        command.set_heading_deg(picture.bearing_deg).set_throttle(THROTTLE_MRT) \
               .set_g_limit(self.G_LIMIT, picture.profile.max_g)
        return command

    def status(self, picture):
        maneuver_status = RUNNING
        if (abs(picture.ata_deg) <= self.ANGLE_TOLERANCE_DEG):
            maneuver_status = SATISFIED
        return maneuver_status


class Recommit(Maneuver):
    """recommit.cpp: atış açısına dön. RIGHT: düşman burnun sağında kalır (ATA +), LEFT: solunda.
    Vardıktan sonra hedef açı TURN_INSIDE_DEG içeriden atış açısına çıkar."""
    phase = "RECOMMIT"
    TURN_INSIDE_DEG = 10.0                # varana kadar atış açısının bu kadar içinde tut
    DONE_TOLERANCE_DEG = 1.0
    G_LIMIT = 4.0                         # mavi ve kırmızı tüm dönüşlerde 4 g ile eşit (C++: out_g 6 g)

    def __init__(self, side=None):
        super().__init__()
        self.forced_side = check_side(side)
        self.side = LEFT
        self.has_reached = False

    def enter(self, picture):
        super().enter(picture)
        auto_side = RIGHT if (picture.ata_deg >= 0.0) else LEFT   # kısa taraf: düşman hangi taraftaysa
        self.side = auto_side if self.forced_side is None else self.forced_side
        self.has_reached = (self.status(picture) == DONE)

    def update(self, picture):
        fire_ata_deg = picture.profile.recommit_fire_ata_deg
        if (self.status(picture) == DONE):
            self.has_reached = True                                 # vardıktan sonra iç açıya geri dönülmez
        target_ata_deg = fire_ata_deg - self.TURN_INSIDE_DEG
        if (self.has_reached):
            target_ata_deg = fire_ata_deg
        heading_deg = picture.bearing_deg + target_ata_deg
        if (self.side == RIGHT):
            heading_deg = picture.bearing_deg - target_ata_deg
        command = FlightCommand.from_applied(picture.applied_command)
        self.hold_altitude(command, picture)
        command.set_heading_deg(heading_deg).set_throttle(THROTTLE_MRT) \
               .set_g_limit(self.G_LIMIT, picture.profile.max_g)
        return command

    def status(self, picture):
        maneuver_status = RUNNING
        if (abs(picture.ata_deg) <= picture.profile.recommit_fire_ata_deg + self.DONE_TOLERANCE_DEG):
            maneuver_status = DONE
        return maneuver_status


class RecommitPursuit(Recommit):
    """Python'a özgü (C++'ta yok): recommit'in sert dönüşü atış açısına varana kadar, vardıktan sonra pure pursuit
    (burun düşmanda). Girişte burun zaten dönükse (|ATA| ≤ 31°) doğrudan pure pursuit ile başlar."""

    def __init__(self, side=None):
        super().__init__(side)
        self.pursuit = Pursuit("pure")

    def enter(self, picture):
        super().enter(picture)
        self.pursuit.enter(picture)

    def update(self, picture):
        if (not self.has_reached and self.status(picture) == DONE):
            self.has_reached = True
        if (self.has_reached):
            return self.pursuit.update(picture)
        return super().update(picture)


class Crank(Maneuver):
    """crank.cpp: düşmanı radar sınırında (crank ATA) tutarak dön. RIGHT: düşman burnun solunda (ATA −), LEFT: sağında.
    Otomatik tarafta düşmanın burnunun karşı tarafına geçince taraf değişir; zorlanmış tarafta değişmez."""
    phase = "CRANK"
    ANGLE_TOLERANCE_DEG = 2.0
    SIDE_SWITCH_TA_DEG = 10.0             # TA karşı tarafa bu kadar geçince taraf değişir
    G_LIMIT = 2.0                         # C++: 3 g. Ölçüm (askeri güç, 60 s): 2 g her irtifada hızı korur (35 bin ft'te Mach 0.97)

    def __init__(self, side=None):
        super().__init__()
        self.forced_side = check_side(side)
        self.side = LEFT

    def enter(self, picture):
        super().enter(picture)
        auto_side = LEFT if (picture.ta_deg >= 0.0) else RIGHT     # düşmanın burnunun sağındaysam sola dönerim
        self.side = auto_side if self.forced_side is None else self.forced_side

    def update(self, picture):
        ta_deg = picture.ta_deg
        is_clearly_left_of_nose = (ta_deg < -self.SIDE_SWITCH_TA_DEG and ta_deg > -(180.0 - self.SIDE_SWITCH_TA_DEG))
        is_clearly_right_of_nose = (ta_deg > self.SIDE_SWITCH_TA_DEG and ta_deg < 180.0 - self.SIDE_SWITCH_TA_DEG)
        if (self.forced_side is None and self.side == LEFT and is_clearly_left_of_nose):
            self.side = RIGHT
        elif (self.forced_side is None and self.side == RIGHT and is_clearly_right_of_nose):
            self.side = LEFT
        limit_deg = picture.profile.crank_ata_deg
        heading_deg = picture.bearing_deg - limit_deg
        if (self.side == RIGHT):
            heading_deg = picture.bearing_deg + limit_deg
        command = FlightCommand.from_applied(picture.applied_command)
        self.hold_altitude(command, picture)
        command.set_heading_deg(heading_deg).set_throttle(THROTTLE_MRT) \
               .set_g_limit(self.G_LIMIT, picture.profile.max_g)
        return command

    def status(self, picture):
        target_ata_deg = picture.profile.crank_ata_deg
        if (self.side == RIGHT):
            target_ata_deg = -target_ata_deg
        angle_error_deg = wrap_180(target_ata_deg - picture.ata_deg)
        is_enemy_in_gimbal = (abs(picture.ata_deg) < picture.profile.radar_gimbal_deg)
        maneuver_status = RUNNING
        if (is_enemy_in_gimbal and abs(angle_error_deg) <= self.ANGLE_TOLERANCE_DEG):
            maneuver_status = SATISFIED
        return maneuver_status


class Beam(Maneuver):
    """beam.cpp: düşman uçağa dik uç. RIGHT: düşman 9 hizamda (ATA −90), LEFT: 3 hizamda (ATA +90)."""
    phase = "BEAM"
    G_LIMIT = 4.0
    ANGLE_TOLERANCE_DEG = 2.0

    def __init__(self, side=None):
        super().__init__()
        self.forced_side = check_side(side)
        self.side = LEFT

    def enter(self, picture):
        super().enter(picture)
        auto_side = LEFT if (picture.ata_deg > 0.0) else RIGHT     # düşman sağımda: sola dönerim
        self.side = auto_side if self.forced_side is None else self.forced_side

    def update(self, picture):
        beam_heading_deg = picture.bearing_deg + 90.0
        if (self.side == LEFT):
            beam_heading_deg = picture.bearing_deg - 90.0
        command = FlightCommand.from_applied(picture.applied_command)
        self.hold_altitude(command, picture)
        command.set_heading_deg(beam_heading_deg).set_throttle(THROTTLE_MRT) \
               .set_g_limit(self.G_LIMIT, picture.profile.max_g)
        return command

    def status(self, picture):
        target_ata_deg = 90.0 if self.side == LEFT else -90.0
        maneuver_status = RUNNING
        if (abs(wrap_180(target_ata_deg - picture.ata_deg)) <= self.ANGLE_TOLERANCE_DEG):
            maneuver_status = SATISFIED
        return maneuver_status


class Notch(Maneuver):
    """notch.cpp: tehdide dik uç. Otomatik: tehdit hangi taraftaysa orada kalır (her tick).
    Zorlanmış taraf Beam ile aynı anlamda: RIGHT tehdit 9 hizamda (ATA −90), LEFT 3 hizamda (ATA +90)."""
    phase = "NOTCH"
    G_LIMIT = 4.0
    ANGLE_TOLERANCE_DEG = 2.0

    def __init__(self, side=None):
        super().__init__()
        self.forced_side = check_side(side)

    def update(self, picture):
        auto_side = LEFT if (escape_ata_deg(picture) > 0.0) else RIGHT   # tehdit sağımda kalsın / solumda kalsın
        side = auto_side if self.forced_side is None else self.forced_side
        notch_heading_deg = escape_bearing_deg(picture) + 90.0
        if (side == LEFT):
            notch_heading_deg = escape_bearing_deg(picture) - 90.0
        command = FlightCommand.from_applied(picture.applied_command)
        self.hold_altitude(command, picture)
        command.set_heading_deg(notch_heading_deg).set_throttle(THROTTLE_MRT) \
               .set_g_limit(self.G_LIMIT, picture.profile.max_g)
        return command

    def status(self, picture):
        maneuver_status = RUNNING
        if (abs(abs(escape_ata_deg(picture)) - 90.0) <= self.ANGLE_TOLERANCE_DEG):   # tehdit 3 ya da 9 hizamda
            maneuver_status = SATISFIED
        return maneuver_status


class Drag(Maneuver):
    """drag.cpp: tehdide sırt dön; askeri güç (P-1290: drag askeri güçle)."""
    phase = "DRAG"
    G_LIMIT = 4.0                         # C++: profilin out_g'si (6 g)
    ANGLE_TOLERANCE_DEG = 2.0

    def update(self, picture):
        drag_heading_deg = escape_bearing_deg(picture) - 180.0
        command = FlightCommand.from_applied(picture.applied_command)
        self.hold_altitude(command, picture)
        command.set_heading_deg(drag_heading_deg).set_throttle(THROTTLE_MRT) \
               .set_g_limit(self.G_LIMIT, picture.profile.max_g)
        return command

    def status(self, picture):
        maneuver_status = RUNNING
        if (abs(escape_ata_deg(picture)) >= 180.0 - self.ANGLE_TOLERANCE_DEG):   # tehdit 6 hizamda
            maneuver_status = SATISFIED
        return maneuver_status


class Withdraw(Maneuver):
    """Kırmızıya özgü (C++'ta yok): füzesi bitti (winchester), savaştan çekil: düşman uçağa sırt dön, seyir gazıyla (0.45,
    art yakıcısız), savaş irtifasında. Ölçüm (sim, düz uçuş, 240 s): 33 bin ft'te 0.45 gazla 627 kt, askeri güçle 803 kt;
    20 bin ft'te 643 / 718 kt. Kovalayan mavi (askeri güç) yetişir: ajan füzesi biten düşmanın kaçtığını ve kovalanabileceğini öğrenir."""
    phase = "WITHDRAW"
    G_LIMIT = 4.0

    def update(self, picture):
        away_from_enemy_deg = picture.bearing_deg - 180.0
        command = FlightCommand.from_applied(picture.applied_command)
        self.hold_altitude(command, picture)
        command.set_heading_deg(away_from_enemy_deg).set_throttle(THROTTLE_DEFAULT) \
               .set_g_limit(self.G_LIMIT, picture.profile.max_g)
        return command


class Pump(Drag):
    """Kırmızıya özgü (C++'ta yok): füzem pitbull'a girdi, artık desteğe gerek yok → drag gibi sırt dön, menzil aç.
    Kayıtta savunma drag'inden ayrılsın diye ayrı ad taşır (KIRMIZI_PILOT.md)."""
    phase = "PUMP"


class Pursuit(Maneuver):
    """pursuit.cpp: pure burun düşmanda; lag gerisinde; lead önünde; collision LOS hızını sıfırlar."""
    PHASES = {"pure": "PURE_PURSUIT", "lag": "LAG_PURSUIT", "lead": "LEAD_PURSUIT", "collision": "COLLISION"}
    LAG_DEG = 15.0                        # lag'de burnun düşmanın gerisinde kalacağı açı
    LEAD_DEG = 20.0                       # lead'de LOS hareketi yönündeki öncü açı
    KP_S = 10.0                           # collision'da LOS hızını öncü açıya çeviren kazanç (C++: simülasyonda ayarlanacak)
    LOS_RATE_TOLERANCE_DEG_S = 0.1
    G_LIMIT = 4.0
    ANGLE_TOLERANCE_DEG = 2.0

    def __init__(self, mode="pure", throttle=None):
        super().__init__()
        if (mode not in self.PHASES):
            raise ValueError(f"Pursuit modu {tuple(self.PHASES)} olmalı: {mode}")
        self.mode = mode
        self.throttle = throttle                                       # None: askeri güç
        self.phase = self.PHASES[mode]

    def target_heading_deg(self, picture):
        bearing_deg = picture.bearing_deg
        heading_deg = wrap_180(bearing_deg)
        if (self.mode == "collision"):
            base_heading_deg = picture.own.heading_deg
            if (picture.closure_kt <= 0.0):
                base_heading_deg = bearing_deg                        # kapanma yoksa önce hedefe yönel
            heading_deg = wrap_180(base_heading_deg + self.KP_S * picture.los_rate_deg_s)
        else:
            ahead_sign = 0.0                                          # LOS dönmüyorsa lag ve lead de doğrudan hedefe
            if (picture.los_rate_deg_s > 0.0):
                ahead_sign = 1.0
            elif (picture.los_rate_deg_s < 0.0):
                ahead_sign = -1.0
            if (self.mode == "lag"):
                heading_deg = wrap_180(bearing_deg - ahead_sign * self.LAG_DEG)
            elif (self.mode == "lead"):
                heading_deg = wrap_180(bearing_deg + ahead_sign * self.LEAD_DEG)
        return heading_deg

    def update(self, picture):
        heading_deg = self.target_heading_deg(picture)
        throttle = THROTTLE_MRT if (self.throttle is None) else self.throttle
        command = FlightCommand.from_applied(picture.applied_command)
        self.hold_altitude(command, picture)
        command.set_heading_deg(heading_deg).set_throttle(throttle) \
               .set_g_limit(self.G_LIMIT, picture.profile.max_g)
        return command

    def status(self, picture):
        maneuver_status = RUNNING
        if (self.mode == "collision"):
            is_closing = (picture.range_2d_nm > 0.0 and picture.closure_kt > 0.0)
            if (is_closing and abs(picture.los_rate_deg_s) <= self.LOS_RATE_TOLERANCE_DEG_S):
                maneuver_status = SATISFIED
        elif (abs(wrap_180(self.target_heading_deg(picture) - picture.own.heading_deg)) <= self.ANGLE_TOLERANCE_DEG):
            maneuver_status = SATISFIED
        return maneuver_status


class Flank(Maneuver):
    """flank.cpp: düşmanın burnuna göre verilen yan açıda (TA), girişteki yatay menzilde kal."""
    phase = "FLANK"
    G_LIMIT = 4.0
    RESPONSE_S = 20.0                     # yan konum hatasını giderme süresi (C++: simülasyon ayarı)

    def __init__(self, target_ta_deg=50.0, tolerance_deg=3.0):
        super().__init__()
        if (not math.isfinite(target_ta_deg) or not math.isfinite(tolerance_deg) or not 0.0 <= tolerance_deg <= 180.0):
            raise ValueError("Flank açısı sonlu, tolerans 0..180 derece olmalı.")
        self.target_ta_deg = wrap_180(target_ta_deg)
        self.tolerance_deg = tolerance_deg
        self.range_nm = 0.0

    def enter(self, picture):
        super().enter(picture)
        self.range_nm = picture.range_2d_nm

    def update(self, picture):
        heading_deg = geometry.flank_heading_deg(picture.own, picture, self.target_ta_deg, self.range_nm, self.RESPONSE_S)
        command = FlightCommand.from_applied(picture.applied_command)
        self.hold_altitude(command, picture)
        command.set_heading_deg(heading_deg).set_throttle(THROTTLE_MRT) \
               .set_g_limit(self.G_LIMIT, picture.profile.max_g)
        return command

    def status(self, picture):
        maneuver_status = RUNNING
        if (abs(wrap_180(self.target_ta_deg - picture.ta_deg)) <= self.tolerance_deg):
            maneuver_status = SATISFIED
        return maneuver_status


class TurnStep(Maneuver):
    """Dönüş hızı + itki kontrolü (C++'ta yok): side None ise seçildiği anki yönde düz uçar; LEFT/RIGHT ise o yöne
    verilen g sınırıyla sürekli döner (dönüş hızını g belirler, Turn gibi burnun 90° yanı hedeflenir). Gaz verilen değer,
    irtifa savaş irtifası. Her seçilişte yeniden kurulur (REENTER_ON_SELECT): düz seçildiği anki burnu tutar.
    g seçenekleri (env/actions.py): 1.5 sim'in en düşük g sınırı, 3 askeri güçte sürdürülebilir dönüş (Turn ölçümü),
    4 keskin manevraların (Out, Drag) sınırı."""
    phase = "TURN_RATE"
    HEADING_LEAD_DEG = 90.0
    STRAIGHT_G_LIMIT = 3.0
    ANGLE_TOLERANCE_DEG = 2.0
    REENTER_ON_SELECT = True

    def __init__(self, side, g_limit, throttle):
        super().__init__()
        self.side = check_side(side)
        self.g_limit = g_limit
        self.throttle = throttle
        self.straight_heading_deg = 0.0
        self.phase = "STRAIGHT" if (side is None) else "TURN_RATE"

    def enter(self, picture):
        super().enter(picture)
        self.straight_heading_deg = picture.own.heading_deg

    def update(self, picture):
        heading_deg = self.straight_heading_deg
        if (self.side == LEFT):
            heading_deg = picture.own.heading_deg - self.HEADING_LEAD_DEG
        elif (self.side == RIGHT):
            heading_deg = picture.own.heading_deg + self.HEADING_LEAD_DEG
        command = FlightCommand.from_applied(picture.applied_command)
        self.hold_altitude(command, picture)
        command.set_heading_deg(heading_deg).set_throttle(self.throttle).set_g_limit(self.g_limit, picture.profile.max_g)
        return command

    def status(self, picture):
        maneuver_status = RUNNING
        if (self.side is None and abs(wrap_180(self.straight_heading_deg - picture.own.heading_deg)) <= self.ANGLE_TOLERANCE_DEG):
            maneuver_status = SATISFIED
        return maneuver_status


class Turn(Maneuver):
    """Ajana özgü (C++'ta yok): düşmandan bağımsız sürekli dönüş, savaş irtifasında. LEFT sola, RIGHT sağa.
    Askeri güçle 3 g: ölçümde (60 s, Mach 0.9'dan) 25 bin ft'e kadar Mach 0.93'ün üstünde kalır."""
    phase = "TURN"
    G_LIMIT = 3.0
    HEADING_LEAD_DEG = 90.0               # her tick burnun bu kadar yanı hedeflenir: dönüş hiç bitmez

    def __init__(self, side):
        super().__init__()
        self.side = check_side(side, allow_auto=False)

    def update(self, picture):
        heading_deg = picture.own.heading_deg + self.HEADING_LEAD_DEG
        if (self.side == LEFT):
            heading_deg = picture.own.heading_deg - self.HEADING_LEAD_DEG
        command = FlightCommand.from_applied(picture.applied_command)
        self.hold_altitude(command, picture)
        command.set_heading_deg(heading_deg).set_throttle(THROTTLE_MRT) \
               .set_g_limit(self.G_LIMIT, picture.profile.max_g)
        return command
