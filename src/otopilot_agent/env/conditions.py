"""Bölümün koşulları: ödülün ve bölüm sonunun baktığı sorular. Her fonksiyon tek bir soruyu cevaplar.
Hepsi koşucuyu (runner: sim + iki uçağın Picture'ı) ve bölüm ayarlarını (config/agent.yaml → episode) alır.
Yeni ödül için gereken koşul buraya eklenir."""
from otopilot_agent.bridge.episode_runner import fired_missile_states, has_fired


# Mavi düştü mü: füze isabeti ya da yere çarpma.
def is_agent_down(runner, episode_settings):
    is_down = (runner.pictures[episode_settings.agent_id].health <= 0)
    return is_down


# Kırmızı düştü mü.
def is_enemy_down(runner, episode_settings):
    is_down = (runner.pictures[episode_settings.enemy_id].health <= 0)
    return is_down


# Kırmızı füzesini attı mı.
def has_enemy_fired(runner, episode_settings):
    is_fired = has_fired(runner, episode_settings.enemy_id)
    return is_fired


# Havada füze var mı (iki tarafınki de).
def is_missile_in_flight(runner):
    is_in_flight = ("in_flight" in fired_missile_states(runner))
    return is_in_flight


# Gerçek bitiş: mavi düştü (hemen biter), ya da havada füze kalmadı ve kırmızı düştü ya da attı.
# Kırmızı düşse de bölüm sürer: havadaki füzesi maviyi hâlâ vurabilir.
def is_terminated(runner, episode_settings):
    is_finished = (is_agent_down(runner, episode_settings)
                   or (not is_missile_in_flight(runner)
                       and (is_enemy_down(runner, episode_settings) or has_enemy_fired(runner, episode_settings))))
    return is_finished


# Yarıda kesme: kırmızı süre içinde atmadı ya da sim süresi doldu.
def is_truncated(runner, episode_settings):
    enemy_fire_time_passed = (not has_enemy_fired(runner, episode_settings)
                              and runner.session.time_s >= episode_settings.fire_time_limit_s)
    is_cut = (not is_terminated(runner, episode_settings) and (enemy_fire_time_passed or runner.is_over))
    return is_cut


# Bölümün sonucu: vuruldu / düşürdü / kaçtı / atış yok; bölüm sürüyorsa "sürüyor".
def episode_outcome(runner, episode_settings):
    outcome = "sürüyor"
    if (is_agent_down(runner, episode_settings)):
        outcome = "vuruldu"
    elif (is_terminated(runner, episode_settings) and is_enemy_down(runner, episode_settings)):
        outcome = "düşürdü"
    elif (is_terminated(runner, episode_settings)):
        outcome = "kaçtı"
    elif (is_truncated(runner, episode_settings)):
        outcome = "atış yok"
    return outcome


# Mavinin füzesi: vurdu / ıska / havada / atılmadı (L0'da tek füze; ilk atılanı söyler).
def agent_missile_outcome(runner, episode_settings):
    own_missiles = runner.pictures[episode_settings.agent_id].own_missiles
    fired_missiles = [missile for missile in own_missiles if missile.state in ("in_flight", "ended")]
    outcome = "atılmadı"
    if (fired_missiles and fired_missiles[0].outcome == "hit"):
        outcome = "vurdu"
    elif (fired_missiles and fired_missiles[0].outcome == "lost"):
        outcome = "ıska"
    elif (fired_missiles):
        outcome = "havada"
    return outcome
