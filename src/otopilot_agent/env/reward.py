"""Ödül: doğru davranışa ödül, yanlış davranışa ceza. Bir adımın ödülü üç parçanın toplamı:
  olaylar : bu adımda olanlar (adımdan önceki ve sonraki sayımların farkı)
              mavi vuruldu −, kırmızı düştü +, füzem ıskaladı − (kırmızı hayattayken),
              füzem pitbull'a girdi +, füzemin datalink'i pitbull'dan önce koptu −
  atışlar : bu adımda atılan her füze: atış cezası + açı (ATA) ödülü ya da cezası.
            Boşa giden atış net kâr bırakmaz, asıl kazanç vuruştan gelir. WEZ, radar gimbal ve salvo bekleme süresi
            tetik maskesiyle korunur (training/policy.py).
  adım    : datalink'le güdülen her füzem için küçük ödül (füzeyi desteklemek); havada hiç füze yokken pasiflik cezası ve
            düşmandan uzağa uçuyorsam uzaklaşma cezası; manevra değişimi cezası;
            bölüm mavi sağ ama kırmızı düşmeden bittiyse vuramama cezası −.
Değerler ve hesapları common.yaml → reward; aşamalar arası sabit.
Her parça kalemlerine ayrılmış bir sözlük döner ({kalem: değer}); adımın ödülü kalemlerin toplamıdır.
Kalem dökümü rapora, TensorBoard'a ve sınav kayıtlarına gider: ajanın ödülü nereden topladığı görülür."""
from dataclasses import dataclass

from otopilot_agent.env import conditions

RETREAT_ATA_DEG = 90.0   # düşman burnumun bu açısından gerideyse (|ATA| > 90°) ondan uzağa uçuyorum: tanım, ayar değil

REWARD_PARTS = ("vurulma", "vurma", "vuramama", "ıska", "pitbull", "datalink kopması", "atış", "atış açısı",
                "datalink", "uzaklaşma", "pasif", "manevra değişimi")
REWARD_GROUPS = {"sonuç": ("vurulma", "vurma", "vuramama"),                         # raporun grafiği için kalemlerin grupları
                 "atış": ("atış", "ıska", "atış açısı"),
                 "pitbull": ("pitbull",),
                 "datalink": ("datalink", "datalink kopması"),
                 "angajman": ("uzaklaşma", "pasif"),
                 "uçuş": ("manevra değişimi",)}


# Olay ödülünün sayımları: adımdan önce ve sonra okunur, fark o adımda olanlardır.
@dataclass(frozen=True)
class EventCounts:
    is_agent_down: bool
    is_enemy_down: bool
    own_missed_count: int
    pitbull_count: int
    datalink_lost_count: int


def event_counts(runner, common):
    picture = conditions.agent_picture(runner, common)
    counts = EventCounts(is_agent_down=conditions.is_agent_down(runner, common),
                         is_enemy_down=conditions.is_enemy_down(runner, common),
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
             "ıska": (is_enemy_alive * new_misses) * reward_settings.miss,
             "pitbull": (counts_after.pitbull_count - counts_before.pitbull_count) * reward_settings.pitbull,
             "datalink kopması": ((counts_after.datalink_lost_count - counts_before.datalink_lost_count)
                                  * reward_settings.datalink_lost)}
    return parts


# Bu adımda atılan füzelerin ödülü (launches: pilots.Launch listesi), kalemleriyle. Her atış:
#   atış cezası + (|ATA| eşiğin içindeyse açı ödülü, değilse açı cezası)
def launch_reward(launches, reward_settings):
    parts = {"atış": len(launches) * reward_settings.launch,
             "atış açısı": sum(reward_settings.aligned_launch
                               if (abs(launch.ata_deg) <= reward_settings.aligned_launch_ata_deg)
                               else reward_settings.misaligned_launch
                               for launch in launches)}
    return parts


# Adım başı ödül ve bölüm sonu vuramama cezası, kalemleriyle:
#   datalink'le güdülen her füzem için datalink ödülü;
#   havada hiç füze yokken pasiflik cezası, ayrıca düşmandan uzağa uçuyorsam (|ATA| > 90°) uzaklaşma cezası;
#   manevra değişimi cezası; bölüm bittiğinde mavi sağ ama kırmızı düşmediyse vuramama cezası (no_kill).
def step_reward(runner, common, episode, reward_settings, is_maneuver_switched=False):
    picture = conditions.agent_picture(runner, common)
    is_idle = (not conditions.is_missile_in_flight(runner))
    is_retreating = (is_idle and picture.has_enemy and abs(picture.ata_deg) > RETREAT_ATA_DEG)
    is_over = (conditions.is_terminated(runner, common, episode)
               or conditions.is_truncated(runner, common, episode))
    is_running = (not is_over)
    is_no_kill = (is_over and not conditions.is_agent_down(runner, common)
                  and not conditions.is_enemy_down(runner, common))
    parts = {"vuramama": is_no_kill * reward_settings.no_kill,
             "datalink": is_running * conditions.datalink_missile_count(picture) * reward_settings.datalink,
             "uzaklaşma": (is_running and is_retreating) * reward_settings.retreat,
             "pasif": (is_running and is_idle) * reward_settings.idle_step,
             "manevra değişimi": (is_running and is_maneuver_switched) * reward_settings.maneuver_switch}
    return parts
