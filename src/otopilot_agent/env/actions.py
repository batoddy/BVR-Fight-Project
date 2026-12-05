"""Ajanın eylem listesi: her numara bir manevra. Yana bağlı manevralar sağ ve sol iki ayrı eylem (tarafı ajan seçer).
Liste her bölümde yeniden kurulur: manevralar hafıza tutar (taraf, giriş yönü, giriş menzili).
Sıra eğitilmiş modelin parçasıdır: yeni eylem hep sona eklenir."""
from otopilot_agent.maneuvers import (LEFT, RIGHT, Beam, Commit, Crank, Drag, Flank, Hold, KeepCourse, Notch, Out,
                                      Pursuit, Recommit)

FLANK_TA_DEG = 50.0   # C++ flank.hpp varsayılan hedef TA'sı


def build_actions():
    """[(eylem adı, manevra)]. Ad kayıtta karar metni olur."""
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
        (f"flank +{FLANK_TA_DEG:g}", Flank(FLANK_TA_DEG)),      # düşmanın burnunun sağında
        (f"flank -{FLANK_TA_DEG:g}", Flank(-FLANK_TA_DEG)),     # düşmanın burnunun solunda
        ("pure pursuit", Pursuit("pure")),
        ("lag pursuit", Pursuit("lag")),
        ("lead pursuit", Pursuit("lead")),
        ("collision", Pursuit("collision")),
    ]
    return actions


ACTION_NAMES = [action_name for action_name, _ in build_actions()]
ACTION_COUNT = len(ACTION_NAMES)
