"""Compare the published base case with real, open Taiwanese data: tables and charts.

    python data/build_model_vs_reality.py

Reads the raw files listed in data/model_vs_reality/raw_files.csv (each is checked against its
SHA-256 first) and writes the result tables and SVG charts to data/model_vs_reality/. Needs pandas
and pyarrow, not the PyPSA-Earth model. The raw files are too large for git. Their folder is
E:/Barton/Data/taiwan-energy-model/raw; set TEM_RAW_DIR if it is elsewhere. The 10-minute files are
converted once to Parquet, in a folder `compact` next to it.

The five comparisons (reality = Taipower open data; model = Test 2, weather year 2013):
  1 coal and gas plants    2 demand by day and time of the daily peak    3 pumped hydro
  4 flow from the centre to the north    5 demand per model region
All real times are Taiwan time (UTC+8). The model series is in UTC and is shifted by 8 hours.
"""

import hashlib
import io
import json
import os
import re
import sys
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "model_vs_reality"
RAW = Path(os.environ.get("TEM_RAW_DIR", "E:/Barton/Data/taiwan-energy-model/raw"))
CASE = ROOT / "docs/data/cases/tw_test2_highs_2013_fullyear_4h_6b_ls__elec_s_6_ec_lv1.0_Co2L-4H.json"
MONTHS = ("2026-05-01", "2026-07-31")       # the 10-minute files published now
OFF = 0.01                                  # a unit is off below 1% of its capacity
BLOCKS = ["00-04", "04-08", "08-12", "12-16", "16-20", "20-24"]   # the model's steps, Taiwan time
NEW = "2026-12-24"                          # download date of the publisher's files


def read_csv(name, encoding="utf-8-sig", **kw):
    return pd.read_csv(RAW / name, encoding=encoding, **kw)


def save(table, name, digits=3):
    table.round(digits).to_csv(OUT / name, index=False, encoding="utf-8", lineterminator="\n")
    return table


def check_raw_files():
    """Stop if a raw file is missing or differs from the one the results were made with."""
    files = pd.read_csv(OUT / "raw_files.csv", dtype=str, keep_default_na=False)
    for r in files.itertuples():
        with open(RAW / r.file, "rb") as fh:
            if hashlib.file_digest(fh, "sha256").hexdigest() != r.sha256:
                sys.exit(f"{r.file} differs from data/model_vs_reality/raw_files.csv")
    print(f"{len(files)} raw files match their SHA-256")
    return files


def ten_minutes(name):
    """A 10-minute file as a table (one column per unit), from Parquet after the first time.

    Two published files hold one day twice (identical rows), and three archived copies are cut off
    at 5 MiB: the complete records before the cut are used.
    """
    cache = RAW.parent / "compact" / (name.replace("/", "_").removesuffix(".json") + ".parquet")
    if cache.exists() and cache.stat().st_mtime > (RAW / name).stat().st_mtime:
        return pd.read_parquet(cache)
    text = (RAW / name).read_text(encoding="utf-8-sig", errors="replace")
    try:
        records = json.loads(text)["records"]
    except json.JSONDecodeError:
        records = json.loads(text[:text.rfind("},{")] + "}]}}")["records"]
    rows = pd.DataFrame(records[records["CATALOG"].replace("UNIT_", "")])
    rows = rows.rename(columns={"NET_P": "MW", "P": "MW"}).drop_duplicates()
    rows["MW"] = pd.to_numeric(rows.MW)
    rows["name"] = rows.FUEL_TYPE + "|" + rows.UNIT_NAME
    table = rows.pivot(index="DATETIME", columns="name", values="MW")   # fails on conflicting rows
    table.index = pd.to_datetime(table.index)
    cache.parent.mkdir(exist_ok=True)
    table.to_parquet(cache)
    return table


def fuel(table, name):
    part = table.loc[:, table.columns.str.startswith(name + "|")]
    return part.rename(columns=lambda c: c.split("|")[1])


# ---- 1 coal and gas plants ---------------------------------------------------------------------

COAL = {"林口": "Linkou", "台中": "Taichung", "大林": "Talin", "和平": "Ho-Ping", "興達": "Hsinta"}
GAS = {"大潭": "Tatan", "通霄": "Tunghsiao", "興達": "Hsinta CC", "南部": "Nanpu", "大林": "Talin gas"}
GAS_OLD = {"潭複": "大潭", "通複": "通霄", "興複": "興達", "南複": "南部"}


def capacities():
    """Rated MW per unit from Taipower's unit list of 2026-09-24 (data/official/)."""
    units = json.loads((ROOT / "data/official/taipower_units_20260924.json").read_text(encoding="utf-8-sig"))
    mw = {}
    for r in units["aaData"]:
        kind, name, cap = r["機組類型"], re.sub(r"\(.*", "", r["機組名稱"]), r["裝置容量(MW)"]
        if "燃煤" in kind and name[-1].isdigit() and cap != "-":
            mw["coal", name] = float(cap)
        elif kind == "燃氣" and re.match("大潭|通霄CC|興達CC|南部|大林#6", name) and cap != "-":
            mw["gas", name] = float(cap)
    return mw


def overhauls():
    """Overhaul periods per part of a unit: past ones (dataset 33581), then planned ones (35393)."""
    past = read_csv(f"33581/{NEW}/001.csv", "cp950", dtype=str).iloc[:, :3]
    plan = read_csv(f"35393/{NEW}/001.csv", dtype=str)
    past.columns = ["name", "start", "end"]
    plan["name"] = plan.機組名稱 + "|" + plan.備註.fillna("")
    plan = plan.loc[plan.能源別.isin(["燃煤", "燃氣"]), ["name", "開始日期", "結束日期"]]
    plan.columns = past.columns
    rows = []
    for source, table in (("past", past), ("plan", plan)):
        for r in table.itertuples():
            name, _, part = r.name.replace("CC", "").partition("|")
            unit = re.fullmatch(r"(林口|台中|興達|大林)#(\d+)", name)
            block = re.fullmatch(r"(潭複|大潭|通複|興複|南複|南部)(GT|ST|#|UNIT)(\d)\d?(?:-\d)?", name)
            if source == "plan" and part[:2] in ("GT", "ST"):
                key, part = ("gas", f"{name[:2]}CC{name[2:]}"), part
            elif unit and unit[0] not in ("大林#5", "大林#6"):
                key, part = ("coal", unit[0]), "all"
            elif unit:
                key, part = ("gas", unit[0]), "all"
            elif block:
                plant = GAS_OLD.get(block[1], block[1])
                key = ("gas", f"{plant}CC#{block[3]}")
                part = "all" if block[2] in ("#", "UNIT") or key[1] == "南部CC#4" else name[2:]
            elif source == "plan" and name == "南部#4":
                key, part = ("gas", "南部CC#4"), "all"
            else:
                continue
            rows.append((*key, part, pd.to_datetime(r.start), pd.to_datetime(r.end), source))
    return pd.DataFrame(rows, columns=["type", "unit", "part", "start", "end", "source"])


def in_overhaul(work, kind, unit, days, part=None):
    """For each day: is the unit (or this part of it) in a listed overhaul?"""
    out = pd.Series(False, index=days)
    for r in work[(work.type == kind) & (work.unit == unit)].itertuples():
        if part is None or r.part == part:
            out |= (days >= r.start) & (days <= r.end)
    return out


def split_capacity(output, cap, work, kind):
    """Share of the units' capacity (%): output, below full output, off in an overhaul, off otherwise."""
    parts = []
    for unit in output:
        mw = output[unit].clip(lower=0)
        off = mw <= OFF * cap[kind, unit]
        planned = in_overhaul(work, kind, unit, output.index.normalize().unique())
        planned = planned.reindex(output.index.normalize()).to_numpy()
        n = len(mw)
        parts.append({"unit": unit, "MW": cap[kind, unit], "output": mw.sum() / n,
                      "off_overhaul": (off & planned).sum() / n * cap[kind, unit],
                      "off_other": (off & ~planned).sum() / n * cap[kind, unit],
                      "off_hours_pct": off.mean() * 100})
    t = pd.DataFrame(parts)
    t["below_full"] = t.MW - t.output - t.off_overhaul - t.off_other
    return t


SPLIT = ["output", "below_full", "off_other", "off_overhaul"]


def percent(t):
    return {**{f"{c}_pct": t[c].sum() / t.MW.sum() * 100 for c in SPLIT}, "GW": t.MW.sum() / 1000}


def daily_file(name, peak_gw):
    """The daily file (19995). Unit columns are in 10 MW at the moment of the daily peak.

    In the file for 2025-2026 the values from the column 氣渦輪 on stand one column too far to the
    left and the last column is empty; they are moved back here.
    """
    d = read_csv(name, low_memory=False)
    d.columns = [re.sub(r"\(萬瓩\)|\(%\)|\(百萬度\)", "", c) for c in d]
    if d.iloc[:, -1].isna().all():
        first = d.columns.get_loc("氣渦輪")
        d = pd.concat([d.iloc[:, :first], d.iloc[:, first:].shift(1, axis=1)], axis=1)
    d.index = pd.to_datetime(d.日期.astype(str))
    d["peak_GW"] = d.尖峰負載 * peak_gw
    d["GWh"] = d.工業用電 + d.民生用電
    return d


def coal_and_gas(units, daily, old_daily, case):
    cap, work = capacities(), overhauls()
    rows, plants = [], []

    # a) every 10 minutes, May to July 2026; units owned by Taipower only
    ten = {"coal": fuel(units, "燃煤"), "gas": fuel(units, "燃氣")}
    for kind in ten:
        ten[kind] = ten[kind][[u for u in ten[kind] if (kind, u) in cap and u != "興達#4"]]
        t = split_capacity(ten[kind], cap, work, kind)
        rows.append({"type": kind, "period": "2026-05 to 2026-07", "basis": "every 10 minutes",
                     "plants": "Taipower, without Hsinta coal (reserve)" if kind == "coal" else "Taipower combined cycle",
                     **percent(t)})
        t["plant"] = t.unit.str[:2].map(COAL if kind == "coal" else GAS)
        for plant, p in t.groupby("plant", sort=False):
            plants.append({"type": kind, "plant": plant, "period": "2026-05 to 2026-07",
                           "basis": "every 10 minutes", **percent(p)})

    # b) once a day, at the daily peak: all coal plants of the model, with private Ho-Ping
    names = [u for (kind, u) in cap if kind == "coal"]
    both = pd.concat([old_daily, daily])
    coal = both[names].astype(float) * 10
    for label, a, b in (("2026-05 to 2026-07", *MONTHS), ("2023-01 to 2024-05", "2023-01-01", "2024-05-31"),
                        ("2025", "2025-01-01", "2025-12-31"), ("2026-01 to 2026-11", "2026-01-01", "2026-11-30")):
        x = coal[a:b]
        same = x[[u for u in x if u in ten["coal"]]]
        t = split_capacity(same, cap, work, "coal")
        rows.append({"type": "coal", "period": label, "basis": "once a day at the peak",
                     "plants": "Taipower, without Hsinta coal (reserve)", **percent(t)})
        t = split_capacity(x, cap, work, "coal")
        rows.append({"type": "coal", "period": label, "basis": "once a day at the peak",
                     "plants": "all coal plants of the model", **percent(t)})
        if label == "2025":
            t["plant"] = t.unit.str[:2].map(COAL)
            for plant, p in t.groupby("plant", sort=False):
                plants.append({"type": "coal", "plant": plant, "period": label,
                               "basis": "once a day at the peak", **percent(p)})

    # availability range for a model run, 40 months: highest = only listed overhauls out, middle = share of
    # the capacity that was running at the daily peak, lowest = share that was really used
    t = split_capacity(coal, cap, work, "coal")
    t["plant"] = t.unit.str[:2].map(COAL)
    t["listed"] = [in_overhaul(work[work.source == "past"], "coal", u, pd.date_range("2020-01-01", "2025-12-31")).mean() for u in t.unit]
    ranges = []
    for plant, x in [*t.groupby("plant", sort=False), ("all", t), ("all without Hsinta", t[t.plant != "Hsinta"])]:
        listed = x[~x.plant.isin(["Ho-Ping", "Hsinta"])]        # private and reserve plants: no usable list
        ranges.append({"plant": plant, "GW": x.MW.sum() / 1000,
                       "highest_pct": 100 - (listed.listed * listed.MW).sum() / listed.MW.sum() * 100 if len(listed) else None,
                       "middle_pct": 100 - (x.off_overhaul + x.off_other).sum() / x.MW.sum() * 100,
                       "lowest_pct": x.output.sum() / x.MW.sum() * 100})
    save(pd.DataFrame(ranges), "1_coal_availability.csv", 1)

    s = case["results"]
    for kind, carrier in (("coal", "coal"), ("gas", "CCGT")):
        cf = s["capacity_factor"][carrier] * 100
        rows.append({"type": kind, "period": "model year (2013 weather)", "basis": "every 4 hours",
                     "plants": "model base case", "output_pct": cf, "below_full_pct": 100 - cf,
                     "off_other_pct": 0 if kind == "coal" else None, "off_overhaul_pct": 0,
                     "GW": s["capacity_GW"][carrier]})
    save(pd.DataFrame(rows), "1_plant_use.csv", 1)
    save(pd.DataFrame(plants), "1_plant_use_by_plant.csv", 1)

    # each unit over the 92 days: hours on, listed overhaul, highest output that lasted (99th percentile)
    t = []
    for kind in ten:
        for unit in ten[kind]:
            mw, c = ten[kind][unit], cap[kind, unit]
            days = in_overhaul(work, kind, unit, mw.index.normalize().unique())
            t.append({"type": kind, "unit": unit, "MW": c, "hours_on": (mw > OFF * c).sum() / 6, "hours_total": len(mw) / 6,
                      "listed_overhaul_days": int(days.sum()), "output_pct": mw.clip(lower=0).mean() / c * 100,
                      "output_when_on_pct": mw[mw > OFF * c].mean() / c * 100, "p99_output_pct": mw.quantile(0.99) / c * 100})
    save(pd.DataFrame(t), "1_units_2026-05_to_07.csv", 1)

    # c) share of capacity in a listed overhaul, 2020-2025. In a gas block the gas turbines count for
    #    two thirds and the steam turbine for one third (assumption).
    days, t = pd.date_range("2020-01-01", "2025-12-31"), []
    past = work[work.source == "past"]
    for kind in ten:
        for unit in ten[kind]:
            parts = sorted(past[(past.type == kind) & (past.unit == unit)].part.unique())
            turbines = [p for p in parts if p.startswith("GT")]
            weight = {p: 1.0 if p == "all" else 1 / 3 if p.startswith("ST") else 2 / 3 / len(turbines) for p in parts}
            out = sum((in_overhaul(past, kind, unit, days, p) * w for p, w in weight.items()), pd.Series(0.0, index=days))
            t.append(pd.DataFrame({"type": kind, "unit": unit, "MW": cap[kind, unit], "out": out.clip(upper=1)}))
    t = pd.concat(t)
    t["out_MW"] = t.out * t.MW
    share = lambda g: g.out_MW.sum() / g.MW.sum() * 100  # noqa: E731
    by_year = t.groupby(["type", t.index.year]).apply(share, include_groups=False).unstack(0)
    by_month = t.groupby(["type", t.index.month]).apply(share, include_groups=False).unstack(0)
    by_year.index, by_month.index = by_year.index.astype(str), [f"month {m:02d}" for m in by_month.index]
    mean = t.groupby("type").apply(share, include_groups=False).to_frame("2020-2025").T
    table = pd.concat([mean, by_year, by_month]).rename_axis("period").reset_index()
    save(table.rename(columns={"coal": "coal_out_pct", "gas": "gas_out_pct"}), "1_overhaul_share.csv", 1)
    return pd.DataFrame(rows), pd.DataFrame(plants)


# ---- 2 demand ----------------------------------------------------------------------------------

def DAY(d):
    return "Sunday" if d.dayofweek == 6 else "Saturday" if d.dayofweek == 5 else "weekday"


def peak_moment(units, daily):
    """When was the daily peak? The daily file gives the output of each plant at that moment, and the
    10-minute file shows when all of them had exactly this output. Compared are the coal units and the
    larger hydro and pumped-hydro plants. Clear if all near matches (within 15 MW in total) fall in one
    4-hour step of the model. Solar output at the peak is not used, so it can confirm the result."""
    x = fuel(units, "燃煤").copy()
    for kind, plants in (("抽蓄發電", ("明潭", "大觀二")), ("水力", ("德基", "青山", "谷關", "天輪", "馬鞍", "卓蘭", "龍澗", "碧海"))):
        for plant in plants:
            x[plant] = fuel(units, kind).filter(like=plant).sum(axis=1)
    rows = []
    for day, now in x.groupby(x.index.normalize()):
        gap = (now - daily.loc[day, x.columns].astype(float) * 10).abs().sum(axis=1)
        near = gap[gap <= gap.min() + 15].index
        steps = sorted({t.hour // 4 for t in near})
        rows.append({"date": day.date(), "day": DAY(day), "best_match": gap.idxmin().strftime("%H:%M"),
                     "difference_MW": gap.min(), "median_difference_MW": gap.median(),
                     "first_match": near.min().strftime("%H:%M"), "last_match": near.max().strftime("%H:%M"),
                     "step": BLOCKS[steps[0]] if len(steps) == 1 else "not clear",
                     "solar_at_peak_MW": float(daily.loc[day, "太陽能發電"]) * 10})
    return pd.DataFrame(rows)


def demand(units, daily, case):
    peaks = save(peak_moment(units, daily), "2_peak_time_by_day.csv", 0)
    model = pd.Series(case["inputs"]["demand_MW"], index=pd.to_datetime(case["inputs"]["time"]) + pd.Timedelta("8h")) / 1000
    model = model[model.groupby(model.index.normalize()).transform("size") == 6]    # whole Taiwan days
    m = pd.DataFrame({"GWh": model.groupby(model.index.normalize()).sum() * 4,
                      "peak_GW": model.groupby(model.index.normalize()).max(),
                      "step": [BLOCKS[t.hour // 4] for t in model.groupby(model.index.normalize()).idxmax()]})
    rows, steps = [], []
    for who, d, periods in (("reality", daily, {"May to July 2026": MONTHS, "2025": ("2025-01-01", "2025-12-31")}),
                            ("model", m, {"May to July 2013": ("2013-05-01", "2013-07-31"), "2013": ("2013-01-01", "2013-12-31")})):
        for label, (a, b) in periods.items():
            x = d[a:b]
            week, end = x[x.index.dayofweek < 5], x[x.index.dayofweek >= 5]
            rows.append({"source": who, "period": label, "days": len(x), "GWh_weekday": week.GWh.mean(), "GWh_weekend": end.GWh.mean(),
                         "weekend_to_weekday_pct": end.GWh.mean() / week.GWh.mean() * 100,
                         "peak_GW_weekday": week.peak_GW.mean(), "peak_GW_weekend": end.peak_GW.mean(),
                         "mean_to_peak_weekday_pct": (week.GWh / 24 / week.peak_GW).mean() * 100,
                         "mean_to_peak_weekend_pct": (end.GWh / 24 / end.peak_GW).mean() * 100, "highest_peak_GW": x.peak_GW.max()})
    x = m["2013-05-01":"2013-07-31"]
    for day in ("weekday", "Saturday", "Sunday"):
        for who, col in (("reality", peaks[peaks.day == day].step), ("model", x[x.index.map(DAY) == day].step)):
            n = col.value_counts()
            clear = n.drop("not clear", errors="ignore").sum()
            steps += [{"source": who, "day": day, "step": b, "count": int(n.get(b, 0)), "share_pct": n.get(b, 0) / clear * 100,
                       "clear_days": int(clear), "unclear_days": int(n.get("not clear", 0))} for b in BLOCKS]
    save(pd.DataFrame(rows), "2_demand_by_day.csv", 1)

    # all days since 2025: was it dark at the daily peak (solar output below 50 MW)?
    dark = pd.DataFrame({"dark": daily.太陽能發電.astype(float) < 5, "day": daily.index.map(DAY), "quarter": daily.index.to_period("Q").astype(str)})
    dark = pd.concat([dark, dark.loc["2025"].assign(quarter="2025 (year)")])
    dark = dark.groupby(["quarter", "day"]).dark.agg(days="size", peak_after_dark_pct=lambda v: v.mean() * 100).reset_index()
    save(dark, "2_peak_after_dark.csv", 1)

    # time zone of the model: average solar output and demand by the hour written in the file
    raw = pd.DataFrame({"demand_GW": case["inputs"]["demand_MW"], "solar_availability": case["inputs"]["availability"]["solar"]},
                       index=pd.to_datetime(case["inputs"]["time"]))
    hours = raw.groupby(raw.index.hour).mean()
    hours["demand_GW"] /= 1000
    hours.insert(0, "hour_in_file_utc", hours.index)
    hours.insert(1, "taiwan_time", [BLOCKS[(h + 8) % 24 // 4] for h in hours.index])
    save(hours, "2_model_time_zone.csv")
    return save(pd.DataFrame(steps), "2_peak_step.csv", 1), peaks


# ---- 3 pumped hydro ----------------------------------------------------------------------------

def pumped_hydro(units, archived):
    rows, day = [], {}
    whole = fuel(units, "抽蓄發電")
    sets = [("May to July 2026", whole), ("Takuan II #1-#2, May to July 2026", whole[["大觀二#1", "大觀二#2"]])]
    for label, table in archived:           # cut-off copies: only units with a complete series
        table = fuel(table, "抽蓄發電")
        sets.append((f"Takuan II #1-#2, {label}", table[["大觀二#1", "大觀二#2"]].dropna()))
    for label, x in sets:
        total = x.sum(axis=1) / 1000
        hourly = total.groupby(total.index.hour).mean()
        day[label] = hourly
        rows.append({"units": label, "days": total.index.normalize().nunique(), "GWh": total.sum() / 6,
                     "mean_GW": total.mean(), "highest_GW": total.max(), "generating_pct_of_time": (total > 0.005).mean() * 100,
                     "highest_hour": int(hourly.idxmax()), "GWh_17_to_22h_pct": total[total.index.hour.isin(range(17, 22))].sum() / total.sum() * 100})
    save(pd.DataFrame(rows), "3_pumped_hydro.csv")
    hours = pd.DataFrame(day).rename_axis("hour").reset_index()
    save(hours, "3_pumped_hydro_by_hour.csv", 4)
    return hours


# ---- 4 flow from the centre to the north -------------------------------------------------------

NORTH, SOUTH = ("TW0 1", "TW0 4"), ("TW0 2", "TW0 3")


def flows(files, case):
    parts = {"2026-05 to 2026-07": [], "earlier months": []}
    for r in files[files.dataset == "37326"].itertuples():
        table = ten_minutes(r.file)
        parts["2026-05 to 2026-07" if r.copy_from == "publisher" else "earlier months"].append(table)
    parts = {k: pd.concat(v).sort_index() for k, v in parts.items()}
    every = pd.concat(parts.values()).sort_index()
    assert every.index.is_unique, "two copies cover the same time: compare their values first"
    rows, day = [], {}
    for name, col in (("centre to north", "System|中送北潮流"), ("south to centre", "System|南送中潮流")):
        sets = {**parts, **({f"month {p}": x for p, x in every.groupby(every.index.to_period("M"))} if "north" in name else {})}
        for label, x in sets.items():
            f = x[col].dropna()
            four = f.resample("4h").mean().dropna()
            rows.append({"flow": name, "period": label, "days": f.index.normalize().nunique(), "mean_MW": f.mean(), "median_MW": f.median(),
                         "p5_MW": f.quantile(0.05), "p95_MW": f.quantile(0.95), "lowest_MW": f.min(), "highest_MW": f.max(),
                         "mean_size_MW": f.abs().mean(), "largest_4h_mean_MW": four.abs().max(), "time_northward_pct": (f > 0).mean() * 100})
            if "north" in name and label in parts:
                day[label] = f.groupby(f.index.hour).mean()
    # model: only yearly values per region and the use of each line are published. The generation of a
    # region contains load shedding and leaves out reservoir hydro (0.7 TWh in total).
    bus = {b["name"]: b for b in case["results"]["buses"]}
    line = {frozenset((x["bus0"], x["bus1"])): x for x in case["results"]["lines"]}[frozenset(("TW0 4", "TW0 5"))]
    net = lambda names: sum(bus[b]["demand_TWh"] - bus[b]["generation_TWh"] for b in names) * 1e6 / 8760  # noqa: E731
    rows.append({"flow": "centre to north", "period": "model year (2013 weather)", "days": 365, "mean_MW": net(NORTH),
                 "mean_size_MW": line["loading_mean"] * line["s_nom_MVA"], "largest_4h_mean_MW": line["loading_max"] * line["s_nom_MVA"]})
    rows.append({"flow": "south to centre", "period": "model year (2013 weather)", "days": 365, "mean_MW": -net(SOUTH)})
    save(pd.DataFrame(rows), "4_flows.csv", 0)
    hours = pd.DataFrame(day).rename_axis("hour").reset_index()
    save(hours, "4_flow_by_hour.csv", 0)
    return hours, net(NORTH)


# ---- 5 demand per region -----------------------------------------------------------------------

COUNTY = {"新北市": "TPQ", "台北市": "TPE", "桃園市": "TAO", "台中市": "TXG", "台南市": "TNN", "高雄市": "KHH", "宜蘭縣": "ILA",
          "新竹縣": "HSZ", "苗栗縣": "MIA", "彰化縣": "CHA", "南投縣": "NAN", "雲林縣": "YUN", "嘉義縣": "CYQ", "屏東縣": "PIF",
          "台東縣": "TTT", "花蓮縣": "HUA", "基隆市": "KEE", "新竹市": "HSQ", "嘉義市": "CYI", "澎湖縣": "PEN", "金門縣": "KIN", "連江縣": "LIE"}
ISLANDS = {"PEN", "KIN", "LIE"}             # not in the model
# first and last postal code of each county
POSTAL = [(100, 116, "TPE"), (200, 206, "KEE"), (207, 208, "TPQ"), (209, 212, "LIE"), (220, 253, "TPQ"), (260, 290, "ILA"),
          (300, 300, "HSQ"), (302, 315, "HSZ"), (320, 338, "TAO"), (350, 369, "MIA"), (400, 439, "TXG"), (500, 530, "CHA"),
          (540, 558, "NAN"), (600, 600, "CYI"), (602, 625, "CYQ"), (630, 655, "YUN"), (700, 745, "TNN"), (800, 852, "KHH"),
          (880, 885, "PEN"), (890, 896, "KIN"), (900, 947, "PIF"), (950, 966, "TTT"), (970, 983, "HUA")]
# districts that the place list has under another name; None: the middle of the city
OTHER_NAME = {"703": "中西區", "300": None, "600": None, "290": "頭城", "817": "旗津區", "819": "旗津區"}


def county_totals():
    """kWh per county. Dataset 29935 leaves out most government use, so its sum is too low. Dataset
    38959 gives each group's share of all sales: homes in kWh / share of homes is the full total, and
    industry in kWh / share of industry must give the same."""
    kwh = read_csv(f"29935/{NEW}/001.csv", thousands=",")
    kwh["year"] = kwh.年月 // 100 + 1911
    kwh = kwh.pivot_table(index=["year", "縣市"], columns="用電性質", values="售電量(度)", aggfunc="sum") / 1e9
    share = read_csv(f"38959/{NEW}/001.csv").rename(columns={"年度": "year"})
    share = share.pivot(index=["year", "縣市"], columns="用電性質", values="用電比例") / 100
    t = pd.DataFrame({"homes": kwh.住宅, "services": kwh.服務業, "farming": kwh.農林漁牧, "industry": kwh.工業, "sum_29935": kwh.sum(axis=1),
                      "total_from_homes": kwh.住宅 / share.住宅, "total_from_industry": kwh.工業 / share.工業,
                      "formula_in_task": (kwh.住宅 + kwh.服務業) / (1 - share.工業)}).dropna()
    years = t.groupby("year").sum().reset_index()
    save(years, "5_county_method_by_year.csv", 2)
    return t.loc[2025]


def in_ring(x, y, ring):
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def km_to_ring(x, y, ring):
    """Distance to the border in km (flat map around the point, fine for a few km)."""
    kx, ky, best = 101.4, 110.8, 1e9        # km per degree at 24 degrees north
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        ax, ay, bx, by = (x1 - x) * kx, (y1 - y) * ky, (x2 - x) * kx, (y2 - y) * ky
        dx, dy = bx - ax, by - ay
        s = 0 if dx == dy == 0 else min(1, max(0, -(ax * dx + ay * dy) / (dx * dx + dy * dy)))
        best = min(best, ((ax + s * dx) ** 2 + (ay + s * dy) ** 2) ** 0.5)
    return best


def region_demand(case):
    counties = county_totals()
    town = read_csv(f"14135/{NEW}/dist_kwh_114.csv", dtype=str)
    town = town[town.項目.str.startswith("26")]                                     # total of all tariffs
    town = town.assign(TWh=pd.to_numeric(town["售電度數(度)"].str.replace(",", "")) / 1e9)
    town = town.groupby("郵遞區號").agg(name=("行政區", "first"), TWh=("TWh", "sum")).reset_index()
    town["county"] = [next(c for a, b, c in POSTAL if a <= int(z) <= b) for z in town.郵遞區號]

    with zipfile.ZipFile(RAW / f"geonames_tw/{NEW}/TW.zip") as z:
        places = pd.read_csv(io.BytesIO(z.read("TW.txt")), sep="\t", header=None, dtype=str, keep_default_na=False, quoting=3)
    places = places[places[7].isin(["ADM2", "ADM3"])]
    names = [set(re.sub("臺", "台", a).split(",")) for a in places[3]]
    regions = json.loads((ROOT / "docs/data/model_data.json").read_text(encoding="utf-8"))["network"]["regions"]
    rings = {}
    for r in regions:
        shape = r["onshore"]
        rings[r["id"]] = [p[0] for p in ([shape["coordinates"]] if shape["type"] == "Polygon" else shape["coordinates"])]

    def locate(row):
        name = OTHER_NAME.get(row.郵遞區號, row["name"])
        want = {name + s for s in ("", "區", "鄉", "鎮", "市")} if name else {n for n, c in COUNTY.items() if c == row.county}
        want = {w.replace("臺", "台") for w in want}
        level = "ADM3" if name else "ADM2"
        hit = [(float(lat), float(lon)) for n, lat, lon, kind, code in zip(names, places[4], places[5], places[7], places[11])
               if kind == level and code == row.county and n & want]
        if len(hit) != 1:
            sys.exit(f"{row.郵遞區號} {row['name']}: {len(hit)} places found")
        return hit[0]

    town = town[~town.county.isin(ISLANDS)].copy()
    town["lat"], town["lon"] = zip(*(locate(r) for _, r in town.iterrows()))
    away = pd.DataFrame({k: [0 if any(in_ring(x, y, r) for r in v) else min(km_to_ring(x, y, r) for r in v)
                             for x, y in zip(town.lon, town.lat)] for k, v in rings.items()}, index=town.index)
    border = pd.DataFrame({k: [min(km_to_ring(x, y, r) for r in v) for x, y in zip(town.lon, town.lat)] for k, v in rings.items()}, index=town.index)
    town["region"] = away.idxmin(axis=1)    # inside the region, or next to it at the coast

    total, rows = town.TWh.sum(), []
    bus = {b["name"]: b["demand_TWh"] for b in case["results"]["buses"]}
    for r in regions:
        k = r["id"]
        inner = town[(town.region == k) & ~((border[k] <= 5) & (border.drop(columns=k).min(axis=1) <= 5))]
        outer = town[(town.region == k) | (away[k] <= 5)]
        rows.append({"region": k, "name": r["label"]["en"], "name_zh": r["label"]["zh"], "real_TWh": town[town.region == k].TWh.sum(),
                     "real_pct": town[town.region == k].TWh.sum() / total * 100, "low_pct": inner.TWh.sum() / total * 100,
                     "high_pct": outer.TWh.sum() / total * 100, "model_TWh": bus[k], "model_pct": bus[k] / sum(bus.values()) * 100})
    t = save(pd.DataFrame(rows), "5_region_demand.csv", 1)

    split = town.pivot_table(index="county", columns="region", values="TWh", aggfunc="sum", fill_value=0)
    counties = counties.reset_index()
    counties["code"] = counties.縣市.map(COUNTY)
    counties = counties.merge(split.assign(sum_townships=split.sum(axis=1)), left_on="code", right_index=True, how="left")
    save(counties.sort_values("total_from_homes", ascending=False), "5_county_demand_2025.csv")
    save(town[["郵遞區號", "name", "county", "TWh", "lat", "lon", "region"]].rename(columns={"郵遞區號": "postal_code"}), "5_townships_2025.csv", 4)
    return t


# ---- charts: plain SVG, one per comparison and language ----------------------------------------
# The same functions draw the files in data/model_vs_reality/ and the charts of docs/data-gaps.html.
# With web="wide" or web="narrow" (phones) a function returns the Chart instead of writing a file:
# the page shows its title, legend and sources as text around the plot (viewer/gap_page.py).

INK, SOFT, GRID, AXIS = "#191919", "#666666", "#e4e4e4", "#b8b8b8"
REAL, MODEL, AQUA, YELLOW, PINK = "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"
ON_BLUE, ON_FILL = "#ffffff", "#000000"     # text on a bar: in the files, on the website (both modes)
FONT = "system-ui, -apple-system, 'Segoe UI', 'Noto Sans TC', 'Microsoft JhengHei', sans-serif"
NARROW = 330                                # width of the drawings for phones


class Chart:
    def __init__(self, title, sub, height, source, width=720, web=None):
        self.w, self.h, self.items, self.web = NARROW if web == "narrow" else width, height, [], web
        self.title, self.sub, self.source, self.entries = title, sub, source, []
        if not web:
            self.text(24, 30, title, size=17, weight=600)
            self.text(24, 51, sub, color=SOFT)
            for i, part in enumerate(source):
                self.text(24, height - 14 - 16 * (len(source) - 1 - i), part, color=SOFT, size=11)

    def text(self, x, y, s, color=INK, size=13, anchor="start", weight=400):
        s = str(s).replace("&", "&amp;").replace("<", "&lt;")
        self.items.append(f'<text x="{x:.1f}" y="{y:.1f}" fill="{color}" font-size="{size}" text-anchor="{anchor}" font-weight="{weight}">{s}</text>')

    def line(self, x1, y1, x2, y2, color=GRID, width=1, dash=""):
        dash = f' stroke-dasharray="{dash}"' if dash else ""
        self.items.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" stroke-width="{width}"{dash}/>')

    def path(self, points, color):
        d = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}" for i, (x, y) in enumerate(points))
        self.items.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>')

    def bar(self, x, y, w, h, color, end=None):
        """A bar; `end` ("right" or "top") rounds the end that carries the value."""
        r = min(4, w / 2, h / 2)
        if end == "right":
            d = f"M{x:.1f},{y:.1f}h{w - r:.1f}a{r},{r} 0 0 1 {r},{r}v{h - 2 * r:.1f}a{r},{r} 0 0 1 -{r},{r}h{-(w - r):.1f}z"
        elif end == "top":
            d = f"M{x:.1f},{y + h:.1f}v{-(h - r):.1f}a{r},{r} 0 0 1 {r},-{r}h{w - 2 * r:.1f}a{r},{r} 0 0 1 {r},{r}v{h - r:.1f}z"
        else:
            d = f"M{x:.1f},{y:.1f}h{w:.1f}v{h:.1f}h{-w:.1f}z"
        self.items.append(f'<path d="{d}" fill="{color}"/>')

    def hover(self, x, y, w, h, s):
        """On the website: an invisible area, larger than the mark, with a tooltip."""
        if self.web:
            s = s.replace("&", "&amp;").replace("<", "&lt;")
            self.items.append(f'<rect class="hit" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}"><title>{s}</title></rect>')

    def legend(self, x, y, entries):
        self.entries = entries
        for label, color in [] if self.web else entries:
            self.items.append(f'<rect x="{x:.1f}" y="{y - 10:.1f}" width="12" height="12" rx="3" fill="{color}"/>')
            self.text(x + 18, y, label, color=SOFT, size=12)
            x += 18 + 20 + sum(12 if ord(c) > 0x2E80 else 6.5 for c in label)

    def done(self, name, top, bottom):
        """Write the file; for the website return the chart, cut to the plot between two heights."""
        if self.web:
            self.view = f"0 {top} {self.w} {bottom - top}"
            return self
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" role="img" '
                f'aria-label="{self.title}" font-family="{FONT}">')
        body = "\n".join([head, f'<rect width="{self.w}" height="{self.h}" fill="#ffffff"/>', *self.items, "</svg>"])
        (OUT / name).write_text(body + "\n", encoding="utf-8", newline="\n")


def chart_plants(use, lang, web=None):
    zh, small = lang == "zh", web == "narrow"
    pick = lambda **k: use[(use[list(k)] == pd.Series(k)).all(axis=1)].iloc[0]  # noqa: E731
    bars = [("模型：全年" if zh else "Model: whole year", pick(type="coal", plants="model base case"), True),
            ("2025 年，每日尖峰" if zh else "2025, at the daily peak", pick(type="coal", period="2025", plants="all coal plants of the model"), False),
            ("2026 年 5–7 月，每日尖峰" if zh else "May–July 2026, at the daily peak",
             pick(type="coal", period="2026-05 to 2026-07", plants="all coal plants of the model"), False)]
    c = Chart("模型中燃煤電廠全年滿載，實際上沒有" if zh else "Coal runs at full power all year in the model, but not in reality",
              "燃煤電廠裝置容量的使用情形（%）" if zh else "Use of the coal plants' capacity, %", 330,
              ["資料：台電開放資料 19995、33581、35393（政府資料開放授權 v1）；基準情境 Test 2。每日尖峰的出力高於全日平均。"] if zh else
              ["Data: Taipower open data 19995, 33581, 35393 (Government Open Data License v1); base case Test 2.", "Output at the daily peak is higher than the average over the day."], web=web)
    labels = (["發電", "未達滿載", "停機，未列入大修", "停機，大修中"] if zh else ["Output", "Running below full power", "Off, no overhaul listed", "Off, overhaul"])
    c.legend(24, 82, [(labels[0], REAL), *zip(labels[1:], (AQUA, YELLOW, PINK))])
    if web:
        c.entries.insert(1, ("發電，模型" if zh else "Output, model", MODEL))
    x0, scale, pitch = (1, 2.95, 62) if small else (230, 4.5, 52)
    for i, (label, row, model) in enumerate(bars):
        y = 112 + i * pitch
        if small:
            c.text(x0, y - 7, label)
        else:
            c.text(x0 - 12, y + 19, label, anchor="end")
        x = x0
        for part, name, color in zip(SPLIT, labels, (MODEL if model else REAL, AQUA, YELLOW, PINK)):
            v = row[f"{part}_pct"]
            if v > 0.05:
                c.bar(x, y, max(v * scale - 2, 1), 28, color)
                wide = v >= 5
                ink = (ON_FILL if web else ON_BLUE if color == REAL else INK) if wide else INK
                if small and wide:
                    c.text(x + (v * scale - 2) / 2, y + 19, f"{v:.0f}%", color=ink, size=12, anchor="middle", weight=600)
                else:
                    c.text(x + 7 if wide else x + v * scale + 3, y + 19, f"{v:.0f}%", color=ink, weight=600)
                c.hover(x, y - 4, max(v * scale, 14), 36, f"{label}: {name} {v:.1f}%")
                x += v * scale
    c.line(x0, 104, x0, 252 if not small else 268, AXIS)
    return c.done(f"chart_1_coal_{lang}.svg", 90 if small else 100, 270 if small else 256)


def chart_peak(steps, lang, web=None):
    zh, small = lang == "zh", web == "narrow"
    n = steps[steps.source == "reality"].groupby("day").clear_days.first()
    c = Chart("實際上週日的尖峰在晚上，模型則在下午" if zh else "Real Sundays peak in the evening; in the model they peak in the afternoon",
              "每日尖峰落在各時段的日數比例（%），5–7 月，台灣時間" if zh else "Share of days with the daily peak in each 4-hour step, %, May to July, Taiwan time", 350,
              [f"實際：2026 年，由台電開放資料 19995 與 37331 推算（政府資料開放授權 v1）；可判定的日數：平日 {n['weekday']}、週六 {n['Saturday']}、週日 {n['Sunday']}。",
               "模型：基準情境 Test 2，2013 年。"] if zh else
              ["Reality: 2026, derived from Taipower open data 19995 and 37331 (Government Open Data License v1); days with a clear result:",
               f"{n['weekday']} weekdays, {n['Saturday']} Saturdays, {n['Sunday']} Sundays. Model: base case Test 2, 2013."], web=web)
    c.legend(24, 82, [("實際" if zh else "Reality", REAL), ("模型" if zh else "Model", MODEL)])
    for j, (day, label) in enumerate((("weekday", "平日" if zh else "Weekdays"), ("Saturday", "週六" if zh else "Saturdays"), ("Sunday", "週日" if zh else "Sundays"))):
        # side by side; one below the other on phones
        x0, base, tall, pitch, width = (32, 222 + j * 168, 0.95, 73, 26) if small else (52 + j * 222, 270, 1.4, 51, 17)
        c.text(x0, base - 100 * tall - 18, label, weight=600)
        for v in (0, 50, 100):
            c.line(x0, base - v * tall, x0 + 4 * pitch, base - v * tall, AXIS if v == 0 else GRID)
            if j == 0 or small:
                c.text(x0 - 8, base - v * tall + 4, v, color=SOFT, size=11, anchor="end")
        for i, step in enumerate(BLOCKS[2:]):
            for k, (who, color) in enumerate((("reality", REAL), ("model", MODEL))):
                v = steps[(steps.source == who) & (steps.day == day) & (steps.step == step)].share_pct.iloc[0]
                x = x0 + (pitch - 2 * width - 3) / 2 + i * pitch + k * (width + 2)
                if v > 0:
                    c.bar(x, base - v * tall, width, v * tall, color, "top")
                    c.text(x + width / 2, base - v * tall - 5, f"{v:.0f}", size=11, anchor="middle")
                c.hover(x, base - 100 * tall, width + 1, 100 * tall, f"{label}, {step}: {c.entries[k][0]} {v:.0f}%")
            c.text(x0 + pitch // 2 + i * pitch, base + 17, step, color=SOFT, size=11, anchor="middle")
    return c.done(f"chart_2_peak_time_{lang}.svg", 94, 582 if small else 294)


def hour_axis(c, x0, step, y):
    for h in range(0, 25, 4):
        c.text(x0 + h * step, y, f"{h:02d}:00", color=SOFT, size=11, anchor="middle")


def chart_pumped(hours, lang, web=None):
    zh, small = lang == "zh", web == "narrow"
    v = hours["May to July 2026"]
    c = Chart("抽蓄水力實際上主要在傍晚發電，模型中從未運轉" if zh else "Real pumped hydro runs mostly in the evening; the model never uses it",
              "抽蓄水力平均發電（GW），2026 年 5–7 月，台灣時間" if zh else "Average output of pumped hydro, GW, May to July 2026, Taiwan time", 340,
              ["資料：台電開放資料 37331（政府資料開放授權 v1）；基準情境 Test 2。資料不含抽水用電，也沒有電池。"] if zh else
              ["Data: Taipower open data 37331 (Government Open Data License v1); base case Test 2.", "The file has no pumping and no batteries."], web=web)
    x0, base, tall, step, gap = (32, 270, 150, 11.7, 1.5) if small else (52, 270, 160, 26.5, 3)
    for g in (0, 0.5, 1.0):
        c.line(x0, base - g * tall, x0 + 24 * step, base - g * tall, AXIS if g == 0 else GRID)
        c.text(x0 - 8, base - g * tall + 4, f"{g:.1f}", color=SOFT, size=11, anchor="end")
    for h, y in enumerate(v):
        if y * tall >= 0.5:
            c.bar(x0 + h * step + gap, base - y * tall, step - 2 * gap, y * tall, REAL, "top")
        c.hover(x0 + h * step, base - 1.1 * tall, step, 1.1 * tall, f"{h:02d}:00–{h + 1:02d}:00: {y:.2f} GW")
    top = int(v.idxmax())
    c.text(x0 + (top + 0.5) * step, base - v.max() * tall - 6, f"{v.max():.2f}", size=12, anchor="middle", weight=600)
    c.line(x0, base, x0 + 24 * step, base, MODEL, 2)
    c.legend(24, 82, [("實際" if zh else "Reality", REAL), ("模型：全年為 0" if zh else "Model: 0 all year", MODEL)])
    hour_axis(c, x0, step, base + 18)
    return c.done(f"chart_3_pumped_hydro_{lang}.svg", 96, 295)


def chart_flow(hours, model, lang, web=None):
    zh, small = lang == "zh", web == "narrow"
    c = Chart("實際上電力白天往北、夜間往南" if zh else "Real power flows north by day and south by night",
              "中部送往北部的平均潮流（GW），台灣時間；負值為由北往中" if zh else "Average flow from the centre to the north, GW, Taiwan time; below zero: from north to centre", 380,
              ["資料：台電開放資料 37326（政府資料開放授權 v1），2024 年 5 月至 2026 年 4 月共 18 個月取自 Internet Archive 副本；基準情境 Test 2。",
               "模型的北部含新竹全區；台電以新竹縣鳳山溪為界。"] if zh else
              ["Data: Taipower open data 37326 (Government Open Data License v1); 18 earlier months (May 2024 to April 2026) from Internet Archive copies.",
               "Model: base case Test 2, average over the year. Its north contains all of Hsinchu; Taipower's ends at the Fengshan river."], web=web)
    x0, zero, tall, step = (32, 175, 46, 11.7) if small else (52, 175, 46, 22.5)
    for g in (-2, -1, 0, 1):
        c.line(x0, zero - g * tall, x0 + 24 * step, zero - g * tall, AXIS if g == 0 else GRID)
        c.text(x0 - 8, zero - g * tall + 4, f"{g}", color=SOFT, size=11, anchor="end")
    y = zero - model / 1000 * tall
    c.line(x0, y, x0 + 24 * step, y, SOFT, 1.5, "6 4")
    label = (f"模型平均 {model / 1000:.1f}" if zh else f"Model, {model / 1000:.1f}").replace("-", "−")
    if small:                               # under the line, in the free space at midday
        c.text(x0 + 13 * step, y + 16, label, color=SOFT, size=12, anchor="middle")
    else:
        c.text(x0 + 24 * step + 8, y + 4, label, color=SOFT, size=12)
    names = {"2026-05 to 2026-07": ("2026 年 5–7 月" if zh else "May–July 2026", REAL), "earlier months": ("之前 18 個月" if zh else "18 earlier months", AQUA)}
    for k, (_, color) in names.items():
        c.path([(x0 + (h + 0.5) * step, zero - y / 1000 * tall) for h, y in enumerate(hours[k])], color)
    for h in range(24):
        values = "; ".join(f"{name} {hours[k][h] / 1000:.1f} GW" for k, (name, _) in names.items())
        c.hover(x0 + h * step, zero - 1.5 * tall, step, 4.1 * tall, f"{h:02d}:00–{h + 1:02d}:00: {values}".replace("-", "−"))
    c.legend(24, 82, list(names.values()))
    hour_axis(c, x0, step, 300)
    return c.done(f"chart_4_flow_{lang}.svg", 104, 306)


def chart_regions(t, lang, web=None):
    zh, small = lang == "zh", web == "narrow"
    c = Chart("模型把過多用電放在台北" if zh else "The model puts too much demand in Taipei",
              "各模型區域占全年用電比例（%）" if zh else "Share of yearly demand per model region, %", 400,
              ["資料：台電開放資料 14135（政府資料開放授權 v1），2025 年；鄉鎮座標：GeoNames（CC BY 4.0）；基準情境 Test 2。",
               "細線：區界 5 公里內的鄉鎮改列鄰區時的範圍。不含澎湖、金門、連江。"] if zh else
              ["Data: Taipower open data 14135 (Government Open Data License v1), 2025; coordinates: GeoNames (CC BY 4.0); base case Test 2.",
               "Thin line: range if townships within 5 km of a border belonged to the other side. Without Penghu, Kinmen and Lienchiang."], web=web)
    c.legend(24, 82, [("實際" if zh else "Reality", REAL), ("模型" if zh else "Model", MODEL)])
    x0, scale, pitch, first = (1, 8.3, 62, 120) if small else (190, 12.5, 42, 102)
    for i, r in enumerate(t.sort_values("model_pct", ascending=False).itertuples()):
        y, name = first + i * pitch, r.name_zh if zh else r.name
        if small:
            c.text(x0, y - 7, name)
        else:
            c.text(x0 - 12, y + 20, name, anchor="end")
        c.bar(x0, y, r.real_pct * scale, 14, REAL, "right")
        c.line(x0 + r.low_pct * scale, y + 7, x0 + r.high_pct * scale, y + 7, INK, 1)
        c.text(x0 + max(r.real_pct, r.high_pct) * scale + 8, y + 11, f"{r.real_pct:.1f}", size=12)
        c.bar(x0, y + 16, r.model_pct * scale, 14, MODEL, "right")
        c.text(x0 + r.model_pct * scale + 8, y + 27, f"{r.model_pct:.1f}", size=12)
        c.hover(x0, y - 2, 36 * scale, 17, f"{name}: {c.entries[0][0]} {r.real_pct:.1f}% ({r.low_pct:.1f}–{r.high_pct:.1f})")
        c.hover(x0, y + 15, 36 * scale, 17, f"{name}: {c.entries[1][0]} {r.model_pct:.1f}%")
    end = first + 6 * pitch
    c.line(x0, 96 if not small else first - 2, x0, 350 if not small else end - 26, AXIS)
    return c.done(f"chart_5_regions_{lang}.svg", 94, end - 22 if small else 354)


def main():
    files = check_raw_files()
    case = json.loads(CASE.read_text(encoding="utf-8"))
    units = ten_minutes(f"37331/{NEW}/001.json")
    assert (str(units.index[0].date()), str(units.index[-1].date())) == MONTHS
    daily = daily_file(f"19995/{NEW}/001.csv", 0.1)                         # see note in raw_files.csv
    old_daily = daily_file("19995/archive/20240703105510.csv", 0.01)
    yearly = pd.read_csv(ROOT / "data/official/taipower_peak_load_by_year.csv", encoding="utf-8-sig")
    official = float(yearly[yearly.iloc[:, 0] == 2025].iloc[0, 1]) / 1000
    assert abs(daily.loc["2025"].peak_GW.max() / official - 1) < 0.01, "unit of the peak column has changed"

    use, _ = coal_and_gas(units, daily, old_daily, case)
    steps, _ = demand(units, daily, case)
    pumped = pumped_hydro(units, [("September to November 2025", ten_minutes("37331/archive/20260312072455.json")),
                                  ("January to March 2026", ten_minutes("37331/archive/20260812022442.json"))])
    hours, model_flow = flows(files, case)
    regions = region_demand(case)
    for lang in ("en", "zh"):
        chart_plants(use, lang)
        chart_peak(steps, lang)
        chart_pumped(pumped, lang)
        chart_flow(hours, model_flow, lang)
        chart_regions(regions, lang)
    print(f"written to {OUT.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
