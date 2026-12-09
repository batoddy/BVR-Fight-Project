"""Ajanın eylem listesi: her numara bir manevra. Ağ bir numara seçer, mavi o manevrayı uçar.
Yana bağlı manevralar sağ ve sol iki ayrı eylemdir: tarafı ajan seçer.
Sıra eğitilmiş modelin parçasıdır: liste değişirse eski modeller kullanılamaz. Yeni eylem hep sona eklenir."""
from otopilot_agent.maneuvers import LEFT, RIGHT, Crank, Drag, Hold, Notch, Out, Pursuit, RecommitPursuit


# [(eylem adı, manevra)] listesi; listedeki yer = eylem numarası. Ad kayıtta karar metni olur.
# Her bölümde yeniden kurulur, çünkü manevralar hafıza tutar (taraf, giriş yönü).
#   hold         : girişteki yön ve irtifayı koru
#   pure pursuit : burun düşmanda (yaklaş, WEZ'e gir)
#   crank        : düşmanı radar sınırında tutarak dön (füzemi datalink'le destekle, kapanmayı azalt)
#   notch        : gelen füzeye dik uç
#   drag         : gelen füzeye sırt dön
#   out          : düşmana kuyruk dön ve alçal
#   recommit     : atış açısına sert dön (art yakıcı), varınca pure pursuit (RecommitPursuit, ajana özgü)
def build_actions():
    actions = [
        ("hold", Hold()),
        ("pure pursuit", Pursuit("pure")),
        ("crank sol", Crank(LEFT)),
        ("crank sağ", Crank(RIGHT)),
        ("notch sol", Notch(LEFT)),
        ("notch sağ", Notch(RIGHT)),
        ("drag", Drag()),
        ("out", Out()),
        ("recommit sol", RecommitPursuit(LEFT)),
        ("recommit sağ", RecommitPursuit(RIGHT)),
    ]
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
