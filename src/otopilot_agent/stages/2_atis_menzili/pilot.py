"""2. aşama, atış menzili: kırmızı maviyi kovalar; füzesi yok, mavinin füzesi gelince savunur, sonra geri döner."""
from otopilot_agent.maneuvers import LEFT, RIGHT, Drag, Notch
from otopilot_agent.pilots import NormalPilot

DEFENSE_TIME_BAND_S = (20.0, 40.0)   # mavinin füzesinin varmasına bu kadar kala savunur (tasarım tercihi, kaynaksız)


# Normal düşmanın füzesiz hâli: atış oranı kullanılmaz (füzesi yok). Savunma türü ve zamanı her bölümde rastgele.
def enemy_pilot(rng):
    is_notch = (rng.random() < 0.5)
    defense_time_s = float(rng.uniform(*DEFENSE_TIME_BAND_S))
    pilot = NormalPilot(fire_fraction=1.0, defense=Notch() if is_notch else Drag(), defense_time_s=defense_time_s,
                        crank_side=LEFT if (rng.random() < 0.5) else RIGHT)
    description = f"{'notch' if is_notch else 'drag'} {defense_time_s:.0f} s"
    return pilot, description
