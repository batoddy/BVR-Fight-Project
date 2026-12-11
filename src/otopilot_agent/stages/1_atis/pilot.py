"""1. aşama, atış: kırmızı maviyi kovalar; füzesi yok. Mavinin füzesi gelince crank'le yana açılır, füze bitince yeniden
kovalar (pilots.ReactingPilot). Datalink'i koparılan füze yön değiştiren hedefi ıskalar: ajan atıştan sonra crank'le
desteklemeyi öğrenir."""
from bvr_pilots.maneuvers import LEFT, RIGHT
from bvr_pilots.pilots import ReactingPilot


# Kırmızının pilotu ve rapor için açıklaması. rng: bölümün rastgele üreteci (sınavda sabit tohumlu).
# exam_flight_index: sınav uçuşunun sırası (eğitimde None); bu aşamada kullanılmaz.
def enemy_pilot(rng, exam_flight_index=None):
    crank_side = LEFT if (rng.random() < 0.5) else RIGHT
    pilot = ReactingPilot(crank_side)
    description = f"kovalar, füzeye crank {'sol' if crank_side == LEFT else 'sağ'}"
    return pilot, description
