"""Ödül: doğru davranışa ödül, yanlış davranışa ceza. Bir adımın ödülü üç parçanın toplamı:
  olaylar : bu adımda olanlar (adımdan önceki ve sonraki sayımların farkı)
              mavi vuruldu −, kırmızı düştü +, kırmızının füzesi ıskaladı +, bölüm "atış yok" ile bitti −,
              füzem pitbull'a girdi +, füzemin datalink'i pitbull'dan önce koptu −
  atışlar : bu adımda atılan her füze: atış cezası + açı (ATA) ödülü ya da cezası + yakınlık ödülü.
            Füze atmak belirgin bir maliyetle başlar; doğru açıyla atılıp pitbull'a kadar datalink'le desteklenince
            maliyet ancak sıfıra yaklaşır, asıl net kazanç vuruştan gelir (boşa füze sallamak ödül kazandırmaz).
            WEZ, radar gimbal ve salvo bekleme süresi tetik maskesiyle korunur (training/policy.py).
  adım    : datalink'teki her füzem için + (pitbull'a kadar füzeyi desteklemek);
            havada hiç füze yokken kırmızı radarımın dışındaysa − (kaçıp oyalanmak). Kırmızının füzesi havadayken
            radar cezası yok: notch ve drag radarı kırmızıdan çevirir, savunma cezalanmaz.
Değerler common.yaml → reward; aşamalar arası sabit.
Her parça kalemlerine ayrılmış bir sözlük döner ({kalem: değer}); adımın ödülü kalemlerin toplamıdır.
Kalem dökümü rapora, TensorBoard'a ve sınav kayıtlarına gider: ajanın ödülü nereden topladığı görülür."""
from dataclasses import dataclass

from otopilot_agent.env import conditions

REWARD_PARTS = ("vurulma", "vurma", "düşman ıskası", "angajman yok", "pitbull", "datalink kopması", "atış", "atış açısı",
                "yakın atış", "datalink", "radar")
REWARD_GROUPS = {"sonuç": ("vurulma", "vurma", "düşman ıskası", "angajman yok"),   # raporun grafiği için kalemlerin grupları
                 "atış": ("atış", "atış açısı", "yakın atış"),
                 "pitbull": ("pitbull",),
                 "datalink": ("datalink", "datalink kopması"),
                 "radar": ("radar",)}


# Olay ödülünün sayımları: adımdan önce ve sonra okunur, fark o adımda olanlardır.
@dataclass(frozen=True)
class EventCounts:
    is_agent_down: bool
    is_enemy_down: bool
    is_no_engagement: bool
    enemy_missed_count: int
    pitbull_count: int
    datalink_lost_count: int


def event_counts(runner, common, episode):
    picture = conditions.agent_picture(runner, common)
    counts = EventCounts(is_agent_down=conditions.is_agent_down(runner, common),
                         is_enemy_down=conditions.is_enemy_down(runner, common),
                         is_no_engagement=(conditions.episode_outcome(runner, common, episode) == "atış yok"),
                         enemy_missed_count=conditions.enemy_missed_count(picture),
                         pitbull_count=conditions.pitbull_count(picture),
                         datalink_lost_count=conditions.datalink_lost_count(picture))
    return counts


# Bu adımdaki olayların ödülü, kalemleriyle.
def event_reward(counts_before, counts_after, reward_settings):
    parts = {"vurulma": (counts_after.is_agent_down and not counts_before.is_agent_down) * reward_settings.hit,
             "vurma": (counts_after.is_enemy_down and not counts_before.is_enemy_down) * reward_settings.enemy_down,
             "düşman ıskası": ((counts_after.enemy_missed_count - counts_before.enemy_missed_count)
                               * reward_settings.enemy_missile_missed),
             "angajman yok": ((counts_after.is_no_engagement and not counts_before.is_no_engagement)
                              * reward_settings.no_engagement),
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


# Adım başı ödül, kalemleriyle: datalink'teki füzelerim +, havada füze yokken kırmızı radarımın dışındaysa −.
# Bölüm bittiyse 0.
def step_reward(runner, common, episode, reward_settings):
    picture = conditions.agent_picture(runner, common)
    is_radar_off = (not conditions.is_missile_in_flight(runner) and not conditions.is_enemy_in_radar(picture))
    is_running = (not conditions.is_terminated(runner, common, episode))
    parts = {"datalink": is_running * conditions.datalink_missile_count(picture) * reward_settings.datalink,
             "radar": (is_running and is_radar_off) * reward_settings.radar_off}
    return parts
