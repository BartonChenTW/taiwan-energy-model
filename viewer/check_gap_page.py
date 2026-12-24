"""
Compare every number on docs/data-gaps.html with the files it comes from. Standard library only,
and no code shared with viewer/gap_page.py and viewer/site_figures.py, which write the page.

    python viewer/check_gap_page.py

  text      each data-fig number is calculated again from the CSV files; any other number in the
            hand-written text must be listed in FIXED with its meaning
  charts    labels and bar lengths against the saved charts, tooltips and number tables against
            data/model_vs_reality/*.csv
  table     each cell, in both languages, against data/model_gap_table.csv
  sources   links and licences against data/sources.csv and raw_files.csv
"""

import csv
import html
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "data" / "model_vs_reality"
BASE = ROOT / "docs/data/cases/tw_test2_highs_2013_fullyear_4h_6b_ls__elec_s_6_ec_lv1.0_Co2L-4H.json"
NUMBER = re.compile(r"(?<![\w.])[−-]?\d[\d,]*(?:\.\d+)?")
FIXED = {  # numbers in the hand-written text that are not results
    "2050": "year of the draft", "2025": "year of the real coal output", "2023": "first year of the real data",
    "2026": "last year of the real data", "17:00": "evening hours of 3_pumped_hydro.csv", "22:00": "evening hours of 3_pumped_hydro.csv",
    "1 TWh": "unit", "1,000 GWh": "unit", "version 1": "licence", "CC BY 4.0": "licence",
}
FILES = {"coal": "chart_1_coal", "peak": "chart_2_peak_time", "pumped": "chart_3_pumped_hydro", "flow": "chart_4_flow", "regions": "chart_5_regions"}
problems, compared = [], Counter()


def rows(path):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def plain(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s)).replace("\xa0", " ")).strip()


def same(where, found, expected, group):
    compared[group] += 1
    if found != expected:
        problems.append(f"{where}: page {found!r}, files {expected!r}")


def close(where, found, expected, step, group):
    """A rounded number on the page against the value in the file; `step` is the last digit shown."""
    compared[group] += 1
    if abs(float(str(found).replace("−", "-").replace(",", "")) - expected) > step / 2 + 0.0501 * (step >= 1) + 1e-6:
        problems.append(f"{where}: page {found}, file {expected}")


def span(text, lang):
    """All texts of one language, in order."""
    return [plain(t) for t in re.findall(rf'<span class="t-{lang}">(.*?)</span>(?=<|\s|$)', text, re.S)]


# ---------- numbers in the text ----------

def expected_figures():
    use = rows(RES / "3_pumped_hydro.csv")
    share = {r["region"]: r for r in rows(RES / "5_region_demand.csv")}
    status = Counter(r["status_en"] for r in rows(ROOT / "data/model_gap_table.csv"))
    case = json.loads(BASE.read_text(encoding="utf-8"))
    coal = next(r for r in rows(ROOT / "data/official/moeaea_generation_by_source_annual.csv") if r["西元年"] == "2025")
    factor = max((r for r in rows(ROOT / "data/taiwan_timeseries.csv") if r["series"] == "grid_emission_factor" and r["kind"] == "history"),
                 key=lambda r: int(r["year"]))
    days = [r for r in rows(RES / "2_peak_step.csv") if r["source"] == "reality" and r["step"] == "20-24"]
    clear, unclear = (sum(int(r[k]) for r in days) for k in ("clear_days", "unclear_days"))
    s = case["summary"]
    pct = lambda column, *regions: f"{sum(float(share[r][column]) for r in regions):.1f}%"  # noqa: E731
    return {
        "gap.count": str(sum(status.values())), "gap.closed": str(status["Closed"]),
        "gap.partly": str(status["Partly closed"]), "gap.open": str(status["Open"]),
        "gap.taipei.model": pct("model_pct", "TW0 1"), "gap.taipei.real": pct("real_pct", "TW0 1"), "gap.taipei.high": pct("high_pct", "TW0 1"),
        "gap.north.model": pct("model_pct", "TW0 1", "TW0 4"), "gap.north.real": pct("real_pct", "TW0 1", "TW0 4"),
        "gap.coal.model": f"{case['results']['energy_TWh']['coal']:.1f} TWh",
        "gap.coal.real": f"{(float(coal['火力_燃煤_台電(統計數值)']) + float(coal['火力_燃煤_民營電廠(統計數值)'])) / 1000:.1f} TWh",
        "gap.co2.over": f"{(s['co2_Mt'] / s['generation_TWh'] / float(factor['value']) - 1) * 100:.0f}%",
        "gap.unserved": f"{s['unserved_GWh']:,.1f} GWh",
        "gap.peak.clear": str(clear), "gap.peak.days": str(clear + unclear),
        "gap.pumped.evening": f"{float(next(r for r in use if r['units'] == 'May to July 2026')['GWh_17_to_22h_pct']):.0f}%",
        "model.weather_year": s["setup"]["weather_year"],
    }


def check_text(main):
    figures, text = expected_figures(), main
    found = re.findall(r'data-fig="([^"]+)"[^>]*>([^<]*)<', main)
    for key, value in found:
        same(f"text, {key}", plain(value), figures.get(key), "text")
    for key in figures:
        if key not in dict(found):
            problems.append(f"text: {key} is not used on the page")
    text = plain(re.sub(r'<span data-fig="[^"]+">[^<]*</span>', "", re.sub(r"<!--.*?-->", "", text, flags=re.S)))
    for part in sorted(FIXED, key=len, reverse=True):
        text = text.replace(part, " ")
    for zh in ("第一版", ):
        text = text.replace(zh, " ")
    left = NUMBER.findall(text)
    if left:
        problems.append(f"text: numbers without a source: {left}")


# ---------- charts ----------

def svg_texts(svg):
    return [plain(t) for t in re.findall(r"<text[^>]*>(.*?)</text>", svg)]


def table_cells(figure):
    return [[plain(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", r)] for r in re.findall(r"<tr>(.*?)</tr>", figure, re.S) if "<td" in r]


def expected_tables():
    """Per chart: the numbers of each table row, from the CSV files."""
    use, steps = rows(RES / "1_plant_use.csv"), rows(RES / "2_peak_step.csv")
    coal = [next(r for r in use if r["type"] == "coal" and r["plants"] == plants and r["period"] == period) for plants, period in (
        ("model base case", "model year (2013 weather)"), ("all coal plants of the model", "2025"), ("all coal plants of the model", "2026-05 to 2026-07"))]
    share = {(r["source"], r["day"], r["step"]): int(r["count"]) / int(r["clear_days"]) * 100 for r in steps}
    flow = rows(RES / "4_flow_by_hour.csv")
    model = next(float(r["mean_MW"]) for r in rows(RES / "4_flows.csv") if r["flow"] == "centre to north" and r["period"].startswith("model"))
    regions = sorted(rows(RES / "5_region_demand.csv"), key=lambda r: -float(r["model_pct"]))
    return {
        "coal": [[float(r[c]) for c in ("output_pct", "below_full_pct", "off_other_pct", "off_overhaul_pct")] for r in coal],
        "peak": [[share[who, day, step] for day in ("weekday", "Saturday", "Sunday") for who in ("reality", "model")]
                 for step in ("00-04", "04-08", "08-12", "12-16", "16-20", "20-24")],
        "pumped": [[float(r["May to July 2026"]), 0.0] for r in rows(RES / "3_pumped_hydro_by_hour.csv")],
        "flow": [[float(r[c]) / 1000 for c in ("2026-05 to 2026-07", "earlier months")] for r in flow] + [[model / 1000]],
        "regions": [[float(r[c]) for c in ("real_pct", "low_pct", "high_pct", "model_pct", "real_TWh", "model_TWh")] for r in regions],
    }, regions


def check_hover(name, lang, title, cells, regions):
    """The value in a tooltip against the row of the number table (already compared with the CSV)."""
    where = f"{name} {lang}, tooltip '{title}'"
    label, value = title.rsplit(": ", 1) if name != "flow" else title.split(": ", 1)
    numbers = [n.replace("−", "-") for n in re.findall(r"[−-]?\d+\.?\d*(?=%| GW|–|\))", value)]
    by = {r[0]: r[1:] for r in cells}
    num = lambda s: float(s.replace("−", "-"))  # noqa: E731
    if name == "coal":
        part = {"en": ["Output", "Running below full power", "Off, no overhaul listed", "Off, overhaul"],
                "zh": ["發電", "未達滿載", "停機，未列入大修", "停機，大修中"]}[lang]
        close(where, numbers[-1], num(by[label][part.index(value.rsplit(" ", 1)[0])]), 0.1, "tooltips")
    elif name == "peak":
        day, step = label.split(", ")
        column = {"en": ["Weekdays", "Saturdays", "Sundays"], "zh": ["平日", "週六", "週日"]}[lang].index(day) * 2 + (value.split()[0] in ("Model", "模型"))
        close(where, numbers[-1], num(by[step][column]), 1, "tooltips")
    elif name == "pumped":
        close(where, numbers[-1], num(by[label][0]), 0.01, "tooltips")
    elif name == "flow":
        for n, cell in zip(re.findall(r"([−-]?\d+\.\d) GW", value), by[label], strict=True):
            close(where, n, num(cell), 0.11, "tooltips")
    else:
        real, low_high, model = by[label][:3]
        same(where, "".join(value.split()[1:]), f"{model}%" if value.split()[0] in ("Model", "模型") else f"{real}%({low_high})", "tooltips")


def check_charts(blocks):
    expected, regions = expected_tables()
    for name, file in FILES.items():
        for lang in ("en", "zh"):
            figure = re.search(rf'<figure class="t-{lang} gap-chart".*?</figure>', blocks[name], re.S).group(0)
            saved = (RES / f"{file}_{lang}.svg").read_text(encoding="utf-8")
            wide, narrow = (re.search(rf'<svg [^>]*class="{w}".*?</svg>', figure, re.S).group(0) for w in ("wide", "narrow"))
            outside = plain(re.sub(r"<svg.*?</svg>|<details.*?</details>", " ", blocks[name], flags=re.S))
            # labels: the same as in the saved chart; its title, legend and source lines stand outside the plot
            texts = Counter(svg_texts(saved))
            for label in list((texts - Counter(svg_texts(wide))).elements()):
                compared["chart labels"] += 1
                if label not in outside and re.sub(r"\s", "", label) not in re.sub(r"\s", "", outside):
                    problems.append(f"{name} {lang}: '{label}' of the saved chart is not on the page")
            for label in (Counter(svg_texts(wide)) - texts).elements():
                problems.append(f"{name} {lang}: label '{label}' is not in the saved chart")
            axis = {"0", "50", "100"} if name == "peak" else set()
            a, b = (Counter(t for t in svg_texts(s) if t not in axis) for s in (wide, narrow))
            same(f"{name} {lang}, labels for phones", b, a, "chart labels")
            compared["chart labels"] += len(svg_texts(wide)) + len(svg_texts(narrow))
            # shapes: the same bars and lines as in the saved chart, within half a pixel
            shapes = [[float(n) for d in re.findall(r' d="([^"]*)"', s) for n in re.findall(r"-?\d+\.?\d*", d)] for s in (wide, saved)]
            compared["bars and lines"] += len(re.findall(r' d="', wide))
            if len(shapes[0]) != len(shapes[1]) or max(abs(x - y) for x, y in zip(*shapes)) > 0.5:
                problems.append(f"{name} {lang}: bars or lines differ from the saved chart")
            # number table and tooltips
            cells = table_cells(figure)
            same(f"{name} {lang}, rows of the number table", len(cells), len(expected[name]), "number tables")
            for row, values in zip(cells, expected[name]):
                shown = [n for c in row[1:] for n in c.split("–") if n]
                same(f"{name} {lang}, {row[0]}, columns", len(shown), len(values), "number tables")
                for n, v in zip(shown, values):
                    close(f"{name} {lang}, {row[0]}", n, v, 0.01 if name in ("pumped", "flow") else 0.1, "number tables")
            if name == "regions":
                same(f"regions {lang}, names", [r[0] for r in cells], [r["name_zh" if lang == "zh" else "name"] for r in regions], "number tables")
            for svg in (wide, narrow):
                for title in re.findall(r"<title>(.*?)</title>", svg):
                    check_hover(name, lang, plain(title), cells, regions)


# ---------- table and sources ----------

def check_table(block):
    details = dict(re.findall(r'<details class="gap-row" id="gap-([\w-]+)">(.*?)</details>', block, re.S))
    table = rows(ROOT / "data/model_gap_table.csv")
    same("table, rows", list(details), [r["id"].replace("_", "-") for r in table], "table")
    fields = {"default": ("PyPSA-Earth's default", "pypsa_default"), "data": ("Open Taiwanese data", "open_data"), "setup": ("Our setup", "setup_base"),
              "draft": ("2050 draft", "setup_draft2050"), "why": ("Why this effect", "effect_reason"), "next": ("Next step", "next_step")}
    for r in table:
        d, where = details[r["id"].replace("_", "-")], f"table, {r['id']}"
        for lang in ("en", "zh"):
            for css, column in (("part", "part"), ("text", "gap"), ("status", "status"), ("effect", "effect")):
                cell = re.search(rf'<span class="gap-{css}">(.*?)(?=<span class="gap-(?:part|text|status|effect)">|</summary>)', d, re.S).group(1)
                cell = re.sub(r'<span class="gap-label">.*?</span></span>', "", cell, flags=re.S)
                same(f"{where}, {column}_{lang}", span(cell, lang), [r[f"{column}_{lang}"].replace("`", "")], "table")
            for label, column in fields.values():
                m = re.search(rf'<dt><span class="t-en">{label}</span>.*?<dd>(.*?)</dd>', d, re.S)
                shown = span(re.sub(r"<ul.*?</ul>", "", m.group(1), flags=re.S), lang) if m else [""]
                same(f"{where}, {column}_{lang}", shown, [r[f"{column}_{lang}"].replace("`", "")], "table")
        links = [html.unescape(u) for u in re.findall(r'<li><a href="([^"]+)"', d)]
        same(f"{where}, links", links, re.findall(r"<(https?://[^>]+)>", r["open_data_links"]), "links")


def check_sources(blocks):
    sources, raw = rows(ROOT / "data/sources.csv"), rows(RES / "raw_files.csv")
    by_url = {}
    for s in sources:
        by_url.setdefault(s["landing_url"].rstrip("/"), set()).add(s["license"])
    for name in ("table", "sources"):
        for url, rest in re.findall(r'<li><a href="([^"]+)"[^>]*>.*?</a> (.*?)</li>', blocks[name], re.S):
            licence = (span(rest, "en") or [""])[0].replace("licence not recorded", "")
            known = {x for x in by_url.get(html.unescape(url).rstrip("/"), {""}) if x}
            same(f"{name}, licence of {url}", licence, known.pop() if len(known) == 1 else "", "links")
    copies = re.findall(r'<li><a href="([^"]+)"[^>]*>data\.gov\.tw (\d+), (\d{4})-(\d\d)-(\d\d)</a>', blocks["copies"])
    archive = [r for r in raw if r["copy_from"] == "Internet Archive"]
    same("copies", [(u, d, y + m + t) for u, d, y, m, t in copies],
         [(r["url"].replace("id_/", "/"), r["dataset"], re.search(r"/web/(\d{8})", r["url"]).group(1)) for r in archive], "links")
    datasets = set(re.findall(r"dataset/(\d+)", blocks["sources"]))
    for r in archive:
        if r["dataset"] not in datasets:
            problems.append(f"sources: dataset {r['dataset']} is missing")


def main():
    page = (ROOT / "docs/data-gaps.html").read_text(encoding="utf-8")
    body = re.search(r"<main.*?</main>", page, re.S).group(0)
    blocks = dict(re.findall(r"<!-- gap:(\w+) -->(.*?)<!-- /gap:\1 -->", body, re.S))
    check_text(re.sub(r"<!-- gap:(\w+) -->.*?<!-- /gap:\1 -->", " ", body, flags=re.S))
    check_charts(blocks)
    check_table(blocks["table"])
    check_sources(blocks)
    for p in problems:
        print("ERROR", p)
    print("compared: " + ", ".join(f"{n} {group}" for group, n in compared.items()))
    print(f"{len(problems)} differences")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
