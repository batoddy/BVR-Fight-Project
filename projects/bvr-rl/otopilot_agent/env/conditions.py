"""Bölümün koşulları: bölüm sonunun, sonucun ve ödülün baktığı sorular. Her fonksiyon tek bir soruyu cevaplar.
Hepsi koşucuyu (runner: sim + iki uçağın Picture'ı) ve ortak ayarları (common.yaml: uçak id'leri) alır."""
FIRED_STATES = ("in_flight", "ended")


def agent_picture(runner, common):
    picture = runner.pictures[common.agent_id]
    return picture


def enemy_picture(runner, common):
    picture = runner.pictures[common.enemy_id]
    return picture


# Mavi düştü mü: füze isabeti ya da yere çarpma.
def is_agent_down(runner, common):
    is_down = (agent_picture(runner, common).health <= 0)
    return is_down


# Kırmızı düştü mü.
def is_enemy_down(runner, common):
    is_down = (enemy_picture(runner, common).health <= 0)
    return is_down


# Kırmızı en az bir füze attı mı.
def has_enemy_fired(runner, common):
    is_fired = any(missile.state in FIRED_STATES for missile in enemy_picture(runner, common).own_missiles)
    return is_fired


# Havada füze var mı (iki tarafınki de).
def is_missile_in_flight(runner):
    is_in_flight = any(missile.state == "in_flight"
                       for picture in runner.pictures.values() for missile in picture.own_missiles)
    return is_in_flight


# Kırmızının havada füzesi var mı (kırmızı düşse de maviyi hâlâ vurabilir).
def is_enemy_missile_in_flight(runner, common):
    is_in_flight = any(missile.state == "in_flight" for missile in enemy_picture(runner, common).own_missiles)
    return is_in_flight


# İki tarafın da füzesi bitti mi: rafta da havada da füze yok.
def are_missiles_spent(runner):
    is_spent = not any(missile.state in ("ready", "in_flight")
                       for picture in runner.pictures.values() for missile in picture.own_missiles)
    return is_spent


# Atış süresi doldu mu: bu süreden sonra havadaki füzeler beklenir, yeni atış beklenmez.
def is_fire_time_over(runner, episode):
    is_over = (runner.session.time_s >= episode.fire_time_limit_s)
    return is_over


# Gerçek bitiş: mavi düştü (hemen biter); ya da kırmızı düştü ve kırmızının havada füzesi yok;
# ya da havada hiç füze kalmadı ve iki tarafın da füzesi bitti ya da atış süresi doldu.
# Kırmızı düşse de yalnız kırmızının havadaki füzesi beklenir: mavinin kalan füzeleri için ölü hedefle uçulmaz.
def is_terminated(runner, common, episode):
    is_enemy_settled = (is_enemy_down(runner, common) and not is_enemy_missile_in_flight(runner, common))
    is_finished = (is_agent_down(runner, common)
                   or is_enemy_settled
                   or (not is_missile_in_flight(runner)
                       and (are_missiles_spent(runner) or is_fire_time_over(runner, episode))))
    return is_finished


# Yarıda kesme: yalnız sim süresi doldu (scenario.yaml → world.duration_s).
def is_truncated(runner, common, episode):
    is_cut = (not is_terminated(runner, common, episode) and runner.is_over)
    return is_cut


# Bölümün sonucu; bölüm sürüyorsa "sürüyor".
#   vuruldu  = mavi düştü (kırmızı da düşmüş olabilir)
#   düşürdü  = kırmızı düştü, mavi sağ
#   kaçtı    = kırmızı attı, ıskaladı; ikisi de sağ
#   atış yok = kırmızı atmadı
def episode_outcome(runner, common, episode):
    is_over = (is_terminated(runner, common, episode) or is_truncated(runner, common, episode))
    outcome = "sürüyor"
    if (is_agent_down(runner, common)):
        outcome = "vuruldu"
    elif (is_over and is_enemy_down(runner, common)):
        outcome = "düşürdü"
    elif (is_over and has_enemy_fired(runner, common)):
        outcome = "kaçtı"
    elif (is_over):
        outcome = "atış yok"
    return outcome


# Mavinin pitbull'a girmiş füze sayısı (havada ya da bitmiş; pitbull bir kez olunca kalır).
def pitbull_count(picture):
    count = sum(1 for missile in picture.own_missiles if missile.is_pitbull)
    return count


# Mavinin pitbull'dan önce datalink'i kopmuş füze sayısı.
def datalink_lost_count(picture):
    count = sum(1 for missile in picture.own_missiles if missile.has_lost_datalink)
    return count


# Havada, pitbull'a girmemiş ve şu an datalink'le güdülen füzelerimin sayısı.
def datalink_missile_count(picture):
    count = sum(1 for missile in picture.own_missiles
                if (missile.state == "in_flight" and not missile.is_pitbull and missile.guidance_mode == "datalink"))
    return count


# Mavinin vurduğu füze sayısı.
def hit_count(picture):
    count = sum(1 for missile in picture.own_missiles if missile.outcome == "hit")
    return count


# Mavinin ıskalayan füze sayısı (sim'in kararı: yanından geçti, kendini imha etti, hızı düştü...).
def own_missed_count(picture):
    count = sum(1 for missile in picture.own_missiles if missile.outcome == "lost")
    return count


# Bana atılıp ıskalayan düşman füzesi sayısı.
def enemy_missed_count(picture):
    count = sum(1 for missile in picture.enemy_missiles if missile.outcome == "lost")
    return count


# Düşman radar gimbal'imin içinde mi (|ATA| ≤ gimbal; F-16: ±60°, profiles.py).
def is_enemy_in_radar(picture):
    is_in_radar = (picture.has_enemy and abs(picture.ata_deg) <= picture.profile.radar_gimbal_deg)
    return is_in_radar
