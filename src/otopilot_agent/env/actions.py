"""Ajanın eylem listesi: her numara bir manevra. Ağ bir numara seçer, mavi o manevrayı uçar.
Yana bağlı manevralar sağ ve sol iki ayrı eylemdir: tarafı ajan seçer.
Sıra eğitilmiş modelin parçasıdır: eylem 7 her zaman "crank sol" olmalı. Yeni eylem hep sona eklenir."""
from otopilot_agent.maneuvers import (LEFT, RIGHT, Beam, Commit, Crank, Drag, Flank, Hold, KeepCourse, Notch, Out,
                                      Pursuit, Recommit)

FLANK_TA_DEG = 50.0   # C++ flank.hpp varsayılan hedef TA'sı


# [(eylem adı, manevra)] listesi; listedeki yer = eylem numarası. Ad kayıtta karar metni olur.
# Her bölümde yeniden kurulur, çünkü manevralar hafıza tutar (taraf, giriş yönü, giriş menzili).
# flank +50: düşmanın burnunun sağında kal; flank -50: solunda kal.
def build_actions():
    actions = [
        ("düz uç", KeepCourse()),
        ("hold", Hold()),
        ("out", Out()),
        ("commit", Commit()),
        ("drag", Drag()),
        ("recommit sol", Recommit(LEFT)),
        ("recommit sağ", Recommit(RIGHT)),
        ("crank sol", Crank(LEFT)),
        ("crank sağ", Crank(RIGHT)),
        ("beam sol", Beam(LEFT)),
        ("beam sağ", Beam(RIGHT)),
        ("notch sol", Notch(LEFT)),
        ("notch sağ", Notch(RIGHT)),
        (f"flank +{FLANK_TA_DEG:g}", Flank(FLANK_TA_DEG)),
        (f"flank -{FLANK_TA_DEG:g}", Flank(-FLANK_TA_DEG)),
        ("pure pursuit", Pursuit("pure")),
        ("lag pursuit", Pursuit("lag")),
        ("lead pursuit", Pursuit("lead")),
        ("collision", Pursuit("collision")),
    ]
    return actions


# Eylem adları ve sayısı: ortam action_space'i ACTION_COUNT ile kurar (ağın çıkış boyu).
ACTION_NAMES = [action_name for action_name, _ in build_actions()]
ACTION_COUNT = len(ACTION_NAMES)

# Ateş kararı: eylemin ikinci parçası. 0 = atma, 1 = at (hazır füze ve görünen düşman varsa).
FIRE_CHOICE_COUNT = 2
