"""Ödül: doğru davranışa ödül, yanlış davranışa ceza. Bir adımın ödülü üç parçanın toplamı:
  olaylar : bu adımda olanlar (adımdan önceki ve sonraki sayımların farkı)
              mavi vuruldu −, kırmızı düştü +, kırmızının füzesi ıskaladı +, füzem ıskaladı − (kırmızı hayattayken),
              füzem pitbull'a girdi +, füzemin datalink'i pitbull'dan önce koptu −
  atışlar : bu adımda atılan her füze: atış cezası + açı (ATA) ödülü ya da cezası + yakınlık ödülü.
            Füze atmak cezalı başlar; boşa giden atış pitbull'a girse bile net kâr bırakmaz, asıl kazanç vuruştan gelir.
            Iska cezası (olaylarda) yalnız kötü atışı cezalandırır: ajan atmaktan değil ıskalamaktan çekinir.
            WEZ, radar gimbal ve salvo bekleme süresi tetik maskesiyle korunur (training/policy.py).
  adım    : havada hiç füze yokken adım başı pasiflik cezası (uzakta oyalanmak) ve kırmızı radarımın dışındaysa ek −;
            bölüm mavi sağ ama kırmızı düşmeden bittiyse vuramama cezası −. Kırmızının füzesi havadayken
            pasiflik ve radar cezası yok: notch ve drag radarı kırmızıdan çevirir, savunma cezalanmaz.
Değerler common.yaml → reward; aşamalar arası sabit.
Her parça kalemlerine ayrılmış bir sözlük döner ({kalem: değer}); adımın ödülü kalemlerin toplamıdır.
Kalem dökümü rapora, TensorBoard'a ve sınav kayıtlarına gider: ajanın ödülü nereden topladığı görülür."""
from dataclasses import dataclass

from otopilot_agent.env import conditions

REWARD_PARTS = ("vurulma", "vurma", "vuramama", "düşman ıskası", "ıska", "pitbull", "datalink kopması", "atış", "atış açısı",
                "yakın atış", "datalink", "radar", "pasif")
REWARD_GROUPS = {"sonuç": ("vurulma", "vurma", "vuramama", "düşman ıskası"),       # raporun grafiği için kalemlerin grupları
                 "atış": ("atış", "ıska", "atış açısı", "yakın atış"),
                 "pitbull": ("pitbull",),
                 "datalink": ("datalink", "datalink kopması"),
                 "radar": ("radar", "pasif")}


# Olay ödülünün sayımları: adımdan önce ve sonra okunur, fark o adımda olanlardır.
@dataclass(frozen=True)
class EventCounts:
    is_agent_down: bool
    is_enemy_down: bool
    enemy_missed_count: int
    own_missed_count: int
    pitbull_count: int
    datalink_lost_count: int


def event_counts(runner, common):
    picture = conditions.agent_picture(runner, common)
    counts = EventCounts(is_agent_down=conditions.is_agent_down(runner, common),
                         is_enemy_down=conditions.is_enemy_down(runner, common),
                         enemy_missed_count=conditions.enemy_missed_count(picture),
                         own_missed_count=conditions.own_missed_count(picture),
                         pitbull_count=conditions.pitbull_count(picture),
                         datalink_lost_count=conditions.datalink_lost_count(picture))
    return counts


# Bu adımdaki olayların ödülü, kalemleriyle.
# Iska: bu adımda "ıska" sonucuyla biten füzelerim, kırmızı adım sonunda hâlâ hayattaysa (kırmızı düştüğü adımda biten
# füze cezalanmaz: hedefi kalmadığı için biter, kötü atış değildir).
def event_reward(counts_before, counts_after, reward_settings):
    new_misses = counts_after.own_missed_count - counts_before.own_missed_count
    is_enemy_alive = (not counts_after.is_enemy_down)
    parts = {"vurulma": (counts_after.is_agent_down and not counts_before.is_agent_down) * reward_settings.hit,
             "vurma": (counts_after.is_enemy_down and not counts_before.is_enemy_down) * reward_settings.enemy_down,
             "düşman ıskası": ((counts_after.enemy_missed_count - counts_before.enemy_missed_count)
                               * reward_settings.enemy_missile_missed),
             "ıska": (is_enemy_alive * new_misses) * reward_settings.miss,
             "pitbull": (counts_after.pitbull_count - counts_before.pitbull_count) * reward_settings.pitbull,
             "datalink kopması": ((counts_after.datalink_lost_count - counts_before.datalink_lost_count)
                                  * reward_settings.datalink_lost)}
    return parts


# Bu adımda atılan füzelerin ödülü (launches: pilots.Launch listesi), kalemleriyle. Her atış:
#   atış cezası + (|ATA| eşiğin içindeyse açı ödülü, değilse açı cezası) + yakınlık ödülü × (1 − menzil / Rmax)
def launch_reward(launches, reward_settings):
    parts = {"atış": len(launches) * reward_settings.launch,
             "atış açısı": sum(reward_settings.aligned_launch
                               if (abs(launch.ata_deg) <= reward_settings.aligned_launch_ata_deg)
                               else reward_settings.misaligned_launch
                               for launch in launches),
             "yakın atış": sum(reward_settings.close_launch * max(1.0 - launch.range_ratio, 0.0) for launch in launches)}
    return parts


# Adım başı ödül ve bölüm sonu vuramama cezası, kalemleriyle:
#   havada füze yokken pasiflik cezası (idle_step) ve kırmızı radarımın dışındaysa radar cezası (radar_off);
#   bölüm bittiğinde mavi sağ ama kırmızı düşmediyse vuramama cezası (no_kill).
def step_reward(runner, common, episode, reward_settings):
    picture = conditions.agent_picture(runner, common)
    is_idle = (not conditions.is_missile_in_flight(runner))
    is_radar_off = (is_idle and not conditions.is_enemy_in_radar(picture))
    is_over = (conditions.is_terminated(runner, common, episode)
               or conditions.is_truncated(runner, common, episode))
    is_running = (not is_over)
    is_no_kill = (is_over and not conditions.is_agent_down(runner, common)
                  and not conditions.is_enemy_down(runner, common))
    parts = {"vuramama": is_no_kill * reward_settings.no_kill,
             "datalink": is_running * conditions.datalink_missile_count(picture) * reward_settings.datalink,
             "radar": (is_running and is_radar_off) * reward_settings.radar_off,
             "pasif": (is_running and is_idle) * reward_settings.idle_step}
    return parts
