"""Ajanın eylem listesi: her numara bir eylem. Ağ bir numara seçer, mavi o eylemi uçar. İki biçim (common.yaml action_set):
  maneuvers        : her eylem bir manevra (C++ manevralarının Python karşılıkları); yana bağlı olanlar sağ ve sol iki eylem
  turn_throttle    : dönüş hızı + itki: düz ya da sol/sağ × g sınırı × gaz; irtifa savaş irtifasında sabit
Sıra eğitilmiş modelin parçasıdır: liste değişirse eski modeller kullanılamaz. Yeni eylem hep sona eklenir."""
from bvr_pilots.maneuvers import LEFT, RIGHT, Crank, Drag, Hold, Notch, Out, Pursuit, Turn, TurnStep
from bvr_pilots.profiles import THROTTLE_DEFAULT, THROTTLE_MRT
from otopilot_agent.settings import load_common


# [(eylem adı, manevra)] listesi; listedeki yer = eylem numarası. Ad kayıtta karar metni olur.
# Her bölümde yeniden kurulur, çünkü manevralar hafıza tutar (taraf, giriş yönü).
#   hold         : girişteki yönü koru (savaş irtifasında)
#   pure pursuit : burun düşmanda (yaklaş, WEZ'e gir)
#   crank        : düşmanı radar sınırında tutarak dön (füzemi datalink'le destekle, kapanmayı azalt)
#   notch        : gelen füzeye dik uç
#   drag         : gelen füzeye sırt dön
#   out          : düşmana kuyruk dön ve alçal (sonraki manevra savaş irtifasına geri tırmanır)
#   dön          : düşmandan bağımsız sürekli dönüş, 3 g (geometriyi ajan kurar)
# Gaz: art yakıcı yok, bütün manevralar askeri güç.
def maneuver_actions():
    actions = [
        ("hold", Hold()),
        ("pure pursuit", Pursuit("pure")),
        ("crank sol", Crank(LEFT)),
        ("crank sağ", Crank(RIGHT)),
        ("notch sol", Notch(LEFT)),
        ("notch sağ", Notch(RIGHT)),
        ("drag", Drag()),
        ("out", Out()),
        ("dön sol", Turn(LEFT)),
        ("dön sağ", Turn(RIGHT)),
    ]
    return actions


# Dönüş hızı + itki: düz ya da sol/sağ × g sınırı (dönüş hızını belirler) × gaz; irtifa savaş irtifasında sabit.
# 300 m/s'de dönüş hızı ≈ 2,1°/s (1,5 g), 5,3°/s (3 g), 7,3°/s (4 g). Gaz: seyir (THROTTLE_DEFAULT) ya da askeri güç
# (THROTTLE_MRT); art yakıcı yok. Düz, seçildiği anki burun yönünü tutar.
TURN_G_LIMITS = (4.0, 3.0, 1.5)
THROTTLE_CHOICES = (("seyir", THROTTLE_DEFAULT), ("askeri", THROTTLE_MRT))


def turn_throttle_actions():
    actions = []
    for throttle_name, throttle in THROTTLE_CHOICES:
        actions += [(f"sol {g_limit:g}g {throttle_name}", TurnStep(LEFT, g_limit, throttle)) for g_limit in TURN_G_LIMITS]
        actions.append((f"düz {throttle_name}", TurnStep(None, TurnStep.STRAIGHT_G_LIMIT, throttle)))
        actions += [(f"sağ {g_limit:g}g {throttle_name}", TurnStep(RIGHT, g_limit, throttle)) for g_limit in reversed(TURN_G_LIMITS)]
    return actions


ACTION_SETS = {"maneuvers": maneuver_actions, "turn_throttle": turn_throttle_actions}
ACTION_SET = load_common().action_set
if (ACTION_SET not in ACTION_SETS):
    raise ValueError(f"common.yaml action_set {tuple(ACTION_SETS)} olmalı: {ACTION_SET}")


# Seçili biçimin eylemleri; her bölümde yeniden kurulur (eylemler hafıza tutar).
def build_actions():
    actions = ACTION_SETS[ACTION_SET]()
    return actions


# Eylem adları ve sayısı: ortam action_space'i ACTION_COUNT ile kurar (ağın çıkış boyu).
ACTION_NAMES = [action_name for action_name, _ in build_actions()]
ACTION_COUNT = len(ACTION_NAMES)

# Ateş kararı: eylemin ikinci parçası, pilotun tetiği gibi. 0 = atma, 1 = at.
# Ardışık onay (common.yaml fire_confirm_steps): art arda o kadar "at" denince adımın ilk tick'inde tetik çekilir,
# sim atışı kabul ederse füze çıkar. Tetik maskesi (training/policy.py): hazır füze + WEZ + radar gimbal + 10 s bekleme
# sağlanmıyorsa "at" maskelenir (aviyonik izin vermiyor), yalnız "atma" açık kalır; kilitli adım onay sayacını sıfırlar.
# Sınav ve gerçek kullanım deterministik: P(at) > %50 ise "at" der. Eğitimde PPO P(at) ile zar atar (keşif).
# Onay, ılık olasılığın eğitimde de atmamasını sağlar (%26 ile 2'li onay ~37 s bekler): ajan atmak istediği yerde P(at)'yi
# %100'e, istemediği yerde %0'a iter; eğitimdeki zarlı davranış sınavdaki deterministik davranışa yaklaşır.
FIRE_CHOICE_NAMES = ("atma", "at")
FIRE_CHOICE_COUNT = len(FIRE_CHOICE_NAMES)
FIRE_INDEX = 1                       # "at" seçeneğinin numarası
