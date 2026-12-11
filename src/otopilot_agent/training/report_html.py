"""Görsel rapor: her aşama klasörüne rapor.html, deney klasörüne aşamaları bağlayan rapor.html.
Her sınavdan sonra baştan yazılır; tarayıcıda açık sayfa dakikada bir kendini yeniler.
Grafikler Python'da SVG olarak üretilir (JavaScript yok, dış kütüphane yok): dosya tek başına, internetsiz açılır.
Bir noktanın üzerine gelince değeri görünür (SVG title). Her grafiğin verisi aşağıdaki tablolarda da var.

Renkler: veri görselleştirme rehberinin doğrulanmış kategorik sırası (açık ve koyu tema ayrı); bir seri hep aynı rengi alır.
Gruplar 8 rengi aşmaz: manevralar sağ/sol birleştirilerek 7, ödül kalemleri 5 grup, girdiler 5 grup."""
import html
import json

from otopilot_agent.env.reward import REWARD_GROUPS, REWARD_PARTS

REFRESH_SECONDS = 60
MANEUVER_GROUPS = {"hold": ("hold",), "pure pursuit": ("pure pursuit",), "crank": ("crank sol", "crank sağ"),
                   "notch": ("notch sol", "notch sağ"), "drag": ("drag",), "out": ("out",),
                   "dön": ("dön sol", "dön sağ")}
INPUT_GROUPS = ("kendim", "düşman uçak", "düşman füzeleri", "füze sayıları", "kendi füzelerim", "son eylem")
HEAD_TITLES = {"manevra": "manevra kararı", "ateş": "ateş kararı (atış mümkünken)", "beklenti": "beklenti V(s)"}
CHART_WIDTH = 640
CHART_HEIGHT = 220
MARGIN_LEFT = 52
MARGIN_RIGHT = 16
MARGIN_TOP = 12
MARGIN_BOTTOM = 28
SUMMARY_FILE = "ozet.json"

STYLE = """
.viz-root { color-scheme: light; --surface-1: #ffffff; --surface-2: #f5f5f5; --text-primary: #191919;
  --text-secondary: #666666; --grid: #e6e6e6; --axis: #b3b3b3;
  --series-1: #257de0; --series-2: #f47230; --series-3: #00b894; --series-4: #f2a600;
  --series-5: #ee7fac; --series-6: #008a17; --series-7: #6a4ce2; --series-8: #ec4647; }
@media (prefers-color-scheme: dark) {
  .viz-root { color-scheme: dark; --surface-1: #191919; --surface-2: #232323; --text-primary: #efefef;
    --text-secondary: #9c9c9c; --grid: #2e2e2e; --axis: #555555;
    --series-1: #338ced; --series-2: #e76624; --series-3: #00a888; --series-4: #d28e05;
    --series-5: #e24d8b; --series-6: #0aac23; --series-7: #9887ef; --series-8: #eb6263; } }
body.viz-root { margin: 0; padding: 20px 28px; background: var(--surface-1); color: var(--text-primary);
  font: 14px/1.45 system-ui, "Segoe UI", sans-serif; }
h1 { font-size: 20px; margin: 0 0 4px; } h2 { font-size: 16px; margin: 28px 0 8px; }
h3 { font-size: 14px; margin: 0 0 4px; font-weight: 600; }
.meta { color: var(--text-secondary); margin: 2px 0; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(560px, 1fr)); gap: 20px 28px; }
.chart { background: var(--surface-1); }
.chart svg { width: 100%; height: auto; display: block; }
.chart .note { color: var(--text-secondary); font-size: 12px; margin: 2px 0 4px; }
.legend { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 12px; color: var(--text-primary); margin: 2px 0 4px; }
.legend i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 5px; vertical-align: -1px; }
.legend i.dash { height: 0; border-top: 2px dashed var(--text-secondary); border-radius: 0; vertical-align: 3px; }
svg text { fill: var(--text-secondary); font-size: 11px; font-family: system-ui, "Segoe UI", sans-serif; }
table { border-collapse: collapse; font-size: 12.5px; margin: 4px 0 8px; }
th, td { padding: 3px 8px; border-bottom: 1px solid var(--grid); text-align: right; white-space: nowrap; }
th { color: var(--text-secondary); font-weight: 600; }
td.text, th.text { text-align: left; white-space: normal; }
.scroll { overflow-x: auto; }
a { color: var(--series-1); }
"""


# Aşamanın rapor.html'i. exam_rows: monitor.ExamCallback'in sınav satırları. latest_flights: son sınavın uçuşları
# [(sınav adı, sonuç)]. Aynı klasöre ozet.json da yazılır (deney sayfası okur).
def write_stage_html(path, stage, common, exam_rows, baseline_summary, best_model_timestep, latest_flights):
    timesteps = [row["timestep"] for row in exam_rows]
    stage_summaries = [row["stage"] for row in exam_rows]
    charts = [
        line_chart("Başarı", timesteps,
                   [("aşama sınavı", [summary["success_rate"] for summary in stage_summaries]),
                    ("hedef sınavı", [row["target"]["success_rate"] for row in exam_rows])],
                   0.0, 1.0, "percent",
                   references=[(baseline_summary["success_rate"], "karşılaştırma pilotu (hedef sınavı)")],
                   note="episode.yaml success_outcomes'taki sonuçlar / uçuş (çoğu aşamada düşürdü, savunmada kaçtı da). Kesikli çizgi: kurallı pilotun hedef sınavındaki başarısı (çıta)."),
        line_chart("Ortalama ödül", timesteps, [("uçuş başına toplam ödül", [s["mean_reward"] for s in stage_summaries])],
                   None, None, "number", note="aşama sınavı; en iyi model bu değere göre seçilir"),
        line_chart("Ateş olasılığı", timesteps,
                   [("WEZ'de (tetik açık)", [row["wez_fire_probability"] for row in exam_rows]),
                    ("iyi geometri", [row["good_fire_probability"] for row in exam_rows]),
                    ("erken / hizasız", [row["early_fire_probability"] for row in exam_rows]),
                    ("tepe (keskinlik)", [row["peak_fire_probability"] for row in exam_rows])], 0.0, 1.0, "percent",
                   references=[(0.5, "atış eşiği (%50)")],
                   note="tetik açıkken (WEZ + gimbal + 10 s bekleme dolmuş) P(at). iyi: |ATA| ≤ 15°, menzil/Rmax ≤ 0.7;"
                        " erken: menzil/Rmax > 0.85 ya da |ATA| > 15°. Sınav deterministiktir: P(at) > %50 ise 'at' der, art arda onaylanınca atar."
                        " tepe: uçuştaki en yüksek P(at), uçuşların ortalaması; %90 üstü karar verilmiş, %50 civarı kararsız."),
        line_chart("Atılan füzeler", timesteps,
                   [("pitbull oranı", [s["pitbull_rate"] for s in stage_summaries]),
                    ("vuruş oranı", [s["hit_rate"] for s in stage_summaries])], 0.0, 1.0, "percent",
                   note="pitbull yüksek ama vuruş düşükse ajan pitbull ödülü topluyor olabilir"),
        line_chart("Atış menzili / Rmax", timesteps,
                   [("ortalama", [s["mean_launch_ratio"] for s in stage_summaries])], 0.0, 1.0, "number",
                   note="1 = WEZ kenarı; küçüldükçe daha yakından atış"),
        stacked_bar_chart("Ödül dökümü", timesteps,
                          [(group, [sum(s["reward_parts"][part] for part in parts) for s in stage_summaries])
                           for group, parts in REWARD_GROUPS.items()],
                          note="uçuş başına ortalama, gruplar: " + "; ".join(
                              f"{group} = {', '.join(parts)}" for group, parts in REWARD_GROUPS.items())),
        stacked_bar_chart("Manevra payları", timesteps,
                          [(group, [s["maneuver_shares"][group] for s in stage_summaries]) for group in MANEUVER_GROUPS],
                          percent=True, note="sınavın tüm kararları içinde; sağ ve sol birlikte"),
    ]
    importance_charts = [line_chart(f"Girdilerin payı: {HEAD_TITLES[head]}", timesteps,
                                    [(group, [importance_group_share(row, head, group) for row in exam_rows])
                                     for group in INPUT_GROUPS], 0.0, 1.0, "percent",
                                    note="gradyan × girdi; karar başına %100")
                         for head in HEAD_TITLES]
    best_text = "henüz yok" if (best_model_timestep is None) else f"{best_model_timestep}. karar (modeller/best_model.zip)"
    body = [f"<h1>Aşama: {escape(stage.name)}</h1>",
            f"<p class='meta'>{stage.training.total_timesteps} karar, {stage.training.n_envs} paralel ortam ·"
            f" aşama sınavı {stage.episode.exam_flights} uçuş, başlangıç {band_text(stage.episode.start_range_nm)} NM ·"
            f" hedef sınavı {common.target_exam_flights} uçuş ({escape(common.target_stage)})</p>",
            f"<p class='meta'>Karşılaştırma pilotu hedef sınavında: başarı {percent(baseline_summary['success_rate'])}"
            f" (kaçtı {baseline_summary['escaped']}, düşürdü {baseline_summary['shot_down']},"
            f" vuruldu {baseline_summary['hit']}, atış yok {baseline_summary['no_fire']}) · En iyi model: {best_text}</p>",
            f"<p class='meta'>Sayfa {REFRESH_SECONDS} s'de bir yenilenir. Yatay eksen: karar sayısı.</p>",
            "<h2>Gidiş</h2>", "<div class='grid'>" + "".join(charts) + "</div>",
            "<h2>Ajan neye bakıyor</h2>", "<div class='grid'>" + "".join(importance_charts) + "</div>",
            "<h2>Son sınavın en etkili girdileri</h2>", importance_table(exam_rows[-1]["importance"]),
            "<h2>Son sınavın ödül kalemleri</h2>", reward_parts_table(exam_rows[-1]["stage"]),
            "<h2>Sınavlar</h2>", exam_table(exam_rows),
            "<h2>Son sınavın uçuşları</h2>", flights_table(latest_flights)]
    path.write_text(page(f"Aşama {stage.name}", "\n".join(body)), encoding="utf-8")
    last_row = exam_rows[-1]
    summary = dict(stage=stage.name, timestep=last_row["timestep"], total_timesteps=stage.training.total_timesteps,
                   success_rate=last_row["stage"]["success_rate"], target_success_rate=last_row["target"]["success_rate"],
                   baseline_success_rate=baseline_summary["success_rate"], mean_reward=last_row["stage"]["mean_reward"],
                   exam_count=len(exam_rows))
    (path.parent / SUMMARY_FILE).write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")


# Deneyin rapor.html'i: aşamaların son durumu ve bağlantıları (aşamaların ozet.json'larından).
def write_experiment_html(experiment_directory):
    summaries = [json.loads(path.read_text(encoding="utf-8"))
                 for path in sorted(experiment_directory.glob(f"*/{SUMMARY_FILE}"))]
    rows = "".join(f"<tr><td class='text'><a href='{escape(s['stage'])}/rapor.html'>{escape(s['stage'])}</a></td>"
                   f"<td>{s['timestep']} / {s['total_timesteps']}</td><td>{s['exam_count']}</td>"
                   f"<td>{percent(s['success_rate'])}</td><td>{number(s['mean_reward'])}</td>"
                   f"<td>{percent(s['target_success_rate'])}</td><td>{percent(s['baseline_success_rate'])}</td></tr>"
                   for s in summaries)
    body = [f"<h1>Deney: {escape(experiment_directory.name)}</h1>",
            f"<p class='meta'>Her aşamanın son sınavı. Sayfa {REFRESH_SECONDS} s'de bir yenilenir.</p>",
            "<table><tr><th class='text'>aşama</th><th>karar</th><th>sınav</th><th>başarı</th><th>ödül</th>"
            "<th>hedef başarı</th><th>karşılaştırma pilotu</th></tr>" + rows + "</table>"]
    (experiment_directory / "rapor.html").write_text(page(f"Deney {experiment_directory.name}", "\n".join(body)),
                                                    encoding="utf-8")


def page(title, body):
    text = ("<!DOCTYPE html><html lang='tr'><head><meta charset='utf-8'>"
            f"<meta http-equiv='refresh' content='{REFRESH_SECONDS}'><title>{escape(title)}</title>"
            f"<style>{STYLE}</style></head><body class='viz-root'>{body}</body></html>")
    return text


# Çizgi grafik. series: [(ad, değerler)]; değer None ise o noktada çizgi kesilir. y_min/y_max None: verilerden.
# references: [(değer, ad)] yatay kesikli çizgiler. y_format: "percent" ya da "number".
def line_chart(title, x_values, series, y_min, y_max, y_format, references=(), note=""):
    all_values = [value for _, values in series for value in values if value is not None]
    all_values += [value for value, _ in references if value is not None]
    low, high = value_range(all_values, y_min, y_max)
    x_of, y_of = scales(x_values, low, high)
    parts = axes_svg(x_values, low, high, y_format, x_of, y_of)
    for value, name in references:
        if (value is not None):
            parts.append(f"<line x1='{MARGIN_LEFT}' x2='{CHART_WIDTH - MARGIN_RIGHT}' y1='{y_of(value):.1f}'"
                         f" y2='{y_of(value):.1f}' stroke='var(--text-secondary)' stroke-width='1.5'"
                         f" stroke-dasharray='5 4'><title>{escape(name)}: {format_value(value, y_format)}</title></line>")
    for index, (name, values) in enumerate(series):
        color = series_color(index)
        for segment in continuous_segments(x_values, values):
            points = " ".join(f"{x_of(x):.1f},{y_of(y):.1f}" for x, y in segment)
            parts.append(f"<polyline points='{points}' fill='none' stroke='{color}' stroke-width='2'"
                         " stroke-linejoin='round' stroke-linecap='round'/>")
        for x, y in zip(x_values, values):
            if (y is not None):
                tooltip = f"{escape(name)} · {x}. karar · {format_value(y, y_format)}"
                parts.append(f"<circle cx='{x_of(x):.1f}' cy='{y_of(y):.1f}' r='4' fill='{color}'"
                             f" stroke='var(--surface-1)' stroke-width='2'><title>{tooltip}</title></circle>"
                             f"<circle cx='{x_of(x):.1f}' cy='{y_of(y):.1f}' r='10' fill='transparent'>"
                             f"<title>{tooltip}</title></circle>")
    legend = legend_html([name for name, _ in series], [name for value, name in references if value is not None])
    chart = chart_html(title, note, legend, parts)
    return chart


# Yığılmış sütun grafik (her sınav bir sütun). categories: [(ad, değerler)]. Pozitifler sıfırdan yukarı, negatifler aşağı.
def stacked_bar_chart(title, x_values, categories, percent=False, note=""):
    positive_totals = [sum(max(values[i], 0.0) for _, values in categories) for i in range(len(x_values))]
    negative_totals = [sum(min(values[i], 0.0) for _, values in categories) for i in range(len(x_values))]
    low, high = value_range(positive_totals + negative_totals, 0.0 if percent else None, 1.0 if percent else None)
    y_format = "percent" if (percent) else "number"
    plot_width = CHART_WIDTH - MARGIN_LEFT - MARGIN_RIGHT
    slot_width = plot_width / max(len(x_values), 1)
    bar_width = min(max(slot_width * 0.6, 4.0), 36.0)
    x_of = lambda index: MARGIN_LEFT + slot_width * (index + 0.5)
    _, y_of = scales(x_values, low, high)
    parts = axes_svg(x_values, low, high, y_format, lambda x: x_of(x_values.index(x)), y_of)
    for column, x in enumerate(x_values):
        up, down = 0.0, 0.0
        for index, (name, values) in enumerate(categories):
            value = values[column]
            start = up if (value >= 0.0) else down
            end = start + value
            up, down = (end, down) if (value >= 0.0) else (up, end)
            top, bottom = y_of(max(start, end)), y_of(min(start, end))
            if (bottom - top >= 0.5):
                parts.append(f"<rect x='{x_of(column) - bar_width / 2:.1f}' y='{top:.1f}' width='{bar_width:.1f}'"
                             f" height='{bottom - top:.1f}' rx='2' fill='{series_color(index)}' stroke='var(--surface-1)'"
                             f" stroke-width='2'><title>{escape(name)} · {x}. karar · {format_value(value, y_format)}"
                             "</title></rect>")
    if (not percent):
        parts.append(f"<line x1='{MARGIN_LEFT}' x2='{CHART_WIDTH - MARGIN_RIGHT}' y1='{y_of(0.0):.1f}' y2='{y_of(0.0):.1f}'"
                     " stroke='var(--axis)' stroke-width='1'/>")
    chart = chart_html(title, note, legend_html([name for name, _ in categories]), parts)
    return chart


def chart_html(title, note, legend, parts):
    note_html = f"<p class='note'>{escape(note)}</p>" if (note) else ""
    svg = (f"<svg viewBox='0 0 {CHART_WIDTH} {CHART_HEIGHT}' role='img' aria-label='{escape(title)}'>"
           + "".join(parts) + "</svg>")
    chart = f"<div class='chart'><h3>{escape(title)}</h3>{note_html}{legend}{svg}</div>"
    return chart


# Lejant: iki ya da daha çok seride ya da kesikli çizgi varsa (tek seride grafiğin başlığı seriyi adlandırır).
def legend_html(names, reference_names=()):
    items = [f"<span><i style='background:{series_color(index)}'></i>{escape(name)}</span>" for index, name in enumerate(names)]
    items += [f"<span><i class='dash'></i>{escape(name)}</span>" for name in reference_names]
    legend = f"<div class='legend'>{''.join(items)}</div>" if (len(names) >= 2 or reference_names) else ""
    return legend


# Eksenler ve silik ızgara: y'de 5 çizgi, x'te en çok 6 etiket (karar sayısı).
def axes_svg(x_values, low, high, y_format, x_of, y_of):
    parts = []
    for step in range(5):
        value = low + (high - low) * step / 4
        y = y_of(value)
        parts.append(f"<line x1='{MARGIN_LEFT}' x2='{CHART_WIDTH - MARGIN_RIGHT}' y1='{y:.1f}' y2='{y:.1f}'"
                     " stroke='var(--grid)' stroke-width='1'/>"
                     f"<text x='{MARGIN_LEFT - 6}' y='{y + 4:.1f}' text-anchor='end'>{format_value(value, y_format)}</text>")
    label_every = max(1, -(-len(x_values) // 6))
    for index, x in enumerate(x_values):
        if (index % label_every == 0 or index == len(x_values) - 1):
            parts.append(f"<text x='{x_of(x):.1f}' y='{CHART_HEIGHT - 8}' text-anchor='middle'>{compact_count(x)}</text>")
    parts.append(f"<line x1='{MARGIN_LEFT}' x2='{CHART_WIDTH - MARGIN_RIGHT}' y1='{CHART_HEIGHT - MARGIN_BOTTOM}'"
                 f" y2='{CHART_HEIGHT - MARGIN_BOTTOM}' stroke='var(--axis)' stroke-width='1'/>")
    return parts


# Eksen ölçekleri: x karar sayısı (tek nokta ortada), y [low, high].
def scales(x_values, low, high):
    x_low, x_high = (min(x_values), max(x_values)) if (x_values) else (0, 1)
    plot_width = CHART_WIDTH - MARGIN_LEFT - MARGIN_RIGHT - 16
    plot_height = CHART_HEIGHT - MARGIN_TOP - MARGIN_BOTTOM
    x_of = lambda x: (MARGIN_LEFT + 8 + plot_width / 2 if (x_high == x_low)
                      else MARGIN_LEFT + 8 + plot_width * (x - x_low) / (x_high - x_low))
    y_of = lambda y: MARGIN_TOP + plot_height * (1.0 - (y - low) / (high - low))
    return x_of, y_of


# y aralığı: verilen sınırlar, yoksa verilerden (sıfır dahil, biraz pay bırakılarak).
def value_range(values, y_min, y_max):
    data_low = min(values + [0.0]) if (values) else 0.0
    data_high = max(values + [0.0]) if (values) else 1.0
    padding = (data_high - data_low) * 0.08 or 0.5
    low = y_min if (y_min is not None) else data_low - (padding if (data_low < 0.0) else 0.0)
    high = y_max if (y_max is not None) else data_high + padding
    return low, high


def continuous_segments(x_values, values):
    segments, current = [], []
    for x, y in zip(x_values, values):
        if (y is None):
            segments.append(current)
            current = []
        else:
            current.append((x, y))
    segments.append(current)
    long_segments = [segment for segment in segments if len(segment) >= 2]
    return long_segments


def importance_group_share(row, head, group):
    head_summary = row["importance"].get(head) if (row["importance"]) else None
    share = head_summary["groups"].get(group, 0.0) if (head_summary is not None) else None
    return share


def importance_table(importance):
    columns = [importance.get(head) if (importance) else None for head in HEAD_TITLES]
    header = "".join(f"<th class='text'>{escape(HEAD_TITLES[head])}</th><th>pay</th>" for head in HEAD_TITLES)
    rows = []
    for rank in range(10):
        cells = ""
        for head_summary in columns:
            has_rank = (head_summary is not None and rank < len(head_summary["top"]))
            name, share = head_summary["top"][rank] if (has_rank) else ("", None)
            cells += f"<td class='text'>{escape(name)}</td><td>{percent(share) if (share is not None) else ''}</td>"
        rows.append(f"<tr><td>{rank + 1}</td>{cells}</tr>")
    decisions = " · ".join(f"{HEAD_TITLES[head]}: {summary['decisions']} karar" for head, summary in zip(HEAD_TITLES, columns)
                           if (summary is not None))
    table = (f"<p class='meta'>{escape(decisions)}</p><div class='scroll'><table><tr><th>#</th>{header}</tr>"
             + "".join(rows) + "</table></div>")
    return table


def reward_parts_table(summary):
    header = "".join(f"<th>{escape(part)}</th>" for part in REWARD_PARTS)
    cells = "".join(f"<td>{number(summary['reward_parts'][part])}</td>" for part in REWARD_PARTS)
    table = (f"<p class='meta'>Uçuş başına ortalama (aşama sınavı); toplam {number(summary['mean_reward'])}</p>"
             f"<div class='scroll'><table><tr>{header}</tr><tr>{cells}</tr></table></div>")
    return table


def exam_table(exam_rows):
    header = ("<tr><th>karar</th><th>kaçtı</th><th>düşürdü</th><th>vuruldu</th><th>atış yok</th><th>başarı</th>"
              "<th>ödül</th><th>atış</th><th>Rmax oranı</th><th>pitbull</th><th>vuruş</th><th>P(at) WEZ</th>"
              "<th>P(at) iyi</th><th>P(at) erken</th><th>P(at) tepe</th>"
              "<th>süre s</th><th>hedef</th><th class='text'>en çok seçilen</th></tr>")
    rows = "".join(f"<tr><td>{row['timestep']}</td><td>{s['escaped']}</td><td>{s['shot_down']}</td><td>{s['hit']}</td>"
                   f"<td>{s['no_fire']}</td><td>{percent(s['success_rate'])}</td><td>{number(s['mean_reward'])}</td>"
                   f"<td>{s['launch_count']}</td><td>{number(s['mean_launch_ratio'])}</td><td>{percent(s['pitbull_rate'])}</td>"
                   f"<td>{percent(s['hit_rate'])}</td><td>{percent(row['wez_fire_probability'], 1)}</td>"
                   f"<td>{percent(row['good_fire_probability'], 1)}</td><td>{percent(row['early_fire_probability'], 1)}</td>"
                   f"<td>{percent(row['peak_fire_probability'], 1)}</td>"
                   f"<td>{s['mean_duration_s']:.0f}</td><td>{percent(row['target']['success_rate'])}</td>"
                   f"<td class='text'>{escape(s['top_maneuvers'])}</td></tr>"
                   for row in exam_rows for s in [row["stage"]])
    table = f"<div class='scroll'><table>{header}{rows}</table></div>"
    return table


def flights_table(latest_flights):
    header = ("<tr><th class='text'>sınav</th><th class='text'>aşama</th><th>başlangıç NM</th><th class='text'>kırmızı</th>"
              "<th class='text'>sonuç</th><th>süre s</th><th>ödül</th><th class='text'>atışlar (menzil / Rmax)</th>"
              "<th>pitbull</th><th>vuruş</th></tr>")
    rows = "".join(f"<tr><td class='text'>{escape(exam_name)}</td><td class='text'>{escape(result['stage'])}</td>"
                   f"<td>{result['start_range_nm']:.1f}</td><td class='text'>{escape(result['enemy'])}</td>"
                   f"<td class='text'>{escape(result['outcome'])}</td><td>{result['time_s']:.0f}</td>"
                   f"<td>{number(result['reward'])}</td>"
                   f"<td class='text'>{' '.join(f'{ratio:.2f}' for ratio in result['launch_range_ratios']) or '-'}</td>"
                   f"<td>{result['pitbull_count']}</td><td>{result['hit_count']}</td></tr>"
                   for exam_name, result in latest_flights)
    table = f"<div class='scroll'><table>{header}{rows}</table></div>"
    return table


def series_color(index):
    color = f"var(--series-{index % 8 + 1})"
    return color


def format_value(value, y_format):
    text = percent(value) if (y_format == "percent") else number(value)
    return text


def percent(value, decimals=0):
    text = "-" if (value is None) else f"%{value * 100:.{decimals}f}"
    return text


def number(value):
    text = "-" if (value is None) else f"{value:.2f}"
    return text


def compact_count(value):
    text = f"{value / 1000:.0f}k" if (value >= 10000) else (f"{value / 1000:.1f}k" if (value >= 1000) else str(value))
    return text


def band_text(band):
    low, high = band
    text = f"{low:g}" if (low == high) else f"{low:g}-{high:g}"
    return text


def escape(text):
    escaped = html.escape(str(text), quote=True)
    return escaped
