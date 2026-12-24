"""
Write the generated parts of docs/data-gaps.html: the table and the charts, so that each text and
number exists only once.

    <!-- gap:NAME --> ... <!-- /gap:NAME -->
    coal, peak, pumped, flow, regions   chart, legend and number table, from data/model_vs_reality/
    table                               the gap table, from data/model_gap_table.csv
    sources, copies                     the sources of the comparisons, from data/sources.csv and raw_files.csv

The charts are drawn by the functions of data/build_model_vs_reality.py from its saved result
tables; the raw files are not needed. They sit in the page as SVG, once for wide screens and once
for phones, and use the site's colours. The page needs no server and no script to show them.
Numbers in the hand-written sentences come from viewer/site_figures.py (data-fig="gap...").

    python viewer/gap_page.py             # stamp_assets.py runs it too
    python viewer/check_gap_page.py       # compares the finished page with the CSV files
"""

import csv
import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
PAGE = "data-gaps.html"
RESULTS = ROOT / "data" / "model_vs_reality"
BLOCK = re.compile(r"([ \t]*)<!-- gap:(\w+) -->.*?<!-- /gap:\2 -->", re.S)

sys.path.insert(0, str(ROOT / "data"))

LANG = {"en": "en", "zh": "zh-Hant"}
LICENCE = {  # Chinese name and link
    "Government Open Data License v1": ("政府資料開放授權條款第一版", "https://data.gov.tw/license"),
    "CC BY 4.0": ("CC BY 4.0（姓名標示）", "https://creativecommons.org/licenses/by/4.0/"),
    "ODbL 1.0": ("ODbL 1.0", "https://opendatacommons.org/licenses/odbl/1-0/"),
}
STATUS = {"Closed": ("good", "✓"), "Partly closed": ("warning", "◐"), "Open": ("neutral", "○")}
LEVEL = {"high": 3, "medium": 2, "low": 1}     # filled dots of three
OPENED = [  # columns shown when a row is opened: CSV name, label
    ("pypsa_default", "PyPSA-Earth's default", "PyPSA-Earth 預設"),
    ("open_data", "Open Taiwanese data", "台灣開放資料"),
    ("setup_base", "Our setup", "我們的設定"),
    ("setup_draft2050", "2050 draft", "2050 草案"),
    ("effect_reason", "Why this effect", "影響的原因"),
    ("next_step", "Next step", "下一步"),
]
# Sources of the coal output and capacity named in the text, beside the files of the comparisons.
ALSO = ("moeaea_generation_annual", "moeaea_capacity_annual")


def rows(path):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def esc(s):
    return html.escape(str(s), quote=False)


def rich(s):
    """Text of the table: `setting` becomes code."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", esc(s))


def both(en, zh, tag="span"):
    return f'<{tag} class="t-en">{en}</{tag}><{tag} class="t-zh">{zh}</{tag}>'


# ---------- charts ----------

def inline_svg(chart, bvr):
    """The chart with the site's colours, which follow light and dark mode."""
    colour = {bvr.INK: "--ink", bvr.SOFT: "--ink-2", bvr.GRID: "--grid", bvr.AXIS: "--axis", bvr.REAL: "--k-1",
              bvr.MODEL: "--k-2", bvr.AQUA: "--k-3", bvr.YELLOW: "--k-4", bvr.PINK: "--k-5"}
    body = "".join(chart.items)
    for value, name in colour.items():
        body = body.replace(f'"{value}"', f'"var({name})"')
    return f'<svg viewBox="{chart.view}" class="{chart.web}" role="img" aria-label="{html.escape(chart.title)}">{body}</svg>'


def number_table(head, body):
    th = "".join(f"<th{'' if i == 0 else ' class=num'} scope=col>{esc(h)}</th>" for i, h in enumerate(head))
    tr = "".join("<tr>" + "".join(f"<td{'' if i == 0 else ' class=num'}>{esc(v)}</td>" for i, v in enumerate(r)) + "</tr>" for r in body)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>"


def figure(draw, numbers, bvr):
    """Title, subtitle, legend, chart, sources and number table of one comparison, in both languages."""
    colour = {bvr.REAL: "--k-1", bvr.MODEL: "--k-2", bvr.AQUA: "--k-3", bvr.YELLOW: "--k-4", bvr.PINK: "--k-5"}
    charts = {lang: [draw(lang, web) for web in ("wide", "narrow")] for lang in LANG}
    out = ["<h3>" + both(*(esc(charts[lang][0].title) for lang in LANG)) + "</h3>"]
    for lang, tag in LANG.items():
        wide, narrow = charts[lang]
        legend = "".join(f'<span><i style="background:var({colour[c]})"></i>{esc(name)}</span>' for name, c in wide.entries)
        show = "看數字" if lang == "zh" else "Show the numbers"
        source = ("" if lang == "zh" else " ").join(wide.source)
        out.append(f'<figure class="t-{lang} gap-chart" lang="{tag}"><p class="sub">{esc(wide.sub)}</p>'
                   f'<div class="gap-legend">{legend}</div>{inline_svg(wide, bvr)}{inline_svg(narrow, bvr)}'
                   f'<figcaption class="sources">{esc(source)}</figcaption>'
                   f'<details><summary>{show}</summary><div class="table-wrap">{numbers(lang)}</div></details></figure>')
    return "\n".join(out)


def chart_blocks():
    import pandas as pd

    import build_model_vs_reality as bvr

    # The saved tables have one decimal. Whole numbers on the charts must not be rounded a second
    # time (95.45 -> 95.5 -> 96); check_gap_page.py compares them with the saved charts.
    use = pd.read_csv(RESULTS / "1_plant_use.csv")
    use[[f"{p}_pct" for p in bvr.SPLIT]] += 1e-6                    # 12.53 -> 12.5 -> 13
    steps = pd.read_csv(RESULTS / "2_peak_step.csv")
    steps["share_pct"] = steps["count"] / steps.clear_days * 100
    pumped = pd.read_csv(RESULTS / "3_pumped_hydro_by_hour.csv", index_col="hour")
    flow = pd.read_csv(RESULTS / "4_flow_by_hour.csv", index_col="hour")
    flows = pd.read_csv(RESULTS / "4_flows.csv")
    model_flow = flows[(flows.flow == "centre to north") & flows.period.str.startswith("model")].mean_MW.iloc[0]
    regions = pd.read_csv(RESULTS / "5_region_demand.csv")
    pick = lambda lang, en, zh: zh if lang == "zh" else en  # noqa: E731
    hour = lambda h: f"{h:02d}:00–{h + 1:02d}:00"  # noqa: E731
    minus = lambda s: s.replace("-", "−")  # noqa: E731

    def coal_numbers(lang):
        t = use[(use.type == "coal") & (((use.basis == "once a day at the peak") & (use.plants == "all coal plants of the model")
                                         & use.period.isin(["2025", "2026-05 to 2026-07"])) | (use.plants == "model base case"))]
        name = {"2025": ("2025, at the daily peak", "2025 年，每日尖峰"),
                "2026-05 to 2026-07": ("May–July 2026, at the daily peak", "2026 年 5–7 月，每日尖峰")}
        body = [[pick(lang, *name.get(r.period, ("Model: whole year", "模型：全年")))]
                + [f"{getattr(r, f'{p}_pct'):.1f}" for p in bvr.SPLIT] for r in t[::-1].itertuples()]
        head = pick(lang, ["% of capacity", "Output", "Running below full power", "Off, no overhaul listed", "Off, overhaul"],
                    ["占容量 %", "發電", "未達滿載", "停機，未列入大修", "停機，大修中"])
        return number_table(head, sorted(body, key=lambda r: not r[0].startswith(("Model", "模型"))))

    def peak_numbers(lang):
        value = steps.set_index(["day", "source", "step"]).share_pct
        days = [("weekday", "Weekdays", "平日"), ("Saturday", "Saturdays", "週六"), ("Sunday", "Sundays", "週日")]
        head = [pick(lang, "% of days", "日數 %")] + [f"{pick(lang, en, zh)}{pick(lang, ', ', '，')}{who}" for _, en, zh in days
                                                    for who in pick(lang, ("reality", "model"), ("實際", "模型"))]
        return number_table(head, [[s] + [f"{value[d, who, s]:.1f}" for d, _, _ in days for who in ("reality", "model")] for s in bvr.BLOCKS])

    def pumped_numbers(lang):
        return number_table(pick(lang, ["GW", "Reality", "Model"], ["GW", "實際", "模型"]),
                            [[hour(h), f"{v:.2f}", "0.00"] for h, v in pumped["May to July 2026"].items()])

    def flow_numbers(lang):
        body = [[hour(h), minus(f"{r.iloc[0] / 1000:.2f}"), minus(f"{r.iloc[1] / 1000:.2f}")] for h, r in flow.iterrows()]
        body.append([pick(lang, "Model, average over the year", "模型全年平均"), minus(f"{model_flow / 1000:.2f}"), ""])
        return number_table(pick(lang, ["GW", "May–July 2026", "18 earlier months"], ["GW", "2026 年 5–7 月", "之前 18 個月"]), body)

    def region_numbers(lang):
        body = [[r.name_zh if lang == "zh" else r.name, f"{r.real_pct:.1f}", f"{r.low_pct:.1f}–{r.high_pct:.1f}", f"{r.model_pct:.1f}",
                 f"{r.real_TWh:.1f}", f"{r.model_TWh:.1f}"] for r in regions.sort_values("model_pct", ascending=False).itertuples(index=False)]
        return number_table(pick(lang, ["Region", "Reality, %", "Range, %", "Model, %", "Reality, TWh", "Model, TWh"],
                                 ["分區", "實際 %", "範圍 %", "模型 %", "實際 TWh", "模型 TWh"]), body)

    return {
        "coal": figure(lambda lang, web: bvr.chart_plants(use, lang, web), coal_numbers, bvr),
        "peak": figure(lambda lang, web: bvr.chart_peak(steps, lang, web), peak_numbers, bvr),
        "pumped": figure(lambda lang, web: bvr.chart_pumped(pumped, lang, web), pumped_numbers, bvr),
        "flow": figure(lambda lang, web: bvr.chart_flow(flow, model_flow, lang, web), flow_numbers, bvr),
        "regions": figure(lambda lang, web: bvr.chart_regions(regions, lang, web), region_numbers, bvr),
    }


# ---------- table and sources ----------

def licence_chip(licence):
    if not licence:
        return f'<span class="chip">{both("licence not recorded", "授權未記錄")}</span>'
    zh, url = LICENCE.get(licence, (licence, ""))
    text = both(esc(licence), esc(zh))
    return f'<a class="chip" href="{url}" rel="noopener license">{text}</a>' if url else f'<span class="chip">{text}</span>'


def dots(n):
    return "".join(f'<i{" class=on" if i < n else ""}></i>' for i in range(3))


def table_links(text, sources):
    """The links of a table row, each with the licence recorded in data/sources.csv."""
    out = []
    for label, url in re.findall(r"([^;<]+?)\s*<(https?://[^>]+)>", text):
        label = f"data.gov.tw {label.strip()}" if label.strip().isdigit() else label.strip()
        found = {s["license"] for s in sources if s["landing_url"].rstrip("/") == url.rstrip("/") and s["license"]}
        out.append(f'<li><a href="{html.escape(url)}" rel="noopener">{esc(label)}</a> {licence_chip(found.pop() if len(found) == 1 else "")}</li>')
    return f'<ul class="gap-links">{"".join(out)}</ul>' if out else ""


def table_block(sources):
    out = ['<div class="gap-row gap-head" aria-hidden="true"><div>' + "".join(
        f"<span>{both(en, zh)}</span>" for en, zh in (("Part of the model", "模型部分"), ("Gap", "缺口"), ("Status", "狀態"), ("Effect", "影響"))) + "</div></div>"]
    for r in rows(ROOT / "data" / "model_gap_table.csv"):
        kind, icon = STATUS[r["status_en"]]
        label = lambda en, zh: f'<span class="gap-label">{both(en, zh)}</span> '  # noqa: E731
        cells = [
            f'<span class="gap-part">{both(rich(r["part_en"]), rich(r["part_zh"]))}</span>',
            f'<span class="gap-text">{both(rich(r["gap_en"]), rich(r["gap_zh"]))}</span>',
            f'<span class="gap-status">{label("Status:", "狀態：")}<span class="chip {kind}"><span class="chip-icon" aria-hidden="true">{icon}</span>'
            f'{both(esc(r["status_en"]), esc(r["status_zh"]))}</span></span>',
            f'<span class="gap-effect">{label("Effect:", "影響：")}<span class="gap-dots" aria-hidden="true">{dots(LEVEL[r["effect_en"]])}</span> '
            f'{both(esc(r["effect_en"]), esc(r["effect_zh"]))}</span>',
        ]
        body = []
        for column, en, zh in OPENED:
            if r[f"{column}_en"]:
                links = table_links(r["open_data_links"], sources) if column == "open_data" else ""
                body.append(f'<dt>{both(en, zh)}</dt><dd>{both(rich(r[f"{column}_en"]), rich(r[f"{column}_zh"]))}{links}</dd>')
        out.append(f'<details class="gap-row" id="gap-{r["id"].replace("_", "-")}"><summary>{"".join(cells)}</summary><dl class="kv">{"".join(body)}</dl></details>')
    return "\n".join(out)


def source_blocks(sources):
    raw = rows(RESULTS / "raw_files.csv")
    used = [s for s in sources if "model_vs_reality/raw_files.csv" in s["note"] or s["source_id"] in ALSO]
    items, seen = [], set()
    for s in used:
        url = s["landing_url"]
        if url in seen or s["source_id"] == "geonames_tw":      # named in the text, with its attribution
            continue
        seen.add(url)
        number = url.rsplit("/", 1)[-1]
        archive = any(r["dataset"] == number and r["copy_from"] == "Internet Archive" for r in raw)
        note = both(" Older months: copies from the Internet Archive.", " 較早月份：Internet Archive 副本。") if archive else ""
        en = re.sub(r"\s*\([^()]*20\d\d[^()]*\)$", "", s["short_cite"])
        en = re.sub(r"[\u4e00-\u9fff]+ \((.+)\)$", r"\1", en)
        items.append(f'<li><a href="{url}" rel="noopener">{both(f"{esc(en)}, data.gov.tw {number}", f"{esc(s["title"])}，data.gov.tw {number}")}</a> '
                     f'{licence_chip(s["license"])}{note}</li>')
    copies = []
    for r in raw:
        if r["copy_from"] == "Internet Archive":
            stamp = r["file"].rsplit("/", 1)[-1][:8]
            day = f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:]}"
            copies.append(f'<li><a href="{r["url"].replace("id_/", "/")}" rel="noopener">data.gov.tw {r["dataset"]}, {day}</a></li>')
    return {"sources": f'<ul class="gap-sources">{"".join(items)}</ul>', "copies": f'<ul class="gap-sources">{"".join(copies)}</ul>'}


def blocks():
    sources = rows(ROOT / "data" / "sources.csv")
    return {**chart_blocks(), "table": table_block(sources), **source_blocks(sources)}


def apply(docs=DOCS):
    path = docs / PAGE
    text, new = path.read_text(encoding="utf-8"), blocks()

    def write(m):
        indent, name = m.group(1), m.group(2)
        lines = "\n".join(indent + line for line in new.pop(name).split("\n"))
        return f"{indent}<!-- gap:{name} -->\n{lines}\n{indent}<!-- /gap:{name} -->"

    result = BLOCK.sub(write, text)
    if new:
        raise ValueError(f"{PAGE} has no place for: {', '.join(new)}")
    if result == text:
        return []
    path.write_text(result, encoding="utf-8")
    return [PAGE]


if __name__ == "__main__":
    print(f"updated: {', '.join(apply()) or 'nothing to change'}")
