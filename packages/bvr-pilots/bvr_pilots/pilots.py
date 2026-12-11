"""Pilot: bir uçağı her tick uçuran nesne. Bölüm koşucusu her uçağa bir pilot verir; pilot yalnız kendi Picture'ını görür.
Pilotlar hafıza tutar (atıldı mı, aktif manevra): her bölüm için yenisi kurulur.
  ManeuverPilot : bölüm boyu tek manevra
  ShooterPilot  : belli menzilde bir kez atar
  AfterLaunchPilot : tek atışlı kırmızının atış sonrası (crank → pitbull'da pump → füze bitince verilen manevra)
  NormalPilot   : kurallı pilot (yaklaş → at → destekle → pump/baskı → savun → MAR/Winchester kaçış → geri dön)
RL ajanının pilotları (AgentPilot, ModelPilot) RL projesindedir: otopilot_agent/agent_pilots.py.
Kırmızının davranışı: projects/bvr-rl/otopilot_agent/KIRMIZI_PILOT.md"""
import functools
import math
from dataclasses import dataclass

from bvr_pilots import engagement, geometry
from bvr_pilots.maneuvers import (DONE, LEFT, RIGHT, SATISFIED, Crank, Drag, FlightCommand, ManeuverRunner, Notch, Out,
                                      Pump, Pursuit, RecommitPursuit, Withdraw)


@dataclass
class PilotDecision:
    command: FlightCommand
    fire_target_id: str | None = None   # None: atış yok; düşman id'si: bu tick'in step'iyle atış emri gider
    state: str = ""                      # görüntüleyici: durum sütunu
    phase: str = ""                      # görüntüleyici: manevra sütunu
    decision: str = ""                   # görüntüleyici: karar metni; atış satırında FIRE geçmeli
    insight: dict | None = None          # görüntüleyici "Ajan" paneli: kararın olasılıkları, beklentisi, ödülü (yalnız ajan)


@dataclass(frozen=True)
class Launch:
    range_nm: float          # atış anında düşmana menzil
    max_range_nm: float      # atış anındaki Rmax (bridge/engagement.py)
    ata_deg: float           # atış anında düşmanın burnuma açısı

    @property
    def range_ratio(self):
        ratio = self.range_nm / self.max_range_nm   # 1 WEZ kenarı, küçüldükçe daha yakından
        return ratio


class Pilot:
    def decide(self, picture):
        raise NotImplementedError

    # Tick sonrasında sim olayları güncellenince çağrılır (ör. kabul edilen atışları kaydetmek için).
    def on_step(self, picture):
        pass


class ManeuverPilot(Pilot):
    """Bölüm boyu tek manevra uçar."""

    def __init__(self, maneuver):
        self.maneuver = maneuver
        self.runner = ManeuverRunner()                       # ilk tick'te enter() çağrılır

    def decide(self, picture):
        command = self.runner.fly(self.maneuver, picture)
        pilot_decision = PilotDecision(command, state="MANEUVER", phase=self.maneuver.phase, decision=self.maneuver.phase)
        return pilot_decision


class ReactingPilot(Pilot):
    """1. aşamanın kırmızısı: kovalar; bana füze geldiğinde (havada düşman füzesi varken) crank'le yana açılır, füze bitince
    yeniden kovalar. Yön değiştiren hedef, datalink'i koparılmış füzeyi ıskalatır: ajan crank'le desteği öğrenir.
    Crank (notch değil): mavinin radarı kırmızıyı görmeye devam eder, destekleyen mavi datalink'i kaybetmez."""

    def __init__(self, crank_side):
        self.attack = Pursuit("pure")
        self.evade = Crank(crank_side)
        self.runner = ManeuverRunner()

    def decide(self, picture):
        maneuver = self.attack
        if (picture.primary_threat is not None):
            maneuver = self.evade
        command = self.runner.fly(maneuver, picture)
        pilot_decision = PilotDecision(command, state="REACT", phase=maneuver.phase, decision=maneuver.phase)
        return pilot_decision


class ShooterPilot(Pilot):
    """Düşman fire_range_nm'ye girene kadar before_fire gibi uçar, bir kez atar, sonra after_fire gibi uçar.
    fire_range_nm = math.inf: ilk tick'te atar."""

    def __init__(self, fire_range_nm, before_fire, after_fire):
        self.fire_range_nm = fire_range_nm
        self.before_fire = before_fire
        self.after_fire = after_fire
        self.is_fired = False

    def decide(self, picture):
        is_fire_tick = (not self.is_fired and picture.has_enemy and picture.range_3d_nm <= self.fire_range_nm)
        active_pilot = self.after_fire if (self.is_fired or is_fire_tick) else self.before_fire   # atış tick'inde yeni manevra başlar
        pilot_decision = active_pilot.decide(picture)
        if (is_fire_tick):
            pilot_decision.fire_target_id = picture.enemy_id
            pilot_decision.decision = f"FIRE ({picture.range_3d_nm:.1f} NM)"
            self.is_fired = True
        return pilot_decision


class AfterLaunchPilot(Pilot):
    """Tek atışlı kırmızının atış sonrası uçuşu (ShooterPilot'un after_fire'ı): füzem pitbull'a girene kadar crank,
    pitbull'dan sonra füze bitene kadar pump, füze bitince after_missile (3. aşama: Pump'ta kalır, 4. aşama: recommit).
    Atış tick'inde füze henüz havada değildir: füze bir kez görülene kadar crank sürer."""

    def __init__(self, crank_side, after_missile):
        self.support = Crank(crank_side)
        self.pump = Pump()
        self.after_missile = after_missile
        self.has_seen_missile = False
        self.runner = ManeuverRunner()

    def decide(self, picture):
        self.has_seen_missile = (self.has_seen_missile or has_missile_in_flight(picture))
        maneuver = self.after_missile
        if ((not self.has_seen_missile) or is_supporting_missile(picture)):
            maneuver = self.support
        elif (has_missile_in_flight(picture)):
            maneuver = self.pump
        command = self.runner.fly(maneuver, picture)
        pilot_decision = PilotDecision(command, state="SHOOTER", phase=maneuver.phase, decision=maneuver.phase)
        return pilot_decision


@dataclass(frozen=True)
class WarningDefense:
    """Uyarıya dayalı savunma (OPRF: MLW füze atılınca, MAW füze pitbull'a girince). Her gelen füzede bir uyarı seçilir:
    maw_share olasılıkla MAW, kalanında MLW; savunma o uyarıdan, uyarının bandından seçilen gecikme kadar sonra başlar.
    Kusursuz "çarpmaya kalan süre" (TTI) yerine pilotun eline geçen işarete bağlıdır. Paylar ve bantlar tasarım seçimi."""
    maw_share: float               # füzenin pitbull'unda (MAW) savunma olasılığı; kalanı atışta (MLW)
    mlw_delay_band_s: tuple        # atış uyarısından sonra tepki gecikmesi, s [en az, en çok]
    maw_delay_band_s: tuple        # pitbull uyarısından sonra tepki gecikmesi, s [en az, en çok]


class NormalPilot(Pilot):
    """Kurallı BVR pilotu (v2). Öncelik sırası her tick:
      savun       : bana gelen füzenin varmasına defense_time_s'den az kaldıysa notch, drag ya da out (warning_defense
                    verilirse: füzenin uyarısından (MLW ya da MAW) seçilen gecikme kadar sonra);
                    o füze yenilene (benden yavaş, yaklaşmıyor) ya da bitene kadar sürer
      winchester  : rafta ve havada füzem kalmadıysa seyir gazıyla çekil (Withdraw; abort_on_winchester açıksa)
      destekle    : havadaki füzem pitbull'a girmediyse crank (datalink'i sürer)
      dönene bas  : düşman sırtını döndüyse (ben onun burnunun 90°'sinden gerideyim) pump ve MAR kaçışı yok, kovala:
                    arkasını dönmenin bedeli rakibe mesafe kazandırmak; geri döndüğünde daha yakından atarım
      MAR kaçış   : düşman MAR içine girdiyse out (mar_nm sabit; None ise dinamik engagement.mar_nm). NEZ doktrininde
                    atış yapılana kadar MAR yok sayılır (risk alan profil)
      pump        : füzem pitbull'a girdi ve hâlâ uçuyor → sırt dön, menzil aç (baskı seçildiyse atlanır)
      geri dön    : savunduktan ya da pump'tan sonra recommit (sert dönüş, sonra pure pursuit)
      yaklaş      : pure pursuit
    Atış: savunmuyorken, datalink bekleyen füzem yokken (double_shot: pitbull sonrası 2. atışa izin verir),
    burnum fire_ata_limit_deg içindeyken, düşman atış menziline girince ve cooldown dolmuşken.
    Atış doktrini her atıştan sonra yeniden seçilir (doctrines: [(ad, bant)]): wez → bant × Rmax'ım; dor → bant × DOR'um;
    nez → bant × düşmanın benim füzemden kaçamayacağı mesafe (NEZ). doctrines verilmezse tek doktrin: wez, fire_fraction_band.
    first_doctrine_index (sınav): ilk atışın doktrini sırayla seçilir, sınav doktrinleri eşit ölçer."""

    def __init__(self, rng, fire_fraction_band, defense_time_band_s, notch_share, press_share, crank_sides=(LEFT, RIGHT),
                 out_share=0.0, double_shot=True, fire_cooldown_s=10.0, fire_ata_limit_deg=25.0, mar_nm=12.0,
                 abort_on_winchester=True, doctrines=None, first_doctrine_index=None, warning_defense=None,
                 enemy_missile_count=4):
        self.rng = rng
        self.fire_fraction_band = fire_fraction_band
        self.defense_time_band_s = defense_time_band_s
        self.notch_share = notch_share
        self.out_share = out_share
        self.press_share = press_share
        self.crank_sides = crank_sides
        self.double_shot = double_shot
        self.fire_cooldown_s = fire_cooldown_s
        self.fire_ata_limit_deg = fire_ata_limit_deg
        self.mar_nm = mar_nm                       # None: dinamik MAR (engagement.mar_nm)
        self.doctrines = tuple(doctrines) if (doctrines) else (("wez", tuple(fire_fraction_band)),)
        self.first_doctrine_index = first_doctrine_index   # sınav: ilk atışın doktrini (sırayla); sonra rastgele
        self.doctrine = "wez"                      # sıradaki atışın doktrini
        self.abort_on_winchester = abort_on_winchester
        self.enemy_missile_count = enemy_missile_count     # rakibin (mavinin) toplam füze sayısı; bitince dönüp vurur
        self.is_aborting_mar = False               # MAR→DOR histerezisi: OUT↔RECOMMIT salınımını önler
        self.warning_defense = warning_defense     # None: TTI kuralı (defense_time_band_s); WarningDefense: uyarıya dayalı
        self.missile_defense_plans = {}            # füze kimliği → (uyarı "mlw"/"maw", gecikme s): ilk görüldüğünde seçilir
        self.missile_active_since_s = {}           # füze kimliği → pitbull uyarısının geldiği an, s
        self.attack = Pursuit("pure")
        self.pump = Pump()
        self.abort_out = Out()
        self.withdraw = Withdraw()                 # winchester: art yakıcısız çekilme (mavi yetişebilir)
        self.recommit = RecommitPursuit()
        self.is_recommit_due = False               # savunduktan ya da pump'tan sonra yaklaşma recommit'le başlar
        self.pitbull_slot = None                   # pump/baskı kararı verilmiş son pitbull füzesinin yuvası
        self.is_pressing = False                   # bu pitbull'da pump yerine baskı seçildi mi
        self.fire_fraction = 0.0                   # sıradaki atışın, doktrinin mesafesine oranı
        self.support = None                        # sıradaki atışın crank'i
        self.defense = None                        # sıradaki savunmanın manevrası
        self.defense_time_s = 0.0                  # sıradaki savunmanın başlama süresi, s
        self.defended_missile_ids = set()          # savunma başlatan füzeler: her biri yenilene ya da bitene kadar savunma sürer
        self.defeated_missile_ids = set()          # yenilen füzeler: bir daha savunma başlatmaz
        self.last_launch_time_s = None             # son atışın zamanı (double-shot bekleme süresi için)
        self.launches = []                         # sim'in kabul ettiği atışlar (karşılaştırma pilotunun raporu için)
        self._pending_launch = None
        self.runner = ManeuverRunner()
        self.draw_attack()
        self.draw_defense()

    # Sıradaki atışın doktrini, doktrinin bandından oranı ve o atışın crank tarafı. Sınavda ilk doktrin sırayla gelir.
    def draw_attack(self):
        doctrine_index = int(self.rng.integers(len(self.doctrines)))
        if (self.first_doctrine_index is not None):
            doctrine_index = self.first_doctrine_index % len(self.doctrines)
            self.first_doctrine_index = None
        self.doctrine, band = self.doctrines[doctrine_index]
        self.fire_fraction = float(self.rng.uniform(*band))
        self.support = Crank(self.crank_sides[self.rng.integers(len(self.crank_sides))])

    # Sıradaki savunmanın türü (notch / out / drag) ve zamanı.
    def draw_defense(self):
        draw = self.rng.random()
        if (draw < self.notch_share):
            self.defense = Notch()
        elif (draw < self.notch_share + self.out_share):
            self.defense = Out()
        else:
            self.defense = Drag()
        self.defense_time_s = 0.0
        if (self.defense_time_band_s is not None):
            self.defense_time_s = float(self.rng.uniform(*self.defense_time_band_s))

    def decide(self, picture):
        is_threatened = self.is_defending(picture)
        if ((not is_threatened) and has_event(picture, "missile_launch_warning")):
            self.draw_defense()                    # yeni gelen füze: savunması yeniden seçilir
            is_threatened = self.is_defending(picture)
        pitbull_slot = pitbull_missile_slot(picture)
        if ((pitbull_slot is not None) and (pitbull_slot != self.pitbull_slot)):
            self.pitbull_slot = pitbull_slot
            self.is_pressing = (self.rng.random() < self.press_share)
        is_enemy_unarmed = is_enemy_winchester(picture, self.enemy_missile_count)
        is_pumping = ((pitbull_slot is not None) and (not self.is_pressing) and (not is_enemy_unarmed))
        is_winchester = (self.abort_on_winchester and not has_ready_missile(picture)
                         and not has_missile_in_flight(picture))
        is_enemy_cold = (picture.has_enemy and abs(picture.ta_deg) > COLD_TA_DEG)
        is_in_mar = self.is_in_mar(picture, is_enemy_unarmed, is_enemy_cold)
        maneuver = self.attack
        if (is_threatened):
            maneuver = self.defense
            self.is_recommit_due = True
        elif (is_winchester):
            maneuver = self.withdraw
            self.is_recommit_due = True
        elif (is_supporting_missile(picture)):
            maneuver = self.support
        elif (is_enemy_cold):
            maneuver = self.attack
            self.is_recommit_due = False         # kovalarken burnum zaten düşmanda
        elif (is_in_mar):
            maneuver = self.abort_out
            self.is_recommit_due = True
        elif (is_pumping):
            maneuver = self.pump
            self.is_recommit_due = True
        elif (self.is_recommit_due):
            maneuver = self.recommit
        command = self.runner.fly(maneuver, picture)
        pilot_decision = PilotDecision(command, state="NORMAL", phase=maneuver.phase, decision=maneuver.phase)
        if (not is_threatened and not is_winchester and self.wants_to_fire(picture)):
            self._pending_launch = launch_record(picture)
            pilot_decision.fire_target_id = picture.enemy_id
            pilot_decision.decision = f"{maneuver.phase} + FIRE ({picture.range_3d_nm:.1f} NM)"
        return pilot_decision

    # Savunma: bir füzenin varmasına defense_time_s'den az kalınca başlar; o füze yenilene ya da bitene kadar sürer.
    # Yenilen füze bir daha savunma başlatmaz: geri dönüşte yeniden yaklaşsa da zikzak olmaz.
    # Kaçılan füze her tick en tehlikelisidir: yenilmemiş füzeler içinde bana en kısa sürede varacak olan.
    def is_defending(self, picture):
        flying_missiles = [missile for missile in picture.enemy_missiles if (missile.state == "in_flight")]
        for missile in flying_missiles:
            if (engagement.is_missile_defeated(picture.own, missile.kinematics)):
                self.defeated_missile_ids.add(missile.missile_id)
        live_missiles = [missile for missile in flying_missiles if (missile.missile_id not in self.defeated_missile_ids)]
        for missile in live_missiles:
            if (self.is_defense_due(picture, missile)):
                self.defended_missile_ids.add(missile.missile_id)
        is_defending = any((missile.missile_id in self.defended_missile_ids) for missile in live_missiles)
        most_dangerous_missile = min(live_missiles, key=lambda missile: geometry.time_to_impact_s(picture.own, missile.kinematics),
                                     default=None)
        picture.escape_missile_id = most_dangerous_missile.missile_id if (is_defending) else None
        return is_defending

    # Bu füzeye karşı savunmanın vakti geldi mi. warning_defense yoksa TTI kuralı: varmasına defense_time_s'den az kaldı.
    # Varsa: füzenin uyarısından (MLW: atıldığı an, MAW: pitbull'a girdiği an) bu füzeye seçilen gecikme kadar zaman geçti.
    def is_defense_due(self, picture, missile):
        is_due = (geometry.time_to_impact_s(picture.own, missile.kinematics) <= self.defense_time_s)
        if (self.warning_defense is not None):
            warning, delay_s = self.missile_defense_plan(missile.missile_id)
            if (missile.is_active and (missile.missile_id not in self.missile_active_since_s)):
                self.missile_active_since_s[missile.missile_id] = picture.time_s
            since_warning_s = missile.flight_time_s
            if (warning == "maw"):
                active_since_s = self.missile_active_since_s.get(missile.missile_id)
                since_warning_s = -math.inf if (active_since_s is None) else (picture.time_s - active_since_s)
            is_due = (since_warning_s >= delay_s)
        return is_due

    # Füzenin savunma planı (uyarı, gecikme s): füze ilk görüldüğünde seçilir, füze boyunca sabit kalır.
    def missile_defense_plan(self, missile_id):
        if (missile_id not in self.missile_defense_plans):
            rule = self.warning_defense
            warning = "maw" if (self.rng.random() < rule.maw_share) else "mlw"
            band = rule.maw_delay_band_s if (warning == "maw") else rule.mlw_delay_band_s
            self.missile_defense_plans[missile_id] = (warning, float(self.rng.uniform(*band)))
        plan = self.missile_defense_plans[missile_id]
        return plan

    # Atış kabul edildiyse kayda ekle; sıradaki atışın oranı ve bu atışın crank tarafı yeniden seçilir.
    def on_step(self, picture):
        if (self._pending_launch is not None):
            if (has_launch_accepted(picture)):
                self.launches.append(self._pending_launch)
                self.last_launch_time_s = picture.time_s
                self.draw_attack()
            self._pending_launch = None

    # MAR içinde mi (histerezisli): MAR'a girince OUT başlar ve mesafe baş-başa DOR (+1 NM) dışına açılana kadar sürer
    # (anlık ATA'ya bağlı MAR küçülmesinden doğan OUT↔RECOMMIT salınımını önler).
    # Mavi Winchester (silahsız) veya soğuksa kaçmaz, dönüp vurur. NEZ doktrininde atışa kadar MAR yok sayılır.
    def is_in_mar(self, picture, is_enemy_unarmed=False, is_enemy_cold=False):
        if ((not picture.has_enemy) or is_enemy_unarmed or is_enemy_cold):
            self.is_aborting_mar = False
            return False
        if (self.is_aborting_mar):
            exit_range_nm = (engagement.dor_nm(picture.own, picture.enemy, 0.0) + 1.0
                             if (self.mar_nm is None) else (self.mar_nm + 4.0))
            if (picture.range_3d_nm >= exit_range_nm):
                self.is_aborting_mar = False
            return self.is_aborting_mar
        abort_range_nm = engagement.mar_nm(picture.own, picture.enemy) if (self.mar_nm is None) else self.mar_nm
        if ((self.doctrine != "nez") and (abort_range_nm > 0.0) and (picture.range_3d_nm < abort_range_nm)):
            self.is_aborting_mar = True
            return True
        return False

    # Sıradaki atışın menzili, NM, doktrine göre: wez → oran × Rmax'ım; dor → oran × DOR'um;
    # nez → oran × düşmanın benim füzemden kaçamayacağı mesafe (engagement.nez_nm(düşman, ben)).
    def fire_range_nm(self, picture):
        fire_range = self.fire_fraction * engagement.wez_max_nm(picture.own, picture.enemy)
        if (self.doctrine == "dor"):
            fire_range = self.fire_fraction * engagement.dor_nm(picture.own, picture.enemy)
        elif (self.doctrine == "nez"):
            fire_range = self.fire_fraction * engagement.nez_nm(picture.enemy, picture.own)
        return fire_range

    # Atış koşulu: atış mümkün, datalink bekleyen füzem yok (double_shot kapalıysa havada hiç füzem yok),
    # burnum fire_ata_limit_deg içinde, bekleme süresi dolmuş ve düşman doktrinin atış menzilinin içinde.
    def wants_to_fire(self, picture):
        missile_free = (not is_supporting_missile(picture)) if (self.double_shot) else (not has_missile_in_flight(picture))
        is_aligned = (abs(picture.ata_deg) <= self.fire_ata_limit_deg)
        is_cooled = (cooldown_remaining_s(picture.time_s, self.last_launch_time_s, self.fire_cooldown_s) <= 0.0)
        is_wanted = (can_fire(picture) and missile_free and is_aligned and is_cooled
                     and picture.range_3d_nm <= self.fire_range_nm(picture))
        return is_wanted


def has_ready_missile(picture):
    has_ready = any(missile.state == "ready" for missile in picture.own_missiles)
    return has_ready


# Havada füzem var mı.
def has_missile_in_flight(picture):
    has_in_flight = any(missile.state == "in_flight" for missile in picture.own_missiles)
    return has_in_flight


# Havada pitbull'a girmemiş füzem var mı: datalink'le desteklenmesi gereken füze.
def is_supporting_missile(picture):
    is_supporting = any((missile.state == "in_flight" and not missile.is_pitbull) for missile in picture.own_missiles)
    return is_supporting


# Rakip (mavi) tüm füzelerini harcadı ve havada füzesi kalmadı mı (Winchester).
def is_enemy_winchester(picture, enemy_missile_count):
    if (enemy_missile_count <= 0):
        return False
    ended_count = sum(1 for missile in picture.enemy_missiles if (missile.state == "ended"))
    in_flight = any(missile.state == "in_flight" for missile in picture.enemy_missiles)
    return (ended_count >= enemy_missile_count and not in_flight)


# Bana gelen füzelerden varmasına en az süre kalanın süresi, s. Uçuşta füze yoksa sonsuz.
def threat_time_s(picture):
    threat = picture.primary_threat
    remaining_s = math.inf
    if (threat is not None):
        remaining_s = geometry.time_to_impact_s(picture.own, threat.kinematics)
    return remaining_s


# Normal düşmanın profili sabırlı mı (değilse baskıcı): eğitimde yazı tura; sınavda uçuş sırasına göre dönüşümlü (çift sıra
# sabırlı), böylece sınav iki profili eşit ölçer (24 uçuşta 12/12). Üreteçten her durumda bir sayı çekilir: kalan seçimler
# eğitimdekiyle aynı sırada kalır.
def draw_patient_profile(rng, exam_flight_index):
    is_patient = (rng.random() < 0.5)
    if (exam_flight_index is not None):
        is_patient = (exam_flight_index % 2 == 0)
    return is_patient


COLD_TA_DEG = 90.0         # düşmanın burnuna göre açım bunu aşarsa düşman sırtını dönmüştür (3-9 hattının gerisi): tanım
COOLDOWN_TOLERANCE_S = 1e-6


# Son atıştan sonra kalan bekleme süresi, s (0 ise yeni atış serbest). Kayan nokta payı ile 5 × 2 s = 10 s tam tutar.
def cooldown_remaining_s(time_s, last_launch_time_s, fire_cooldown_s):
    if (last_launch_time_s is None or fire_cooldown_s <= 0.0 or time_s is None):
        return 0.0
    remaining_s = fire_cooldown_s - (time_s - last_launch_time_s)
    if (remaining_s <= COOLDOWN_TOLERANCE_S):
        remaining_s = 0.0
    return remaining_s


# Atış mümkün mü: hazır füze var, düşman izleniyor/hayatta, WEZ'imde (en kısa menzil < menzil ≤ Rmax) ve radar gimbal'imde.
# Tetik maskesi bunu ve salvo bekleme süresini denetler; sağlanmıyorsa ağın "şimdi at" çıkışı maskelenir.
def can_fire(picture):
    is_possible = (picture.has_enemy and picture.enemy_tracked and has_ready_missile(picture)
                   and engagement.in_wez(picture.own, picture.enemy)
                   and is_in_gimbal(picture))
    return is_possible


# Son tick'te bu türde olay var mı.
def has_event(picture, event_type):
    return any(event.get("type") == event_type for event in picture.events)


# Son tick'te simülatör bir atışı kabul etti mi.
def has_launch_accepted(picture):
    return has_event(picture, "launch_accepted")


# Havada pitbull'a girmiş füzemin yuvası; yoksa None.
def pitbull_missile_slot(picture):
    slot = None
    for missile in picture.own_missiles:
        if (missile.state == "in_flight" and missile.is_pitbull):
            slot = missile.slot
    return slot


# Düşman radar gimbal'imde mi (F-16: ±60°, profiles.py). Dışındaysa atılan füze datalink alamaz.
def is_in_gimbal(picture):
    is_inside = (abs(picture.ata_deg) <= picture.profile.radar_gimbal_deg)
    return is_inside


# Atış anının kaydı: menzil, Rmax, ATA.
def launch_record(picture):
    launch = Launch(range_nm=picture.range_3d_nm,
                    max_range_nm=engagement.wez_max_nm(picture.own, picture.enemy),
                    ata_deg=picture.ata_deg)
    return launch
