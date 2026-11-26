# -*- coding: utf-8 -*-
# Otopilot FSM diyagramlari. Calistir: .venv\Scripts\python.exe ciz.py
import os, textwrap
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Rectangle

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
DPI = 150
plt.rcParams["font.family"] = "DejaVu Sans"

STYLE = {
    "neutral": ("#ececec", "#444444"),
    "amber": ("#ffe0a3", "#b36b00"),
    "blue": ("#cfe6fa", "#1f5f9a"),
    "red": ("#f4a6a6", "#a01010"),
}
# kisa anahtar: (ad, grup, karar fonksiyonu)
S = {
    "CM": ("COMMIT", "neutral", "decide::fire_timing"),
    "SU": ("SUPPORT", "neutral", "decide::when_to_stop_support"),
    "CH": ("CHASE", "neutral", "decide::keep_chasing"),
    "RE": ("RECOMMIT", "neutral", "decide::recommit_timing"),
    "TR": ("TRADE", "amber", "decide::trade_break_point"),
    "SW": ("SUPPORT_W_THREAT", "amber", "decide::when_to_stop_support_with_threat"),
    "DE": ("DEFEND", "amber", "decide::defense_type"),
    "OU": ("OUT", "amber", "karar yok, out manevrasi"),
    "MI": ("REASSESS_MID_ENGAGEMENT", "blue", "decide::next_after_my_missile"),
    "AO": ("REASSESS_AFTER_OUT", "blue", "decide::recommit_or_leave"),
    "AD": ("REASSESS_AFTER_DEFENCE", "blue", "decide::next_after_defence"),
    "CO": ("REASSESS_ENEMY_COLD", "blue", "decide::chase_or_let_go"),
    "AB": ("ABORT", "red", "son state, cikisi yok"),
}
S["OU"] = ("OUT", "amber", "karar yok (out manevrası)")
S["AB"] = ("ABORT", "red", "son state, çıkışı yok")

# (kaynak, hedef, kisa kosul)
E = [
    ("START", "CM", "başlangıç"),
    ("CM", "SU", "FireAndSupport: ateş"),
    ("CM", "MI", "ReassessMidEngagement: füze yok"),
    ("CM", "CO", "ReassessEnemyCold: düşman cold"),
    ("SU", "OU", "Out: DOR / pitbull DOR'dan sonra"),
    ("SU", "MI", "ReassessMidEngagement: füzem bitti / pitbull / yetişemiyor"),
    ("SU", "CO", "ReassessEnemyCold: düşman cold"),
    ("SW", "MI", "ReassessMidEngagement: füzem pitbull / lost"),
    ("SW", "DE", "Defend: üst kural"),
    ("TR", "SW", "FireAndSupportWithThreat: bekleme bitti, ateş"),
    ("TR", "SW", "SupportWithThreat: füzem önce pitbull olur"),
    ("TR", "DE", "Defend: savun"),
    ("DE", "AD", "EndDefense: tehlike geçti"),
    ("OU", "DE", "dönüş bitti + tehdit var"),
    ("OU", "AO", "dönüş bitti"),
    ("CH", "SU", "FireAndSupport: ateş"),
    ("CH", "CM", "EnemyTurnedHot: düşman bana döndü"),
    ("CH", "OU", "GiveUp: kovalamayı bırak"),
    ("RE", "CM", "recommit dönüşü bitti"),
    ("MI", "CM", "Reengage"),
    ("MI", "OU", "Out"),
    ("MI", "AB", "Abort"),
    ("AO", "RE", "Recommit"),
    ("AO", "AB", "Abort"),
    ("AD", "CM", "Reengage"),
    ("AD", "OU", "Out"),
    ("AD", "AB", "Abort"),
    ("CO", "CH", "Chase"),
    ("CO", "OU", "LetGo"),
    ("CO", "AB", "Abort"),
]
assert len(E) == 30

STAYS = {
    "CM": ["HoldFire: yaklaşmaya devam"],
    "SU": ["KeepSupporting"],
    "SW": ["KeepSupporting"],
    "TR": ["WaitToFire: yaklaş, bekle", "FireNow: ateş, Trade'de kal"],
    "DE": ["Beam / Drag / Notch"],
    "OU": ["dönüş sürüyor"],
    "CH": ["KeepChasing"],
    "RE": ["Wait: hold", "Recommit: dönüş sürüyor"],
}
INTERRUPT_IN = {  # check_threat ile girilebilen state'ler
    "TR": "check_threat → trade_or_defend → TRADE",
    "DE": "check_threat → trade_or_defend → DEFEND",
}

W, H = 4.6, 1.3
HW, HH = W / 2, H / 2

def label_of(k):
    return "START" if k == "START" else S[k][0]

def box(ax, cx, cy, key, w=W, h=H, fs=11, lw=2.0, ls="-"):
    fc, ec = STYLE[S[key][1]]
    ax.add_patch(FancyBboxPatch((cx - w / 2, cy - h / 2), w, h, boxstyle="round,pad=0.02,rounding_size=0.25",
                                fc=fc, ec=ec, lw=lw, ls=ls, zorder=3))
    ax.text(cx, cy, S[key][0].replace("_", "_​"), ha="center", va="center", fontsize=fs,
            fontweight="bold", color="#111111", zorder=4)

# ---------------------------------------------------------------- Resim 1
C = {"CM": (4, 10), "SU": (12, 10), "OU": (19, 10), "DE": (26, 10), "AD": (26, 14.5),
     "CO": (8, 15), "CH": (16, 15), "RE": (4, 5.5), "MI": (12, 5.5), "AO": (19, 5.5),
     "SW": (16, 1.5), "TR": (23, 1.5), "AB": (16, -2.2)}
HWK = {k: HW for k in C}
HWK["AB"] = 4.0

def top(k, x): return (x, C[k][1] + HH)
def bot(k, x): return (x, C[k][1] - HH)
def lft(k, y): return (C[k][0] - HWK[k], y)
def rgt(k, y): return (C[k][0] + HWK[k], y)

P = [
    [(-0.9, 10), lft("CM", 10)],
    [rgt("CM", 10), lft("SU", 10)],
    [bot("CM", 5.2), top("MI", 10.4)],
    [top("CM", 5.0), bot("CO", 6.4)],
    [rgt("SU", 10), lft("OU", 10)],
    [bot("SU", 13.0), top("MI", 13.0)],
    [top("SU", 10.5), bot("CO", 8.2)],
    [top("SW", 14.6), bot("MI", 13.6)],
    [bot("SW", 17.2), (17.2, 0.1), (27.3, 0.1), bot("DE", 27.3)],
    [lft("TR", 2.0), rgt("SW", 2.0)],
    [lft("TR", 1.0), rgt("SW", 1.0)],
    [top("TR", 24.5), bot("DE", 24.5)],
    [top("DE", 26), bot("AD", 26)],
    [rgt("OU", 10), lft("DE", 10)],
    [bot("OU", 19.5), top("AO", 19.5)],
    [bot("CH", 14.6), top("SU", 13.4)],
    [top("CH", 16), (16, 16.2), (3.4, 16.2), top("CM", 3.4)],
    [bot("CH", 17.8), top("OU", 18.2)],
    [top("RE", 3.0), bot("CM", 3.0)],
    [top("MI", 11.4), bot("CM", 6.0)],
    [rgt("MI", 5.8), bot("OU", 17.2)],
    [bot("MI", 12.6), top("AB", 12.6)],
    [bot("AO", 17.8), (17.8, 3.4), (4.0, 3.4), bot("RE", 4.0)],
    [bot("AO", 19.0), top("AB", 19.0)],
    [top("AD", 26.0), (26.0, 17.4), (2.4, 17.4), top("CM", 2.4)],
    [bot("AD", 24.5), top("OU", 20.6)],
    [rgt("AD", 14.5), (29.5, 14.5), (29.5, -3.6), (17.5, -3.6), bot("AB", 17.5)],
    [rgt("CO", 15), lft("CH", 15)],
    [bot("CO", 9.9), top("OU", 17.0)],
    [lft("CO", 15), (-1.8, 15), (-1.8, -4.4), (14.5, -4.4), bot("AB", 14.5)],
]
assert len(P) == 30

def seg_mid(pts, idx=None):
    best, bl = 0, -1
    for i in range(len(pts) - 1):
        l = abs(pts[i + 1][0] - pts[i][0]) + abs(pts[i + 1][1] - pts[i][1])
        if l > bl:
            best, bl = i, l
    a, b = pts[best], pts[best + 1]
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)

def cond_short(c):
    return c

def draw_poly(ax, pts, color, lw=1.9, z=2):
    for i in range(len(pts) - 2):
        ax.plot([pts[i][0], pts[i + 1][0]], [pts[i][1], pts[i + 1][1]], color=color, lw=lw,
                solid_capstyle="round", zorder=z)
    ax.add_patch(FancyArrowPatch(pts[-2], pts[-1], arrowstyle="-|>", mutation_scale=22, lw=lw,
                                 color=color, shrinkA=0, shrinkB=0, zorder=z))

def resim1():
    fig = plt.figure(figsize=(36, 20), dpi=DPI, facecolor="white")
    ax = fig.add_axes([0.0, 0.0, 0.64, 1.0])
    ax.set_xlim(-3.5, 31)
    ax.set_ylim(-5.5, 18.8)
    ax.set_aspect("equal")
    ax.axis("off")
    for k, (cx, cy) in C.items():
        box(ax, cx, cy, k, w=2 * HWK[k], fs=11.5)
    ax.text(-0.9, 10.9, "START", fontsize=11, ha="center", va="bottom", fontweight="bold")
    ax.add_patch(plt.Circle((-0.9, 10), 0.18, color="black", zorder=4))
    for i, (e, pts) in enumerate(zip(E, P), start=1):
        col = STYLE[S[e[0]][1]][1] if e[0] != "START" else "#222222"
        draw_poly(ax, pts, col)
        x, y = seg_mid(pts)
        if i == 10:
            x = x - 0.0
        ax.text(x, y, str(i), ha="center", va="center", fontsize=11, fontweight="bold", zorder=6,
                bbox=dict(boxstyle="circle,pad=0.22", fc="white", ec=col, lw=1.6))
    ax.set_title("Otopilot FSM genel akış (kesintiler hariç) — ok üstündeki numara, sağdaki tablodaki geçişi gösterir",
                 fontsize=15, fontweight="bold", loc="left", x=0.02)
    # lejant
    lg = fig.add_axes([0.655, 0.02, 0.34, 0.95])
    lg.axis("off")
    lg.set_xlim(0, 1)
    lg.set_ylim(0, 1)
    n = len(E)
    lg.text(0, 1.0, "Geçiş tablosu (no  KAYNAK → HEDEF : koşul)", fontsize=13, fontweight="bold", va="top")
    step = 0.94 / (n + 1)
    for i, e in enumerate(E, start=1):
        y = 0.97 - i * step
        col = STYLE[S[e[0]][1]][1] if e[0] != "START" else "#222222"
        lg.text(0.0, y, "%d" % i, fontsize=11.5, fontweight="bold", va="center", ha="center",
                bbox=dict(boxstyle="circle,pad=0.2", fc="white", ec=col, lw=1.5))
        txt = "%s → %s : %s" % (label_of(e[0]), label_of(e[1]), e[2])
        lg.text(0.03, y, txt, fontsize=11, va="center", ha="left")
    fig.savefig(os.path.join(OUT_DIR, "01_genel_akis.png"), dpi=DPI)
    plt.close(fig)

# ---------------------------------------------------------------- Resim 2
ORDER = ["CM", "SU", "SW", "TR", "DE", "OU", "CH", "RE", "MI", "AO", "AD", "CO", "AB"]
Y_ORDER = {k: i for i, k in enumerate(["CM", "SU", "CH", "RE", "TR", "SW", "DE", "OU", "MI", "AO", "AD", "CO", "AB"])}

def panel(ax, key):
    ax.set_xlim(0, 30)
    ax.set_ylim(0, 17)
    ax.set_aspect("equal")
    ax.axis("off")
    ins = [(e[0], e[2]) for e in E if e[1] == key]
    outs = [(e[1], e[2]) for e in E if e[0] == key]
    n = max(len(ins), len(outs), 1)
    cy = 8.5
    bh = max(2.4, n * 0.9 + 0.8)
    bw = 7.0
    cx = 15.0
    ax.add_patch(Rectangle((0.05, 0.05), 29.9, 16.9, fc="#fafafa", ec="#bbbbbb", lw=1.2, zorder=0))
    box(ax, cx, cy, key, w=bw, h=bh, fs=11, lw=2.6)
    ax.text(cx, 16.2, "%s" % S[key][0], ha="center", va="center", fontsize=13, fontweight="bold")
    ax.text(cx, 15.2, S[key][2], ha="center", va="center", fontsize=9.5, color="#333333", style="italic")
    spacing = 2.9

    def side(items, left):
        m = len(items)
        for j, (other, cond) in enumerate(items):
            yo = cy + (m - 1) / 2 * spacing - j * spacing
            yp = cy + ((m - 1) / 2 - j) * (bh - 0.9) / max(m - 1, 1) if m > 1 else cy
            if left:
                x0, x1 = 6.0, cx - bw / 2
            else:
                x0, x1 = cx + bw / 2, 24.0
            y0, y1 = (yo, yp) if left else (yp, yo)
            if other == "START":
                ax.add_patch(plt.Circle((3.0, yo), 0.45, color="black", zorder=4))
                ax.text(3.0, yo + 0.9, "START", ha="center", va="bottom", fontsize=10, fontweight="bold")
                bx0 = 3.45
            else:
                bxc = 3.0 if left else 27.0
                box(ax, bxc, yo, other, w=6.0, h=1.5, fs=7.6, lw=1.8)
                bx0 = None
            col = STYLE[S[other][1]][1] if (left and other != "START") else (STYLE[S[key][1]][1] if left else STYLE[S[key][1]][1])
            if left:
                p0 = (6.0 if other != "START" else 3.45, yo)
                p1 = (cx - bw / 2, yp)
            else:
                p0 = (cx + bw / 2, yp)
                p1 = (24.0, yo)
            ax.add_patch(FancyArrowPatch(p0, p1, arrowstyle="-|>", mutation_scale=20, lw=1.9, color=col,
                                         shrinkA=0, shrinkB=0, zorder=2))
            mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
            txt = "\n".join(textwrap.wrap(cond, 24))
            ax.text(mx, my + 0.3, txt, ha="center", va="bottom", fontsize=8.6, color="#111111", zorder=5,
                    linespacing=1.05)
    side(ins, True)
    side(outs, False)
    ytxt = cy - bh / 2 - 0.7
    lines = []
    if STAYS.get(key):
        lines.append("kalır: " + " | ".join(STAYS[key]))
    if not outs:
        lines.append("ÇIKIŞ YOK (son state)")
    for ln in lines:
        wrapped = textwrap.wrap(ln, 38)
        for w_ in wrapped:
            ax.text(cx, ytxt, w_, ha="center", va="top", fontsize=9.2, color="#222222", zorder=5,
                    bbox=dict(boxstyle="round,pad=0.15", fc="#fffbe6", ec="#c8b560", lw=0.8))
            ytxt -= 1.1
    notes = []
    if key in INTERRUPT_IN:
        notes.append("ayrıca kesintiyle girilir: " + INTERRUPT_IN[key])
    if key == "AB":
        notes.append("ayrıca check_abort ile (ABORT dışı her state, MAR ihlali)")
    if key not in ("TR", "DE", "AB", "OU", "SW"):
        notes.append("check_threat kesintisi bu state'te çalışır")
    notes_txt = notes
    yb = 1.3
    for nt in reversed(notes_txt):
        ax.text(cx, yb, "\n".join(textwrap.wrap(nt, 60)), ha="center", va="bottom", fontsize=8.4, color="#666666")
        yb += 1.1
    # gelen / giden basliklari
    ax.text(3.0, 13.9 if n < 4 else 15.0, "GİRENLER", ha="center", fontsize=9, color="#777777", fontweight="bold")
    ax.text(27.0, 13.9 if n < 4 else 15.0, "GİTTİĞİ YERLER", ha="center", fontsize=9, color="#777777", fontweight="bold")
    if not ins:
        ax.text(3.0, cy, "(giren yok)", ha="center", va="center", fontsize=9, color="#888888")
    if not outs:
        ax.text(27.0, cy, "(çıkış yok)", ha="center", va="center", fontsize=9, color="#888888")

def resim2(name, keys, rows, title):
    cols = 2
    fig, axes = plt.subplots(rows, cols, figsize=(24, 6.9 * rows + 0.8), dpi=DPI, facecolor="white")
    axes = axes.flatten()
    for a in axes:
        a.axis("off")
    for a, k in zip(axes, keys):
        panel(a, k)
    fig.suptitle(title, fontsize=17, fontweight="bold", y=0.995)
    fig.subplots_adjust(left=0.01, right=0.99, top=1 - 0.8 / (6.9 * rows + 0.8), bottom=0.005, hspace=0.04, wspace=0.03)
    fig.savefig(os.path.join(OUT_DIR, name), dpi=DPI)
    plt.close(fig)

# ---------------------------------------------------------------- Resim 3
def resim3():
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(26, 22), dpi=DPI, facecolor="white",
                                 gridspec_kw={"height_ratios": [1, 1.25]})
    # --- check_abort
    ax = a1
    ax.set_xlim(0, 40); ax.set_ylim(0, 12); ax.set_aspect("equal"); ax.axis("off")
    ax.set_title("Kesinti 1: check_abort — her adımda, state'in kendi adımından ÖNCE", fontsize=16, fontweight="bold", loc="left")
    ax.add_patch(Rectangle((0.5, 0.8), 24, 10, fc="#fafafa", ec="#999999", lw=1.5, ls="--"))
    ax.text(12.5, 10.2, "çalıştığı state'ler: ABORT dışındaki 12 state", ha="center", fontsize=13, fontweight="bold")
    names = [k for k in ["CM", "SU", "CH", "RE", "TR", "SW", "DE", "OU", "MI", "AO", "AD", "CO"]]
    for i, k in enumerate(names):
        r, c = divmod(i, 3)
        box(ax, 4.5 + c * 8, 8.0 - r * 2.2, k, w=7.4, h=1.5, fs=8.6, lw=1.6)
    ax.add_patch(FancyArrowPatch((24.5, 5.8), (31.5, 5.8), arrowstyle="-|>", mutation_scale=30, lw=3, color="#a01010",
                                 shrinkA=0, shrinkB=0))
    ax.text(28, 6.3, "MAR ihlali", ha="center", va="bottom", fontsize=14, fontweight="bold")
    ax.text(28, 5.3, "(decide::is_abort_needed\n= Abort)", ha="center", va="top", fontsize=10.5)
    box(ax, 36, 5.8, "AB", w=7, h=2.4, fs=14, lw=2.6)
    ax.text(36, 3.8, "son state, çıkışı yok", ha="center", fontsize=10.5)
    # --- check_threat
    ax = a2
    ax.set_xlim(0, 40); ax.set_ylim(-4, 14); ax.set_aspect("equal"); ax.axis("off")
    ax.set_title("Kesinti 2: check_threat — her adımda, state'in kendi adımından ÖNCE (check_abort'tan sonra)", fontsize=16, fontweight="bold", loc="left")
    ax.add_patch(Rectangle((0.5, 3.0), 18, 10.4, fc="#fafafa", ec="#999999", lw=1.5, ls="--"))
    ax.text(9.5, 12.5, "çalıştığı state'ler (8)", ha="center", fontsize=13, fontweight="bold")
    names = ["CM", "SU", "CH", "RE", "MI", "AO", "AD", "CO"]
    for i, k in enumerate(names):
        r, c = divmod(i, 2)
        box(ax, 5 + c * 9, 10.6 - r * 2.3, k, w=8.2, h=1.5, fs=8.6, lw=1.6)
    ax.add_patch(FancyArrowPatch((18.5, 8.2), (23.0, 8.2), arrowstyle="-|>", mutation_scale=30, lw=3, color="#444444",
                                 shrinkA=0, shrinkB=0))
    ax.text(20.75, 8.8, "aktif tehdit", ha="center", va="bottom", fontsize=12, fontweight="bold")
    ax.add_patch(FancyBboxPatch((23.0, 6.9), 7.5, 2.6, boxstyle="round,pad=0.02,rounding_size=0.4", fc="#ffffff", ec="#444444", lw=2.2))
    ax.text(26.75, 8.2, "decide::\ntrade_or_defend", ha="center", va="center", fontsize=12, fontweight="bold")
    ax.add_patch(FancyArrowPatch((30.5, 9.0), (33.6, 11.0), arrowstyle="-|>", mutation_scale=28, lw=3, color="#b36b00",
                                 shrinkA=0, shrinkB=0))
    ax.text(31.5, 10.6, "Trade", ha="center", va="bottom", fontsize=13, fontweight="bold")
    box(ax, 36.5, 11.4, "TR", w=5.6, h=1.8, fs=11, lw=2.6)
    ax.add_patch(FancyArrowPatch((30.5, 7.4), (33.6, 5.4), arrowstyle="-|>", mutation_scale=28, lw=3, color="#b36b00",
                                 shrinkA=0, shrinkB=0))
    ax.text(31.5, 5.5, "Defend", ha="center", va="top", fontsize=13, fontweight="bold")
    box(ax, 36.5, 5.0, "DE", w=5.6, h=1.8, fs=11, lw=2.6)
    ax.add_patch(Rectangle((0.5, -3.5), 39, 5.6, fc="#fffbe6", ec="#c8b560", lw=1.2))
    ax.text(1.0, 1.5, "check_threat ÇALIŞMAZ:", fontsize=12, fontweight="bold", va="top")
    for i, k in enumerate(["OU", "AB", "DE", "TR", "SW"]):
        box(ax, 4.5 + i * 7.8, -1.4, k, w=7.0, h=1.5, fs=8.2, lw=1.6)
    ax.text(1.0, -3.1, "(OUT: dönüş bitmeden bölünmez; ABORT: son state; DEFEND / TRADE / SUPPORT_W_THREAT: tehdit zaten biliniyor, kendi kararı yönlendirir)",
            fontsize=9.5, va="bottom")
    fig.subplots_adjust(left=0.01, right=0.99, top=0.96, bottom=0.01, hspace=0.12)
    fig.savefig(os.path.join(OUT_DIR, "03_kesintiler.png"), dpi=DPI)
    plt.close(fig)

if __name__ == "__main__":
    resim1()
    resim2("02a_state_kartlari.png", ["CM", "SU", "SW", "TR", "DE", "OU"], 3, "State kartları 1/2 — soldan gelenler, sağa gidenler (30 geçiş)")
    resim2("02b_state_kartlari.png", ["CH", "RE", "MI", "AO", "AD", "CO", "AB"], 4, "State kartları 2/2 — soldan gelenler, sağa gidenler (30 geçiş)")
    resim3()
    print("tamam, geçiş sayısı:", len(E))
