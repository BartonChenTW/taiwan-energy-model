"""
Write the headline figures of Home and the section landing pages from the exported data.

A page marks a figure with <span data-fig="key"></span> (also <b> or <strong>). This script
computes each figure from docs/data/*.json (FIGURES below) and writes it into the element, so
the figures are never typed by hand and follow every export. stamp_assets.py runs it after the
navigation, and so does the exporter. Figures go into the HTML itself: the pages need no fetch
and show them without JavaScript.

Some sentences on those pages state facts in words ("net zero without new nuclear"). CLAIMS
checks them against the same data and warns when the data no longer supports them.

    python viewer/site_figures.py          # update the pages
    python viewer/site_figures.py --list   # every figure with its value and source
"""

from functools import lru_cache
from pathlib import Path
import csv
import html
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
FIG_RE = re.compile(r'(<(span|b|strong)\b[^>]*?\bdata-fig="([^"]+)"[^>]*>)([^<]*)(</\2>)')


@lru_cache(maxsize=None)
def data(name):
    return json.loads((DOCS / "data" / f"{name}.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def table(name):
    """A table of data/ (the page Data gaps is built from tables, not from docs/data)."""
    with open(ROOT / "data" / f"{name}.csv", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def cell(name, column, **where):
    found = [r for r in table(name) if all(r[k] == v for k, v in where.items())]
    if len(found) != 1:
        raise KeyError(f"data/{name}.csv: {len(found)} rows for {where}")
    return float(found[0][column])


# ---------- formatting ----------

def num(x, nd=1, unit=""):
    return f"{x:,.{nd}f}" + (f" {unit}" if unit else "")  # no-break space: "134 Mt" stays on one line


def pct(frac, nd=0):
    """A fraction (0.46) as a percentage ("46%")."""
    return f"{frac * 100:.{nd}f}%"


# ---------- Taiwan data ----------

def ts_rows(series, kind="history"):
    rows = [r for r in data("taiwan_timeseries")["rows"] if r["series"] == series and r["kind"] == kind]
    if not rows:
        raise KeyError(f"taiwan_timeseries.json has no {kind} rows for {series}")
    return rows


def ts_latest(series):
    return max(ts_rows(series), key=lambda r: int(str(r["year"])[:4]))


def ts_value(series, year):
    for r in ts_rows(series):
        if str(r["year"]) == str(year):
            return r["value"]
    raise KeyError(f"taiwan_timeseries.json: no {series} value for {year}")


def gen_year():
    return ts_latest("generation_total")["year"]


def gen_share(*carriers):
    y = gen_year()
    return sum(ts_value(f"generation_{c}", y) for c in carriers) / ts_value("generation_total", y)


def fact(indicator, year):
    for f in data("taiwan_catalog")["facts"]:
        if f["indicator_en"] == indicator and str(f["year"]) == str(year):
            return float(f["value"])
    raise KeyError(f"taiwan_catalog.json: no fact '{indicator}' for {year}")


SECTOR_ENERGY = (
    "industry", "transport", "residential", "services",
    "agriculture", "non_energy", "energy_own_use",
)


def sector_year():
    return ts_latest("sector_energy_industry")["year"]


def sector_total():
    y = sector_year()
    return sum(ts_value(f"sector_energy_{s}", y) for s in SECTOR_ENERGY)


def ts_series_count():
    return len({r["series"] for r in data("taiwan_timeseries")["rows"]})


def ts_refs_count():
    ts = data("taiwan_timeseries")
    used = {r["source_id"] for r in ts["rows"]}
    return sum(1 for s in ts.get("sources", []) if s["source_id"] in used)


def margins():
    return data("grid_data")["bottlenecks_and_upgrades"]["transfer_margins_2022"]


# ---------- model ----------

def fleet(fid):
    return next(f for f in data("model_data")["fleets"] if f["id"] == fid)


def potential_GW(*carriers):
    return sum(p["total_GW"] for p in data("model_data")["potential"] if p["carrier"] in carriers)


def featured_case():
    ix = data("index")
    return next(c for c in ix["cases"] if c["id"] == ix["featured"])


def actual_mix(label):
    return next(m for m in data("comparison")["actual_mix"] if m["label"] == label)


ACTUAL = "Taiwan (national) 2025"

# ---------- results ----------

STORAGE_OR_SHED = {"load shedding", "PHS", "battery"}


def scenario(label):
    return next(s for s in data("scenarios")["future"] if s["label"] == label)


def weather_scenario(label):
    return next(s for s in data("scenarios")["weather"] if s["label"] == label)


def mix_share(label, *carriers):
    """Share of generation (storage and load shedding left out, as for re_share)."""
    e = scenario(label)["energy_TWh"]
    total = sum(v for k, v in e.items() if k not in STORAGE_OR_SHED)
    return sum(e.get(c, 0.0) for c in carriers) / total


def blockade(base, days, season="summer"):
    """The full blockade (no imports of any fuel, no damage, no option) in the security index."""
    for s in data("security/index")["scenarios"]:
        c = dict(s["changed"])
        if s["base"] != base or c.pop("blockade_season", "summer") != season:
            continue
        if c == {"blockade_days": float(days), "lng_import_frac": 0.0, "coal_import_frac": 0.0, "oil_import_frac": 0.0}:
            return s
    raise KeyError(f"security/index.json: no full blockade of {days} days ({season}) on {base}")


def pathway_year(pid, year):
    p = next(p for p in data("sector_pathway")["pathways"] if p["id"] == pid)
    return next(y for y in p["years"] if y["year"] == year)


# ---------- data gaps ----------

BASE = "cases/tw_test2_highs_2013_fullyear_4h_6b_ls__elec_s_6_ec_lv1.0_Co2L-4H"
SHARES = "model_vs_reality/5_region_demand"


def gap_status(status):
    return str(sum(r["status_en"] == status for r in table("model_gap_table")))


def region_share(column, *regions):
    return num(sum(cell(SHARES, column, region=r) for r in regions), 1) + "%"


def coal_real_TWh():
    return sum(cell("official/moeaea_generation_by_source_annual", f"火力_燃煤_{who}(統計數值)", 西元年="2025")
               for who in ("台電", "民營電廠")) / 1000


def co2_over():
    """CO2 per kWh generated in the base case, compared with the latest official factor."""
    b = data(BASE)["summary"]
    return b["co2_Mt"] / b["generation_TWh"] / ts_latest("grid_emission_factor")["value"] - 1


def peak_days(column):
    steps = [r for r in table("model_vs_reality/2_peak_step") if r["source"] == "reality" and r["step"] == "00-04"]
    return sum(int(r[column]) for r in steps)


PATH = "official_imp"  # "Official options, all imports (no new nuclear)"


def path_imports_TWh():
    return sum(pathway_year(PATH, 2050)["imports_TWh"].values())


# key: (value, source). Values are computed when the pages are written.
FIGURES = {
    # Taiwan data (official statistics)
    "tw.import_dependence": (lambda: num(ts_latest("import_dependence")["value"], 1) + "%",
                             "taiwan_timeseries.json import_dependence, latest year (moeaea_indicators_annual)"),
    "tw.import_dependence.year": (lambda: str(ts_latest("import_dependence")["year"]), "same row, year"),
    "tw.gen_year": (gen_year, "taiwan_timeseries.json generation_total, latest year (moeaea_generation_annual)"),
    "tw.gen_total": (lambda: num(ts_latest("generation_total")["value"], 1, "TWh"),
                     "taiwan_timeseries.json generation_total, latest year (moeaea_generation_annual)"),
    "tw.gen_fossil_share": (lambda: pct(gen_share("gas", "coal")), "generation_gas + generation_coal over generation_total"),
    "tw.gen_gas_share": (lambda: pct(gen_share("gas"), 1), "generation_gas over generation_total"),
    "tw.gen_coal_share": (lambda: pct(gen_share("coal"), 1), "generation_coal over generation_total"),
    "tw.re_share": (lambda: num(ts_latest("re_share")["value"], 1) + "%",
                    "taiwan_timeseries.json re_share, latest year (moeaea_indicators_annual)"),
    "tw.re_share.year": (lambda: str(ts_latest("re_share")["year"]), "same row, year"),
    "tw.re_target_2030": (lambda: num(fact("Renewable share target", 2030), 0) + "%",
                          "taiwan_catalog.json fact 'Renewable share target', 2030"),
    "tw.ef": (lambda: num(ts_latest("grid_emission_factor")["value"], 3, "kg CO₂e/kWh"),
              "taiwan_timeseries.json grid_emission_factor, latest year"),
    "tw.ef.year": (lambda: str(ts_latest("grid_emission_factor")["year"]), "same row, year"),
    "tw.ts_series_count": (lambda: str(ts_series_count()), "taiwan_timeseries.json distinct series count"),
    "tw.sector.year": (sector_year, "taiwan_timeseries.json sector_energy_industry, latest year"),
    "tw.sector.total": (lambda: num(sector_total(), 0, "TWh"),
                        "taiwan_timeseries.json sum of sector_energy_* in latest year"),
    "tw.sector.industry": (lambda: num(ts_latest("sector_energy_industry")["value"], 0, "TWh"),
                           "taiwan_timeseries.json sector_energy_industry, latest year"),
    "tw.sector.transport": (lambda: num(ts_latest("sector_energy_transport")["value"], 0, "TWh"),
                            "taiwan_timeseries.json sector_energy_transport, latest year"),
    "tw.sector.non_energy": (lambda: num(ts_latest("sector_energy_non_energy")["value"], 0, "TWh"),
                             "taiwan_timeseries.json sector_energy_non_energy, latest year"),
    "tw.co2.energy": (lambda: num(ts_latest("co2_sector_direct_energy")["value"], 0, "Mt"),
                      "taiwan_timeseries.json co2_sector_direct_energy, latest year"),
    "tw.facts.count": (lambda: str(len(data("taiwan_catalog")["facts"])),
                       "taiwan_catalog.json facts count"),
    "tw.facts.to_verify": (lambda: str(sum(1 for f in data("taiwan_catalog")["facts"] if f["evidence"] == "search_summary")),
                           "taiwan_catalog.json facts with evidence=search_summary"),
    "tw.sources.catalog": (lambda: str(len(data("taiwan_catalog")["catalog"])),
                           "taiwan_catalog.json catalog count"),
    "tw.sources.used": (lambda: str(sum(1 for c in data("taiwan_catalog")["catalog"] if c["model_use"] == "used")),
                        "taiwan_catalog.json catalog entries with model_use=used"),
    "tw.sources.ts_refs": (lambda: str(ts_refs_count()),
                           "taiwan_timeseries.json distinct referenced sources"),
    "tw.peak_load": (lambda: num(ts_latest("peak_load")["value"], 1, "GW"),
                     "taiwan_timeseries.json peak_load, latest year (taipower_peak_annual)"),
    "tw.peak_load.year": (lambda: str(ts_latest("peak_load")["year"]), "same row, year"),
    "tw.demand_growth": (lambda: num(fact("Forecast demand growth 2025-2034", "2025-2034"), 1) + "%",
                         "taiwan_catalog.json fact 'Forecast demand growth 2025-2034' (moea_psd_fy2024)"),
    "tw.margin_s2c": (lambda: num(margins()["south_to_central_MW"], 0, "MW"),
                      "grid_data.json transfer_margins_2022.south_to_central_MW (ndc_2050_grid_storage)"),
    "tw.margin_c2n": (lambda: num(margins()["central_to_north_MW"], 0, "MW"),
                      "grid_data.json transfer_margins_2022.central_to_north_MW (ndc_2050_grid_storage)"),
    "tw.lng_terminals": (lambda: str(len(data("grid_data")["lng_terminals"])),
                         "grid_data.json lng_terminals, count (cpc_lng_network)"),
    "tw.gas_stock_2027": (lambda: num(fact("Natural gas statutory safety stock (2027 target)", "2027 (target)"), 0),
                          "taiwan_catalog.json fact 'Natural gas statutory safety stock (2027 target)'"),
    # The model
    "model.regions": (lambda: str(len(data("model_data")["network"]["regions"])), "model_data.json network.regions, count"),
    "model.substations": (lambda: num(len(data("model_data")["network"]["buses"]), 0),
                          "model_data.json network.buses, count (base network elec.nc)"),
    "model.lines": (lambda: num(len(data("model_data")["network"]["lines"]), 0), "model_data.json network.lines, count"),
    "model.step_h": (lambda: num(featured_case()["step_h"], 0), "index.json featured case, step_h"),
    "model.weather_year": (lambda: str(data("index")["setup"]["weather_year"]), "index.json setup.weather_year"),
    "model.fleet_today_GW": (lambda: num(fleet("today")["total_GW"], 1, "GW"), "model_data.json fleets[today].total_GW"),
    "model.fleet_today_plants": (lambda: num(len(fleet("today")["plants"]), 0), "model_data.json fleets[today].plants, count"),
    "model.fleet_date": (lambda: str(data("index")["setup"]["fleet_date"]), "index.json setup.fleet_date"),
    "model.fleet_2030_GW": (lambda: num(fleet("plan2030")["total_GW"], 1, "GW"), "model_data.json fleets[plan2030].total_GW"),
    "model.fleet_2034_GW": (lambda: num(fleet("plan2034")["total_GW"], 1, "GW"), "model_data.json fleets[plan2034].total_GW"),
    "model.pot_solar": (lambda: num(potential_GW("solar"), 1, "GW"), "model_data.json potential[solar].total_GW"),
    "model.pot_onwind": (lambda: num(potential_GW("onwind"), 1, "GW"), "model_data.json potential[onwind].total_GW"),
    "model.pot_offwind_fixed": (lambda: num(potential_GW("offwind-ac", "offwind-dc"), 1, "GW"),
                                "model_data.json potential[offwind-ac + offwind-dc].total_GW"),
    "model.pot_offwind_float": (lambda: num(potential_GW("offwind-float"), 1, "GW"),
                                "model_data.json potential[offwind-float].total_GW"),
    "model.mix_gas": (lambda: pct(data("comparison")["taiwan"]["mix_share"]["gas"]), "comparison.json taiwan.mix_share.gas"),
    "model.mix_coal": (lambda: pct(data("comparison")["taiwan"]["mix_share"]["coal"]), "comparison.json taiwan.mix_share.coal"),
    "model.mix_re": (lambda: pct(data("comparison")["taiwan"]["mix_share"]["renewables"]),
                     "comparison.json taiwan.mix_share.renewables"),
    "check.actual_year": (lambda: str(actual_mix(ACTUAL)["year"]), f"comparison.json actual_mix['{ACTUAL}'].year"),
    "check.actual_gas": (lambda: pct(actual_mix(ACTUAL)["mix_share"]["gas"], 1), f"comparison.json actual_mix['{ACTUAL}'] gas"),
    "check.actual_coal": (lambda: pct(actual_mix(ACTUAL)["mix_share"]["coal"], 1), f"comparison.json actual_mix['{ACTUAL}'] coal"),
    "check.actual_re": (lambda: pct(actual_mix(ACTUAL)["mix_share"]["renewables"], 1),
                        f"comparison.json actual_mix['{ACTUAL}'] renewables"),
    "check.default.demand": (lambda: num(data("comparison")["default"]["demand_TWh"], 1, "TWh"),
                             "comparison.json default.demand_TWh"),
    "check.default.nuclear": (lambda: num(data("comparison")["default"]["capacity_GW"]["nuclear"], 1, "GW"),
                              "comparison.json default.capacity_GW.nuclear"),
    "check.taiwan.demand": (lambda: num(data("comparison")["taiwan"]["demand_TWh"], 1, "TWh"),
                            "comparison.json taiwan.demand_TWh"),
    "check.taiwan.peak": (lambda: num(data("comparison")["taiwan"]["peak_GW"], 1, "GW"),
                          "comparison.json taiwan.peak_GW"),
    "check.ref.peak": (lambda: num(data("comparison")["reference"]["peak_GW_2024"], 1, "GW"),
                       "comparison.json reference.peak_GW_2024"),
    # Results
    "res.today.re_share": (lambda: pct(scenario("today")["re_share"]), "scenarios.json future[today].re_share"),
    "res.today.gas_share": (lambda: pct(mix_share("today", "CCGT", "OCGT")), "scenarios.json future[today].energy_TWh, CCGT + OCGT"),
    "res.today.coal_share": (lambda: pct(mix_share("today", "coal")), "scenarios.json future[today].energy_TWh, coal"),
    "res.today.co2": (lambda: num(scenario("today")["co2_Mt"], 0, "Mt"), "scenarios.json future[today].co2_Mt"),
    "res.today.unserved": (lambda: num(scenario("today")["unserved_GWh"] / 1000, 2, "TWh"),
                           "scenarios.json future[today].unserved_GWh"),
    "res.today.unserved_pct": (lambda: pct(scenario("today")["unserved_GWh"] / 1000 / scenario("today")["demand_TWh"], 2),
                               "scenarios.json future[today], unserved_GWh over demand_TWh"),
    "res.2030.re_share": (lambda: pct(scenario("2030")["re_share"]), "scenarios.json future[2030].re_share"),
    "res.2034.re_share": (lambda: pct(scenario("2034")["re_share"]), "scenarios.json future[2034].re_share"),
    "res.2030.coal_share": (lambda: pct(mix_share("2030", "coal")), "scenarios.json future[2030].energy_TWh, coal"),
    "res.2034.coal_share": (lambda: pct(mix_share("2034", "coal")), "scenarios.json future[2034].energy_TWh, coal"),
    "res.2030.co2": (lambda: num(scenario("2030")["co2_Mt"], 0), "scenarios.json future[2030].co2_Mt"),
    "res.2034.co2": (lambda: num(scenario("2034")["co2_Mt"], 0, "Mt"), "scenarios.json future[2034].co2_Mt"),
    "res.2030.unserved": (lambda: num(scenario("2030")["unserved_GWh"] / 1000, 2), "scenarios.json future[2030].unserved_GWh"),
    "res.2034.unserved": (lambda: num(scenario("2034")["unserved_GWh"] / 1000, 2, "TWh"),
                          "scenarios.json future[2034].unserved_GWh"),
    "res.w2018.unserved": (lambda: num(weather_scenario("2018")["unserved_GWh"] / 1000, 2, "TWh"),
                           "scenarios.json weather[2018].unserved_GWh"),
    "res.w2018.re_share": (lambda: pct(weather_scenario("2018")["re_share"]),
                           "scenarios.json weather[2018].re_share"),
    "res.runs.total": (lambda: str(len(data("index")["cases"])),
                       "index.json cases count"),
    "res.runs.full_year": (lambda: str(sum(1 for c in data("index")["cases"] if c["snapshots"] >= 1000)),
                           "index.json full-year cases count (snapshots >= 1000)"),
    "sec.lng_stock_days": (lambda: num(data("security/index")["levers"]["lng_stock_days"]["default"], 0),
                           "security/index.json levers.lng_stock_days.default (secondary sources, to verify)"),
    "sec.today30_unmet": (lambda: pct(blockade("today", 30)["metrics"]["short_share"]),
                          "security/index.json, today, 30-day full blockade from 1 July: metrics.short_share"),
    # Data gaps (tables of data/, checked by data/check_gap_table.py)
    "gap.count": (lambda: str(len(table("model_gap_table"))), "model_gap_table.csv, rows"),
    "gap.closed": (lambda: gap_status("Closed"), "model_gap_table.csv, status_en Closed"),
    "gap.partly": (lambda: gap_status("Partly closed"), "model_gap_table.csv, status_en Partly closed"),
    "gap.open": (lambda: gap_status("Open"), "model_gap_table.csv, status_en Open"),
    "gap.taipei.model": (lambda: region_share("model_pct", "TW0 1"), "5_region_demand.csv, TW0 1, model_pct"),
    "gap.taipei.real": (lambda: region_share("real_pct", "TW0 1"), "5_region_demand.csv, TW0 1, real_pct"),
    "gap.taipei.high": (lambda: region_share("high_pct", "TW0 1"), "5_region_demand.csv, TW0 1, high_pct"),
    "gap.north.model": (lambda: region_share("model_pct", "TW0 1", "TW0 4"), "5_region_demand.csv, TW0 1 + TW0 4, model_pct"),
    "gap.north.real": (lambda: region_share("real_pct", "TW0 1", "TW0 4"), "5_region_demand.csv, TW0 1 + TW0 4, real_pct"),
    "gap.coal.model": (lambda: num(data(BASE)["results"]["energy_TWh"]["coal"], 1, "TWh"), "base case, results.energy_TWh.coal"),
    "gap.coal.real": (lambda: num(coal_real_TWh(), 1, "TWh"),
                      "moeaea_generation_by_source_annual.csv, 2025, coal of Taipower and private plants"),
    "gap.co2.over": (lambda: pct(co2_over()), "base case, co2_Mt over generation_TWh, against grid_emission_factor (latest)"),
    "gap.unserved": (lambda: num(data(BASE)["summary"]["unserved_GWh"], 1, "GWh"), "base case, summary.unserved_GWh"),
    "gap.peak.clear": (lambda: str(peak_days("clear_days")), "2_peak_step.csv, reality, clear_days"),
    "gap.peak.days": (lambda: str(peak_days("clear_days") + peak_days("unclear_days")), "2_peak_step.csv, reality, all days"),
    "gap.pumped.evening": (lambda: num(cell("model_vs_reality/3_pumped_hydro", "GWh_17_to_22h_pct", units="May to July 2026"), 0) + "%",
                           "3_pumped_hydro.csv, GWh_17_to_22h_pct"),
    "path.imports": (lambda: num(round(path_imports_TWh(), -1), 0, "TWh"),
                     f"sector_pathway.json pathways[{PATH}] 2050 imports_TWh, sum, rounded to 10"),
}


# Statements in words on Home and results.html, checked against the data.
def _claims():
    y = pathway_year(PATH, 2050)
    full_rating = [c for c in data("index")["cases"] if "smax1" in c["run"]]
    return {
        "2050 (official options, all imports): net zero": y["co2"]["net_Mt"] <= y["co2"]["cap_Mt"] + 1e-6,
        "2050 (official options, all imports): no new nuclear": y["capacity_GW"].get("nuclear", {}).get("total_GW", 0) == 0,
        # in the model's 4- and 24-hour averages; the text also names the hourly shortage of issue #1
        "2050 (official options, all imports): no unmet demand": y["load_shedding_TWh"] < 0.05,
        "today, lines at full rating: no unserved demand": bool(full_rating) and all(c["unserved_GWh"] == 0 for c in full_rating),
        "today's fleet: no nuclear": not any(p["group"] == "nuclear" for p in fleet("today")["plants"]),
        "Taiwan data: renewable share and generation shares are of the same year":
            str(ts_latest("re_share")["year"]) == str(gen_year()),
        "2050 imports: ammonia, synthetic methane and synthetic oil are the largest":
            sorted(y["imports_TWh"], key=y["imports_TWh"].get)[-3:] == sorted(
                ["NH3 import", "synthetic gas import", "synthetic oil import"], key=y["imports_TWh"].get),
        "2018 weather: less unserved demand than 2013":
            weather_scenario("2018")["unserved_GWh"] < weather_scenario("2013")["unserved_GWh"],
        "2030/2034 plans: renewable share rises and CO2 falls": (
            scenario("today")["re_share"] < scenario("2030")["re_share"] <= scenario("2034")["re_share"]
            and scenario("today")["co2_Mt"] > scenario("2030")["co2_Mt"] > scenario("2034")["co2_Mt"]
        ),
        "Taiwan sectors: industry is the largest energy-using sector":
            all(
                ts_value("sector_energy_industry", sector_year()) > ts_value(f"sector_energy_{s}", sector_year())
                for s in SECTOR_ENERGY if s != "industry"
            ),
    }


def check_claims():
    return [name for name, ok in _claims().items() if not ok]


def value(key):
    if key not in FIGURES:
        raise KeyError(f"unknown figure '{key}'; add it to FIGURES in viewer/site_figures.py")
    return FIGURES[key][0]()


def apply(docs=DOCS):
    changed = []
    for path in sorted(docs.glob("*.html")):
        text = path.read_text(encoding="utf-8")
        if "data-fig=" not in text:
            continue
        new = FIG_RE.sub(lambda m: m.group(1) + html.escape(value(m.group(3)), quote=False) + m.group(5), text)
        if new != text:
            path.write_text(new, encoding="utf-8")
            changed.append(path.name)
    for name in check_claims():
        print(f"WARNING site_figures: the data no longer supports '{name}'; update the text on index.html and results.html")
    return changed


if __name__ == "__main__":
    if "--list" in sys.argv:
        for key, (_, source) in FIGURES.items():
            print(f"{key:<28} {value(key):<12} {source}")
        for name, ok in _claims().items():
            print(f"claim {'ok  ' if ok else 'FAIL'} {name}")
    else:
        changed = apply()
        print(f"figures updated in {len(changed)} page(s): {', '.join(changed) or 'none'}")
        sys.exit(1 if check_claims() else 0)
