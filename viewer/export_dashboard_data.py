"""
Export Taiwan run results to compact JSON for the GitHub Pages dashboard.

Reads every solved network under ``results/<run>/networks/*.nc`` and writes

- ``docs/data/index.json``: one summary record per case, with sanity warnings
- ``docs/data/cases/<run>__<case>.json``: inputs, technology data and results
- ``docs/data/scenarios.json``: weather-year and future-year scenario comparison
- ``docs/data/sandbox/index.json`` and ``docs/data/sandbox/cases/<hash>.json``:
  sandbox scenarios from ``results/sandbox/<hash>/`` (see ``sandbox/``),
  with their spec and deltas against the sandbox base case

Run from anywhere inside the repository:

    python viewer/export_dashboard_data.py

Only aggregated numbers are exported; no local paths end up in the output.
"""

import json
import logging
import re
import warnings
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pypsa

from viewer_helper import MODEL_DIR, ROOT, resolve, resolve_repo  # noqa: F401

# Case the dashboard opens with: the full-year run with standard settings.
FEATURED_CASE = "tw_test2_highs_2013_fullyear_4h_6b_ls__elec_s_6_ec_lv1.0_Co2L-4H"
# Model costs are in EUR (technology-data). The dashboard shows electricity prices in
# NT$/kWh using this rate: Bank of Taiwan spot EUR, midpoint of buy 35.885 / sell 36.485.
CURRENCY = {"eur_twd": 36.185, "date": "2026-09-24 17:01", "basis": "Bank of Taiwan spot rate, buy/sell midpoint",
            "source": "https://rate.bot.com.tw/xrt?Lang=zh-TW"}
RENEWABLE_CARRIERS = ["solar", "onwind", "offwind-ac", "offwind-dc", "ror"]
# Capacity factors above these are not physically plausible for Taiwan.
# pypsa-earth names the load-shedding carrier "load shedding"; PyPSA-Eur uses "load".
SHED_CARRIERS = ["load shedding", "load"]
MAX_PLAUSIBLE_CF = {"solar": 0.30, "onwind": 0.60, "offwind-ac": 0.70, "offwind-dc": 0.70}


def _r(x, nd=3):
    """Round for JSON; map NaN/inf to None."""
    if x is None:
        return None
    x = float(x)
    return round(x, nd) if np.isfinite(x) else None


def _series(s, nd=3):
    return {str(k): _r(v, nd) for k, v in s.items()}


def _list(s, nd=1):
    return [_r(v, nd) for v in s]


def read_benchmark_seconds(repo, run, case):
    path = repo / "benchmarks" / run / "solve_network" / case
    if not path.exists():
        return None
    df = pd.read_csv(path, sep="\t")
    return _r(df["s"].iloc[0], 2) if "s" in df else None


def read_solver_log(repo, run, case):
    """Return (solver_name, solver_seconds, status) parsed from the solver log."""
    path = repo / "logs" / run / "solve_network" / f"{case}_solver.log"
    if not path.exists():
        return None, None, None
    text = path.read_text(errors="ignore")
    if m := re.search(r"HiGHS run time\s*:\s*([\d.]+)", text):
        status = re.search(r"Model status\s*:\s*(\w+)", text)
        return "highs", _r(m.group(1), 2), status.group(1) if status else None
    if m := re.search(r"solved model in \d+ iterations and ([\d.]+) seconds", text):
        status = "Optimal" if "Optimal objective" in text else None
        return "gurobi", _r(m.group(1), 2), status
    return None, None, None


def energy_by_carrier(n, w):
    gen = n.generators_t.p.mul(w, axis=0).sum().groupby(n.generators.carrier).sum()
    su = pd.Series(dtype=float)
    if not n.storage_units_t.p.empty:
        su = (
            n.storage_units_t.p.clip(lower=0)
            .mul(w, axis=0)
            .sum()
            .groupby(n.storage_units.carrier)
            .sum()
        )
    return gen.add(su, fill_value=0.0)


def capacity_by_carrier(n):
    # Load-shedding generators ("load") have a huge nominal capacity; leave them out.
    gen = n.generators[~n.generators.carrier.isin(SHED_CARRIERS)].groupby("carrier").p_nom_opt.sum()
    su = n.storage_units.groupby("carrier").p_nom_opt.sum()
    return gen.add(su, fill_value=0.0)


def national_dispatch(n):
    """Dispatch per snapshot by carrier in MW; storage charging is negative."""
    gen = n.generators_t.p.T.groupby(n.generators.carrier).sum().T
    if not n.storage_units_t.p.empty:
        su = n.storage_units_t.p.T.groupby(n.storage_units.carrier).sum().T
        gen = gen.add(su, fill_value=0.0)
    return gen


def availability_profiles(n):
    """Capacity-weighted national p_max_pu per carrier (input availability)."""
    out = {}
    pmax = n.generators_t.p_max_pu
    for carrier in RENEWABLE_CARRIERS:
        gens = n.generators.index[n.generators.carrier == carrier]
        gens = [g for g in gens if g in pmax.columns]
        if not gens:
            continue
        cap = n.generators.loc[gens, "p_nom_opt"]
        if cap.sum() <= 0:
            continue
        out[carrier] = pmax[gens].mul(cap, axis=1).sum(axis=1) / cap.sum()
    return pd.DataFrame(out, index=n.snapshots)


def renewable_potential(n, avail, energy, hours):
    """
    Per renewable technology: installed and technical potential (GW), the potential
    capacity factor from the weather data (mean availability), the realised capacity
    factor from dispatch, and curtailment (the share of available energy not used).
    """
    out = {}
    for carrier in RENEWABLE_CARRIERS:
        g = n.generators[n.generators.carrier == carrier]
        if g.empty or g.p_nom.sum() <= 0:
            continue
        potential = g.p_nom_max.replace(float("inf"), float("nan")).sum(min_count=1)
        cf_pot = float(avail[carrier].mean()) if carrier in avail else None
        cf_real = float(energy.get(carrier, 0.0)) / (g.p_nom_opt.sum() * hours)
        out[carrier] = {
            "installed_GW": _r(g.p_nom.sum() / 1e3),
            "potential_GW": _r(potential / 1e3) if pd.notna(potential) else None,
            "cf_potential": _r(cf_pot),
            "cf_realised": _r(cf_real),
            "curtailment": _r(max(0.0, 1 - cf_real / cf_pot)) if cf_pot else None,
        }
    return out


def technology_table(n):
    g = n.generators
    rows = []
    for carrier, df in g[~g.carrier.isin(SHED_CARRIERS)].groupby("carrier"):
        cap = df.p_nom_opt
        wmean = lambda col: (df[col] * cap).sum() / cap.sum() if cap.sum() > 0 else df[col].mean()
        rows.append(
            {
                "carrier": carrier,
                "count": int(len(df)),
                "p_nom_GW": _r(df.p_nom.sum() / 1e3),
                "marginal_cost": _r(wmean("marginal_cost"), 2),
                "capital_cost": _r(wmean("capital_cost"), 1),
                "efficiency": _r(wmean("efficiency"), 3),
                "co2_t_per_MWh_fuel": _r(n.carriers.co2_emissions.get(carrier, 0.0), 3),
                "lifetime": _r(df["lifetime"].replace(np.inf, np.nan).mean(), 1)
                if "lifetime" in df
                else None,
                "build_year_mean": _r(df["build_year"].replace(0, np.nan).mean(), 0)
                if "build_year" in df
                else None,
                "extendable": bool(df.p_nom_extendable.any()),
            }
        )
    for carrier, df in n.storage_units.groupby("carrier"):
        rows.append(
            {
                "carrier": carrier,
                "count": int(len(df)),
                "p_nom_GW": _r(df.p_nom.sum() / 1e3),
                "marginal_cost": _r(df.marginal_cost.mean(), 2),
                "capital_cost": _r(df.capital_cost.mean(), 1),
                "efficiency": _r(df.efficiency_dispatch.mean(), 3),
                "co2_t_per_MWh_fuel": _r(n.carriers.co2_emissions.get(carrier, 0.0), 3),
                "lifetime": None,
                "build_year_mean": None,
                "extendable": bool(df.p_nom_extendable.any()),
                "max_hours": _r(df.max_hours.mean(), 1),
            }
        )
    return rows


def sanity_warnings(n, energy, cap, hours, avail):
    """
    Return structured warnings; the dashboard formats them per language.

    ``severity`` is "critical" when the result should not be trusted and
    "warning" when it departs from a fixed current-system setup.
    """
    warn = []
    n.determine_network_topology()
    n_sub = n.buses.sub_network.nunique()
    if n_sub > 1:
        warn.append({"code": "subnetworks", "severity": "critical", "n": int(n_sub)})
    shed = n.generators.index[n.generators.carrier.isin(SHED_CARRIERS)]
    if len(shed):
        shed_e = float(n.generators_t.p[shed].mul(n.snapshot_weightings.generators, axis=0).sum().sum())
        if shed_e > 1:
            warn.append({"code": "load_shedding", "severity": "critical", "gwh": _r(shed_e / 1e3, 1)})
    for carrier, limit in MAX_PLAUSIBLE_CF.items():
        if carrier in energy and cap.get(carrier, 0) > 0:
            cf = energy[carrier] / (cap[carrier] * hours)
            if cf > limit:
                warn.append(
                    {"code": "cf_implausible", "severity": "critical", "carrier": carrier,
                     "cf": _r(cf), "limit": limit}
                )
    if "solar" in avail:
        saturated = float((avail["solar"] > 0.99).mean())
        if saturated > 0.01:
            warn.append({"code": "availability_saturated", "severity": "critical", "share": _r(saturated)})
    if n.generators.p_nom_extendable.any():
        warn.append({"code": "gens_extendable", "severity": "warning"})
    if n.lines.s_nom_extendable.any():
        added = float((n.lines.s_nom_opt - n.lines.s_nom).clip(lower=0).sum())
        warn.append({"code": "lines_extendable", "severity": "warning", "added_gw": _r(added / 1e3, 1)})
    return warn


def describe_warning(w):
    """English one-liner for console output."""
    c = w["code"]
    if c == "subnetworks":
        return f"{w['n']} disconnected subnetworks"
    if c == "load_shedding":
        return f"load shedding used: {w['gwh']} GWh"
    if c == "cf_implausible":
        return f"{w['carrier']} capacity factor {w['cf']:.0%} is implausible (> {w['limit']:.0%})"
    if c == "availability_saturated":
        return f"solar availability is 1.0 in {w['share']:.0%} of snapshots (weather data gap?)"
    if c == "gens_extendable":
        return "some generators are extendable"
    if c == "lines_extendable":
        return f"lines extendable; {w['added_gw']} GW added"
    return c


def export_case(repo, run, nc_path):
    case = nc_path.stem
    n = pypsa.Network(str(nc_path))
    w = n.snapshot_weightings.generators
    w_obj = n.snapshot_weightings.objective
    hours = float(w.sum())
    step_h = pd.Series(n.snapshots).diff().median() / pd.Timedelta("1h") if len(n.snapshots) > 1 else 1

    energy = energy_by_carrier(n, w)
    energy = energy[energy.abs() > 1e-3]
    cap = capacity_by_carrier(n)
    load_t = n.loads_t.p_set.sum(axis=1)
    demand = float((load_t * w).sum())
    avail = availability_profiles(n)

    cf = {c: energy[c] / (cap[c] * hours) for c in energy.index if cap.get(c, 0) > 0}
    opex = (
        (n.generators_t.p.mul(w_obj, axis=0) * n.generators.marginal_cost)
        .sum()
        .groupby(n.generators.carrier)
        .sum()
    )
    fuel = n.generators_t.p.mul(w, axis=0).sum() / n.generators.efficiency
    co2 = (fuel * n.generators.carrier.map(n.carriers.co2_emissions).fillna(0)).groupby(
        n.generators.carrier
    ).sum()

    # Prices
    price = n.buses_t.marginal_price
    bus_load = n.loads_t.p_set.T.groupby(n.loads.bus).sum().T.reindex(columns=price.columns, fill_value=0)
    nat_price = (price * bus_load).sum(axis=1) / bus_load.sum(axis=1).replace(0, np.nan)

    # Lines
    lines = []
    for name, l in n.lines.iterrows():
        flow = n.lines_t.p0[name].abs() if name in n.lines_t.p0 else pd.Series(0.0, index=n.snapshots)
        s = l.s_nom_opt if l.s_nom_opt > 0 else l.s_nom
        lines.append(
            {
                "name": str(name),
                "bus0": l.bus0,
                "bus1": l.bus1,
                "s_nom_MVA": _r(l.s_nom, 0),
                "s_nom_opt_MVA": _r(l.s_nom_opt, 0),
                "length_km": _r(l.length, 1),
                "v_nom_kV": _r(n.buses.v_nom.get(l.bus0), 0),
                "loading_mean": _r(flow.mean() / s if s else None),
                "loading_max": _r(flow.max() / s if s else None),
            }
        )

    buses = []
    gen_by_bus = n.generators_t.p.mul(w, axis=0).sum().groupby(n.generators.bus).sum()
    for name, b in n.buses.iterrows():
        bl = bus_load[name] if name in bus_load else pd.Series(0.0, index=n.snapshots)
        buses.append(
            {
                "name": str(name),
                "x": _r(b.x, 4),
                "y": _r(b.y, 4),
                "demand_TWh": _r((bl * w).sum() / 1e6),
                "peak_GW": _r(bl.max() / 1e3),
                "generation_TWh": _r(gen_by_bus.get(name, 0.0) / 1e6),
                "price_mean": _r(price[name].mean(), 2) if name in price else None,
            }
        )

    dispatch = national_dispatch(n)
    solver, solver_s, solver_status = read_solver_log(repo, run, case)
    ll = re.search(r"_l([cv](?:opt|[\d.]+))_", case)
    summary = {
        "id": f"{run}__{case}",
        "run": run,
        "case": case,
        "transmission": ll.group(1) if ll else None,
        "solver": solver,
        "solver_status": solver_status,
        "solve_rule_s": read_benchmark_seconds(repo, run, case),
        "solver_s": solver_s,
        "objective": _r(n.objective, 0),
        "snapshots": int(len(n.snapshots)),
        "start": str(n.snapshots[0]),
        "end": str(n.snapshots[-1]),
        "step_h": _r(step_h, 2),
        "weight_h_per_snapshot": _r(w.mean(), 3),
        "represented_hours": _r(hours, 1),
        "buses": int(len(n.buses)),
        "demand_TWh": _r(demand / 1e6),
        "generation_TWh": _r(energy.drop(SHED_CARRIERS, errors="ignore").sum() / 1e6),
        "co2_Mt": _r(co2.sum() / 1e6),
        "unserved_GWh": _r(energy.reindex(SHED_CARRIERS).fillna(0).sum() / 1e3, 1),
        "unserved_peak_GW": _r(dispatch.reindex(columns=SHED_CARRIERS).fillna(0).sum(axis=1).max() / 1e3, 2),
        "price_mean": _r(nat_price.mean(), 2),
        "warnings": sanity_warnings(n, energy, cap, hours, avail),
    }

    detail = {
        "summary": summary,
        "inputs": {
            "time": [t.strftime("%Y-%m-%d %H:%M") for t in n.snapshots],
            "demand_MW": _list(load_t, 0),
            "availability": {c: _list(avail[c], 3) for c in avail.columns},
            "availability_mean": _series(avail.mean()),
            "renewable_potential": renewable_potential(n, avail, energy, hours),
            "technology": technology_table(n),
        },
        "results": {
            "capacity_GW": _series(cap / 1e3),
            "energy_TWh": _series(energy / 1e6),
            "capacity_factor": _series(pd.Series(cf)),
            "opex_MEUR": _series(opex[opex.abs() > 0] / 1e6, 2),
            "co2_Mt": _series(co2[co2 > 0] / 1e6),
            "dispatch_MW": {c: _list(dispatch[c], 0) for c in dispatch.columns},
            "price_national": _list(nat_price, 2),
            "buses": buses,
            "lines": lines,
        },
    }
    return summary, detail


# PyPSA-Earth default inputs: powerplantmatching fleet with IRENA top-up and the GEGIS
# 2030 demand projection. This archived full-year run used them with demand scale 0.86.
DEFAULT_DATA_RUN = "results/_archive/tw_test2_highs_2013_fullyear_4h_6b_ls_oldfleet_2026-09-24/networks/elec_s_6_ec_lv1.0_Co2L-4H.nc"
DEFAULT_DATA_SCALE = 0.86
MIX_GROUP = {"CCGT": "gas", "OCGT": "gas", "coal": "coal", "lignite": "coal", "nuclear": "nuclear", "oil": "other",
             "solar": "renewables", "onwind": "renewables", "offwind-ac": "renewables", "offwind-dc": "renewables",
             "ror": "renewables", "hydro": "renewables", "PHS": "storage", "battery": "storage"}
CAP_GROUP = {"CCGT": "gas", "OCGT": "gas", "coal": "coal", "lignite": "coal", "nuclear": "nuclear", "oil": "oil",
             "solar": "solar", "onwind": "onwind", "offwind-ac": "offwind", "offwind-dc": "offwind",
             "ror": "hydro", "hydro": "hydro", "PHS": "phs", "battery": "battery"}


def _fleet_and_mix(n):
    w = n.snapshot_weightings.generators
    g = n.generators[~n.generators.carrier.isin(SHED_CARRIERS)]
    cap = pd.concat([g.groupby("carrier").p_nom.sum(), n.storage_units.groupby("carrier").p_nom.sum()])
    e = pd.concat([n.generators_t.p[g.index].mul(w, axis=0).sum().groupby(g.carrier).sum(),
                   n.storage_units_t.p.clip(lower=0).mul(w, axis=0).sum().groupby(n.storage_units.carrier).sum()])
    mix = e.groupby(lambda c: MIX_GROUP.get(c, "other")).sum()
    load = n.loads_t.p_set.sum(axis=1)
    phs = n.storage_units[n.storage_units.carrier == "PHS"]
    return {
        "capacity_GW": _series(cap.groupby(lambda c: CAP_GROUP.get(c, "other")).sum() / 1e3, 2),
        "mix_share": _series(mix / mix.sum(), 4),
        "demand_TWh": float((load * w).sum() / 1e6),
        "peak_GW": float(load.max() / 1e3),
        "phs_hours": _r(phs.max_hours.mean(), 1) if len(phs) else None,
    }


def build_actual_mix():
    """Reported generation mix (data/official/taiwan_electricity_statistics.csv); needs no model run."""
    stats = pd.read_csv(ROOT / "data/official/taiwan_electricity_statistics.csv")
    actual = []
    for (scope, year), grp in stats[stats.statistic.str.startswith("share_")].groupby(["scope", "year"], sort=False):
        shares = {r.statistic.replace("share_", "").replace("pumped_storage", "storage"): r.value / 100
                  for _, r in grp.iterrows()}
        shares["other"] = max(0.0, 1 - sum(shares.values()))
        actual.append({"label": f"{scope} {year}", "scope": scope, "year": int(year),
                       "mix_share": {k: _r(v, 4) for k, v in shares.items()},
                       "source": grp.source_name.iloc[0], "evidence": grp.evidence.iloc[0]})
    return actual


def build_comparison(repo, featured_path):
    """PyPSA-Earth default inputs vs Taiwan official inputs vs reported statistics."""
    default_path = repo / DEFAULT_DATA_RUN
    if not default_path.exists() or not featured_path.exists():
        return None
    default = _fleet_and_mix(pypsa.Network(str(default_path)))
    taiwan = _fleet_and_mix(pypsa.Network(str(featured_path)))
    stats = pd.read_csv(ROOT / "data/official/taiwan_electricity_statistics.csv")
    peak = pd.read_csv(ROOT / "data/official/taipower_peak_load_by_year.csv", encoding="utf-8-sig")
    peak_2024 = int(peak.loc[peak["年度"] == 2024, "尖峰負載(MW)"].iloc[0])
    total_2024 = stats.query("statistic == 'generation_total' and year == 2024")
    return {
        "default": {**default, "demand_TWh": _r(default["demand_TWh"] / DEFAULT_DATA_SCALE, 1),
                    "peak_GW": _r(default["peak_GW"] / DEFAULT_DATA_SCALE, 1),
                    "note": "powerplantmatching fleet + IRENA 2023 top-up; GEGIS 2030 demand (unscaled); mix from a run with demand x 0.86"},
        "taiwan": {**taiwan, "demand_TWh": _r(taiwan["demand_TWh"], 1), "peak_GW": _r(taiwan["peak_GW"], 1),
                   "note": "Taipower unit list 2026-09-24 (+ new units); demand scaled to Taipower system 2024"},
        "actual_mix": build_actual_mix(),
        "reference": {
            "peak_GW_2024": _r(peak_2024 / 1e3, 2),
            "demand_TWh_2024": {r.scope: r.value for _, r in total_2024.iterrows()},
        },
    }


SETUP_CONFIG = "config/config_tw_test2_highs.yaml"
SCENARIO_DIR = "config/scenarios"
# Renewable carriers for the renewable share of generation (geothermal and biomass
# count as renewable, as in Taiwan's statistics).
RE_SHARE_CARRIERS = ["solar", "onwind", "offwind-ac", "offwind-dc", "ror", "hydro", "geothermal", "biomass"]
# Scenario groups on the dashboard: (label, run). Each run's case is elec_s_6_ec_lv1.0_Co2L-4H.
SCENARIO_CASE = "elec_s_6_ec_lv1.0_Co2L-4H"
SCENARIOS = {
    "weather": [("2011", "tw_weather2011_highs_fullyear_4h_6b_ls"),
                ("2013", "tw_test2_highs_2013_fullyear_4h_6b_ls"),
                ("2018", "tw_weather2018_highs_fullyear_4h_6b_ls")],
    "future": [("today", "tw_test2_highs_2013_fullyear_4h_6b_ls"),
               ("2030", "tw_future2030_highs_w2013_4h_6b_ls"),
               ("2034", "tw_future2034_highs_w2013_4h_6b_ls")],
}


def _deep_update(base, extra):
    for k, v in extra.items():
        base[k] = _deep_update(base.get(k, {}), v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return base


def _yaml(repo, rel):
    import yaml

    return yaml.safe_load(resolve(rel).read_text(encoding="utf-8"))


_GEGIS = {}


def gegis_total_twh(repo, prediction_year, weather_year):
    key = (prediction_year, weather_year)
    if key not in _GEGIS:
        f = repo / "data" / "ssp2-2.6" / str(prediction_year) / f"era5_{weather_year}" / "Asia.csv"
        d = pd.read_csv(f, sep=";")
        _GEGIS[key] = float(d.loc[d.region_code == "TW", "Electricity demand"].sum() / 1e6) if f.exists() else None
    return _GEGIS[key]


def setup_from_config(repo, cfg, label):
    units = sorted((ROOT / "data/official").glob("taipower_units_*.json"))
    fleet_date = json.loads(units[-1].read_bytes().decode("utf-8-sig"))["DateTime"][:10] if units else None
    lo, el, sc = cfg["load_options"], cfg["electricity"], cfg["scenario"]
    # shown as a path in this repository (configs give it relative to the model checkout)
    fleet_file = el.get("custom_powerplants_file", "data/fleet/custom_powerplants.csv").replace("../taiwan-energy-model/", "")
    planned = re.search(r"_tw(\d{4})\.csv$", fleet_file)
    gegis = gegis_total_twh(repo, lo.get("prediction_year"), lo.get("weather_year"))
    return {
        "config": label,
        "weather_year": str(cfg["snapshots"]["start"])[:4],
        "cutout": cfg["atlite"]["default"],
        "demand_profile_year": lo.get("prediction_year"),
        "demand_profile_weather_year": lo.get("weather_year"),
        "demand_scale": lo.get("scale"),
        "demand_target_TWh": _r(gegis * lo.get("scale", 1), 1) if gegis else None,
        "system_year": int(planned.group(1)) if planned else None,
        "fleet": "official Taipower list" if el.get("custom_powerplants") == "replace" else "powerplantmatching",
        "fleet_file": fleet_file,
        "fleet_date": fleet_date,
        "costs_year": cfg["costs"]["year"],
        "transmission": sc["ll"][0],
        "clusters": sc["clusters"][0],
        "opts": sc["opts"][0],
    }


def run_setups(repo):
    """Setup of every run that has a config in config/ (scenario overlays sit on top of Test 2)."""
    setups = {}
    for f in sorted((ROOT / "config").glob("config_tw_test*.yaml")):
        rel = f.relative_to(ROOT).as_posix()
        cfg = _deep_update(_yaml(repo, "config.default.yaml"), _yaml(repo, rel))
        setups[cfg["run"]["name"]] = setup_from_config(repo, cfg, rel)
    for f in sorted((ROOT / SCENARIO_DIR).glob("*.yaml")):
        rel = f.relative_to(ROOT).as_posix()
        if not (_yaml(repo, rel).get("run") or {}).get("name"):
            continue  # overlays without their own run name (e.g. the solver overlay) describe no run
        cfg = _deep_update(_deep_update(_yaml(repo, "config.default.yaml"), _yaml(repo, SETUP_CONFIG)), _yaml(repo, rel))
        setups[cfg["run"]["name"]] = setup_from_config(repo, cfg, f"{SETUP_CONFIG} + {rel}")
    return setups


def setup_for_run(setups, run):
    if run in setups:
        return setups[run]
    # Diagnostic runs (one-off overlays, see notes/log.md) extend a config's run name.
    base = max((r for r in setups if run.startswith(r)), key=len, default=None)
    if base is None:
        return None
    return {**setups[base], "config": setups[base]["config"] + " + one-off overlay (see notes/log.md)"}


def model_setup(repo):
    """Setup of the Test 2 config (the featured run)."""
    return setup_from_config(repo, _deep_update(_yaml(repo, "config.default.yaml"), _yaml(repo, SETUP_CONFIG)),
                             SETUP_CONFIG)


def build_scenarios(repo, index, details):
    """Weather-year and future-year scenario comparison."""
    by_run = {c["run"]: c for c in index if c["case"] == SCENARIO_CASE}
    out = {}
    for group, members in SCENARIOS.items():
        rows = []
        for label, run in members:
            c = by_run.get(run)
            if c is None:
                rows.append({"label": label, "run": run, "available": False})
                continue
            d = details[c["id"]]
            energy = pd.Series(d["results"]["energy_TWh"])
            gen = energy.drop(SHED_CARRIERS, errors="ignore")
            gen = gen[~gen.index.isin(["PHS", "battery"])]
            rows.append({
                "label": label, "run": run, "id": c["id"], "available": True,
                "demand_TWh": c["demand_TWh"], "peak_GW": _r(max(d["inputs"]["demand_MW"]) / 1e3, 2),
                "unserved_GWh": c["unserved_GWh"], "unserved_peak_GW": c["unserved_peak_GW"],
                "co2_Mt": c["co2_Mt"], "price_mean": c["price_mean"],
                "re_share": _r(gen.reindex(RE_SHARE_CARRIERS).fillna(0).sum() / gen.sum(), 4),
                "energy_TWh": d["results"]["energy_TWh"], "capacity_GW": d["results"]["capacity_GW"],
                "setup": c.get("setup"),
            })
        out[group] = rows
    return out


def export_catalog(repo, out):
    """Key facts and data-source catalogue for the "Taiwan energy data" page."""
    data = ROOT / "data"
    facts = pd.read_csv(data / "taiwan_key_facts.csv", dtype=str).fillna("")
    catalog = pd.read_csv(data / "taiwan_energy_catalog.csv", dtype=str).fillna("")
    checks = sorted((data / "official").glob("link_check_*.csv"))
    status = {}
    checked = None
    if checks:
        lc = pd.read_csv(checks[-1], dtype=str)
        status = dict(zip(lc.link, lc.http_status))
        checked = lc.checked.iloc[0]
    payload = {
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "links_checked": checked,
        "link_status": status,
        "facts": facts.to_dict(orient="records"),
        "catalog": catalog.to_dict(orient="records"),
    }
    (out / "taiwan_catalog.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote taiwan_catalog.json ({len(facts)} facts, {len(catalog)} sources)")

    # History, projections and targets by year (built by data/build_timeseries.py).
    ts_file = data / "taiwan_timeseries.csv"
    if ts_file.exists():
        ts = pd.read_csv(ts_file, dtype={"year": str}).fillna("")
        # Source registry: every row's source_id resolves to a full citation.
        src = pd.read_csv(data / "sources.csv", dtype=str).fillna("")
        missing = set(ts.source_id) - set(src.source_id)
        assert not missing, f"source ids not in sources.csv: {missing}"
        (out / "taiwan_timeseries.json").write_text(
            json.dumps({"generated": payload["generated"], "rows": ts.to_dict(orient="records"),
                        "sources": src.to_dict(orient="records")},
                       ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        ts.to_csv(out / "taiwan_timeseries.csv", index=False, encoding="utf-8")
        src.to_csv(out / "taiwan_sources.csv", index=False, encoding="utf-8")
        print(f"wrote taiwan_timeseries.json/.csv ({len(ts)} rows, {ts.series.nunique()} series)")


# ---------- Sandbox scenarios (sandbox/) ----------
VRE_CARRIERS = ["solar", "onwind", "offwind-ac", "offwind-dc", "ror"]
SANDBOX_CAVEAT = ("Exploration tool, not a forecast: 6 buses, 4-hourly time steps, one weather year (2013), "
                  "today's grid, fixed capacities (the model does not choose what to build). Costs are "
                  "technology-data 2030 projections in EUR.")


def _sandbox_modules(repo):
    import sys

    sys.path.insert(0, str(ROOT / "sandbox"))
    import levers

    return levers


def sandbox_metrics(n, meta, costs, battery_hours=4.0):
    """Key numbers for the sandbox view. Costs in million EUR per year."""
    w, w_obj = n.snapshot_weightings.generators, n.snapshot_weightings.objective
    g = n.generators
    shed = g.carrier.isin(SHED_CARRIERS)
    p = n.generators_t.p
    energy = p.mul(w, axis=0).sum().groupby(g.carrier).sum()
    gen = energy.drop(SHED_CARRIERS, errors="ignore")
    hydro_res = n.storage_units_t.p.clip(lower=0).mul(w, axis=0).sum().groupby(n.storage_units.carrier).sum()
    gen = gen.add(hydro_res.reindex(["hydro"]).fillna(0), fill_value=0)
    re_carriers = RENEWABLE_CARRIERS + ["hydro", "geothermal", "biomass"]
    vre = g.index[g.carrier.isin(VRE_CARRIERS)]
    pmax = n.get_switchable_as_dense("Generator", "p_max_pu")[vre]
    curtail = ((pmax * g.loc[vre, "p_nom"] - p[vre]).clip(lower=0).mul(w, axis=0).sum().sum())
    operating = float((p.loc[:, ~shed].mul(w_obj, axis=0) * g.loc[~shed, "marginal_cost"]).sum().sum())

    # Investment in the added capacity: annualised technology-data costs. Fixed additions are
    # not in the model's objective, so this is an estimate shown next to it, not optimised.
    added = meta.get("applied", {}).get("added_MW", {})
    invest, added_by_carrier, invest_by_carrier, not_costed = 0.0, {}, {}, []
    for name, mw in added.items():
        if name in g.index:
            carrier = g.at[name, "carrier"]
            if carrier == "nuclear" and not name.endswith("nuclear new"):
                not_costed.append(name)  # restart of a closed plant: no cost data
                cc = 0.0
            elif carrier in ("nuclear", "CCGT"):
                cc = costs.at[carrier, "capital_cost"]
            else:
                cc = g.at[name, "capital_cost"]
        else:
            carrier = n.storage_units.at[name, "carrier"]
            cc = costs.at["battery inverter", "capital_cost"] + battery_hours * costs.at["battery storage", "capital_cost"]
        invest += mw * cc
        key = {"offwind-ac": "offwind", "offwind-dc": "offwind"}.get(carrier, carrier)
        added_by_carrier[key] = added_by_carrier.get(key, 0.0) + mw / 1e3
        invest_by_carrier[key] = invest_by_carrier.get(key, 0.0) + mw * cc

    removed = {k.replace("offwind-ac+offwind-dc", "offwind"): v
               for k, v in meta.get("applied", {}).get("removed_MW", {}).items()}
    # Coal retirement (coal_retire_frac) is recorded on its own; count it as removed capacity.
    if meta.get("applied", {}).get("coal_retired_MW"):
        removed["coal"] = removed.get("coal", 0.0) + meta["applied"]["coal_retired_MW"]
    removed_total = sum(removed.values())

    loading = []
    for name, line in n.lines.iterrows():
        cap = line.s_nom * line.s_max_pu
        loading.append(float(n.lines_t.p0[name].abs().max() / cap) if cap else 0.0)
    return {
        "operating_cost_MEUR": _r(operating / 1e6, 1),
        "investment_MEUR": _r(invest / 1e6, 1),
        "system_cost_MEUR": _r((operating + invest) / 1e6, 1),
        "investment_not_costed": not_costed,
        "investment_by_carrier_MEUR": {k: _r(v / 1e6, 2) for k, v in invest_by_carrier.items()},
        "co2_Mt": _r(sum((p[i] * w).sum() / g.at[i, "efficiency"] * n.carriers.co2_emissions.get(g.at[i, "carrier"], 0)
                         for i in g.index[~shed]) / 1e6, 2),
        "re_share": _r(gen.reindex(re_carriers).fillna(0).sum() / gen.sum(), 4),
        "curtailment_TWh": _r(curtail / 1e6, 2),
        "unserved_GWh": _r(energy.reindex(SHED_CARRIERS).fillna(0).sum() / 1e3, 1),
        "capacity_added_GW": _r(sum(added_by_carrier.values()), 2),
        "capacity_added_by_carrier_GW": {k: _r(v, 2) for k, v in added_by_carrier.items()},
        # Removals of existing capacity (negative capacity levers): no investment is saved,
        # since the plants are already built; only operating costs change.
        "capacity_removed_GW": _r(removed_total / 1e3, 2),
        "capacity_removed_by_carrier_GW": {k: _r(v / 1e3, 2) for k, v in removed.items()},
        "capacity_change_GW": _r(sum(added_by_carrier.values()) - removed_total / 1e3, 2),
        "max_line_loading": _r(max(loading) if loading else None, 3),
        "demand_TWh": _r(float(n.loads_t.p_set.sum(axis=1).mul(w).sum()) / 1e6, 1),
    }


# technology-data row used for each carrier's lifetime and fixed O&M (battery: the storage part)
COST_ROW = {"solar": "solar", "onwind": "onwind", "offwind": "offwind", "CCGT": "CCGT", "nuclear": "nuclear",
            "battery": "battery storage"}


def _annuity(r, years):
    return r / (1 - (1 + r) ** -years)


def investment_range(metrics, costs, levers, base_rate=0.071):
    """Annualised investment of the added capacity with investment +-X% and discount rate low/high.

    capital_cost = (annuity(r, lifetime) + FOM%) * investment, so a different discount rate
    scales each technology's annualised cost by the ratio of the two factors.
    """
    lo = hi = 0.0
    for carrier, inv in metrics["investment_by_carrier_MEUR"].items():
        row = costs.loc[COST_ROW.get(carrier, carrier)]
        life, fom = float(row["lifetime"]), float(row["FOM"]) / 100
        base = _annuity(base_rate, life) + fom
        lo += inv * (1 - levers.INVESTMENT_SPREAD) * (_annuity(levers.DISCOUNT_RATES[0], life) + fom) / base
        hi += inv * (1 + levers.INVESTMENT_SPREAD) * (_annuity(levers.DISCOUNT_RATES[1], life) + fom) / base
    return lo, hi


def export_sandbox(repo, out):
    """Sandbox scenarios: case JSON (same format as the runs) plus spec, metrics and deltas."""
    root = repo / "results" / "sandbox"
    if not root.exists():
        return
    levers = _sandbox_modules(repo)
    base_hash = levers.spec_hash({})
    sb_out = out / "sandbox"
    (sb_out / "cases").mkdir(parents=True, exist_ok=True)

    rows, variants = {}, {}
    for spec_file in sorted(root.glob("*/spec.json")):
        meta = json.loads(spec_file.read_text(encoding="utf-8"))
        key = meta["hash"]
        base = levers.BASES[meta["spec"]["base"]]
        nc = spec_file.parent / "networks" / f"{base['case']}.nc"
        if not nc.exists() or levers.spec_hash(meta["spec"]) != key:
            print(f"[skip] sandbox {key}: missing network or outdated spec")
            continue
        costs = pd.read_csv(repo / base["costs"], index_col=0)
        if set(meta["spec"]["levers"]) & set(levers.SECURITY_LEVERS):
            continue  # energy-security case: exported by export_security
        if meta["spec"].get("base", "today") != "today":
            continue  # the sandbox page shows today's system only
        variant = meta["spec"].get("variant", "central")
        if variant != "central":
            # Uncertainty variant: metrics only, grouped under its scenario.
            m = sandbox_metrics(pypsa.Network(str(nc)), meta, costs, battery_hours=4.0)
            variants.setdefault(levers.scenario_key(meta["spec"]), {})[variant] = m
            continue
        summary, detail = export_case(repo, f"sandbox/{key}", nc)
        summary.update({"id": f"sandbox__{key}", "run": f"sandbox/{key}", "solve_rule_s": meta.get("solve_wall_s")})
        n = pypsa.Network(str(nc))
        rows[key] = {"meta": meta, "summary": summary, "detail": detail, "costs": costs,
                     "metrics": sandbox_metrics(n, meta, costs, battery_hours=4.0)}

    if base_hash not in rows:
        print("[skip] sandbox: the base case (empty spec) is not solved yet")
        return
    base_m = rows[base_hash]["metrics"]
    base_v = variants.get(base_hash, {})
    numeric = [k for k, v in base_m.items() if isinstance(v, (int, float)) and v is not None]
    index = []
    for key, r in rows.items():
        m = r["metrics"]
        deltas = {k: _r(m[k] - base_m[k], 4) for k in numeric if m.get(k) is not None}
        # Ranges over the central solve and its variants; deltas are paired (each variant
        # against the base case solved under the same variant).
        var = variants.get(key, {})
        ranges, delta_ranges = {}, {}
        for k in numeric:
            vals = [m[k]] + [v[k] for v in var.values() if v.get(k) is not None]
            ranges[k] = [_r(min(vals), 4), _r(max(vals), 4)]
            dv = [deltas[k]] + [var[name][k] - base_v[name][k] for name in var if name in base_v]
            delta_ranges[k] = [_r(min(dv), 4), _r(max(dv), 4)]
        inv_lo, inv_hi = investment_range(m, r["costs"], levers)
        ops = [m["operating_cost_MEUR"]] + [v["operating_cost_MEUR"] for v in var.values()]
        ranges["investment_MEUR"] = [_r(inv_lo, 1), _r(inv_hi, 1)]
        ranges["system_cost_MEUR"] = [_r(min(ops) + inv_lo, 1), _r(max(ops) + inv_hi, 1)]
        d_ops = [m["operating_cost_MEUR"] - base_m["operating_cost_MEUR"]] + [
            var[name]["operating_cost_MEUR"] - base_v[name]["operating_cost_MEUR"] for name in var if name in base_v]
        delta_ranges["investment_MEUR"] = ranges["investment_MEUR"]
        delta_ranges["system_cost_MEUR"] = [_r(min(d_ops) + inv_lo, 1), _r(max(d_ops) + inv_hi, 1)]
        entry = {"hash": key, "label": r["meta"]["label"], "levers": r["meta"]["spec"]["levers"],
                 "changed": levers.changed(r["meta"]["spec"]), "metrics": m, "deltas": deltas,
                 "ranges": ranges, "delta_ranges": delta_ranges, "variants": sorted(var),
                 "warnings": r["summary"]["warnings"], "solver_status": r["summary"]["solver_status"],
                 "solve_s": r["summary"]["solver_s"], "objective": r["summary"]["objective"]}
        index.append(entry)
        detail = r["detail"]
        detail["summary"] = r["summary"]
        detail["sandbox"] = {**entry, "applied": r["meta"]["applied"], "base_run": r["meta"]["base_run"]}
        (sb_out / "cases" / f"{key}.json").write_text(json.dumps(detail, separators=(",", ":")), encoding="utf-8")
        text = "; ".join(describe_warning(w) for w in r["summary"]["warnings"])
        print(f"[{'OK  ' if not r['summary']['warnings'] else 'WARN'}] sandbox {key} {r['meta']['label']} "
              f"(+{len(var)} variants): {text or 'no warnings'}")

    base_costs = rows[base_hash]["costs"]
    lever_meta = {name: {"default": d, "min": lo, "max": hi, "unit": unit, "description": desc}
                  for name, (d, lo, hi, unit, desc) in levers.LEVERS.items()}
    (sb_out / "index.json").write_text(json.dumps({
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "base": base_hash, "base_run": rows[base_hash]["meta"]["base_run"], "caveat": SANDBOX_CAVEAT,
        "levers": lever_meta, "nuclear_plants": levers.NUCLEAR_PLANTS, "nuclear_new_site": levers.NUCLEAR_NEW_SITE,
        # Fuel prices in the base case (technology-data, EUR per MWh of fuel), shown next to the price levers.
        "fuel_price_EUR_per_MWh": {"gas": _r(float(base_costs.at["CCGT", "fuel"]), 2),
                                   "coal": _r(float(base_costs.at["coal", "fuel"]), 2)},
        "currency": CURRENCY, "scenarios": index,
        "uncertainty": {"variants": {k: v for k, v in levers.VARIANTS.items() if k != "central"},
                        "fuel_demand_spread": levers.FUEL_DEMAND_SPREAD,
                        "investment_spread": levers.INVESTMENT_SPREAD, "discount_rates": levers.DISCOUNT_RATES,
                        "base_discount_rate": 0.071},
    }, indent=1, ensure_ascii=False), encoding="utf-8")
    size = sum(f.stat().st_size for f in sb_out.rglob("*.json")) / 1e6
    print(f"wrote {len(index)} sandbox scenarios to {sb_out.relative_to(ROOT)} ({size:.1f} MB)")


# ---------- Sector-coupled test run (draft page docs/sector-draft.html) ----------
# (results folder = run.sector_name, label, planning year, overlay)
SECTOR_DRAFT_RUNS = [
    ("tw_sector_2025_24h_2013w_6b", "2025 reference, daily steps", 2025, "config/scenarios/sector_2025_24h.yaml"),
    ("tw_sector_test_2013_6b", "2030 test, 6-day steps", 2030, "config/scenarios/sector_test.yaml"),
]
# Model carriers -> official generation groups (Energy Administration, 發電量年資料)
MIX_GROUPS = {"CCGT": "gas", "OCGT": "gas", "coal": "coal", "oil": "oil", "nuclear": "nuclear", "solar": "solar",
              "solar rooftop": "solar", "offwind-ac": "wind", "offwind-dc": "wind", "onwind": "wind", "ror": "hydro",
              "hydro": "hydro", "PHS": "pumped_storage", "urban central solid biomass CHP": "biomass_waste",
              "solid biomass": "biomass_waste"}


def _demand_use(carrier):
    """Group a sector-model load carrier into a broad use."""
    c = carrier.lower()
    if "electricity" in c or c in ("ac", "land transport ev"):
        return "electricity"
    if any(k in c for k in ("transport", "aviation", "shipping")):
        return "transport"
    if "industry" in c or c in ("nh3",):
        return "industry"
    if any(k in c for k in ("residential", "services", "heat")):
        return "buildings"
    if "agriculture" in c:
        return "agriculture"
    return "other"


def sector_run_payload(repo, run, label, year, overlay):
    """Aggregated numbers of one sector-coupled run."""
    files = sorted((repo / "results" / run / "postnetworks").glob("*.nc"))
    if not files:
        return None
    n = pypsa.Network(str(files[0]))
    w = n.snapshot_weightings.generators

    loads = n.loads_t.p.mul(w, axis=0).sum().groupby(n.loads.carrier).sum()
    static = (n.loads.p_set * w.sum()).groupby(n.loads.carrier).sum()
    demand = loads.add(static[~static.index.isin(loads.index)], fill_value=0) / 1e6
    demand = demand[(demand > 0.05) & ~demand.index.str.contains("emissions")].sort_values(ascending=False)

    # Electricity supply: generators on electricity buses, plus links delivering to them.
    ac = n.buses.index[n.buses.carrier.isin(["AC", "low voltage"])]
    supply = {}
    gen = n.generators[n.generators.bus.isin(ac) & (n.generators.carrier != "load shedding")]
    for c, v in (n.generators_t.p[gen.index].mul(w, axis=0).sum().groupby(gen.carrier).sum() / 1e6).items():
        supply[c] = supply.get(c, 0) + v
    for i in (1, 2, 3):
        col = f"bus{i}"
        if col not in n.links:
            continue
        idx = n.links.index[n.links[col].isin(ac) & ~n.links[f"bus0"].isin(ac)]
        if len(idx):
            v = -n.links_t[f"p{i}"][idx].mul(w, axis=0).sum()
            for c, x in (v.groupby(n.links.loc[idx, "carrier"]).sum() / 1e6).items():
                supply[c] = supply.get(c, 0) + x
    su = n.storage_units_t.p.clip(lower=0).mul(w, axis=0).sum().groupby(n.storage_units.carrier).sum() / 1e6
    for c, v in su.items():
        supply[c] = supply.get(c, 0) + v
    supply = {k: _r(v, 2) for k, v in sorted(supply.items(), key=lambda x: -x[1]) if v > 0.05}

    # Capacity of electricity producers: fixed (existing) vs built by the model.
    cap = []
    for comp, attr in (("generators", "p_nom"), ("links", "p_nom")):
        df = getattr(n, comp)
        df = df[(df.bus1.isin(ac) if comp == "links" else df.bus.isin(ac)) & (df.carrier != "load shedding")]
        if comp == "links":
            df = df[~df.bus0.isin(ac)]
        for c, g in df.groupby("carrier"):
            # A link's p_nom is on its input (fuel) side; the electric capacity is p_nom x efficiency
            # (PyPSA-Earth's convert_conventional_generators_to_links sets p_nom = MW_el / efficiency).
            eff = g["efficiency"] if comp == "links" else 1.0
            fixed = (g["p_nom"] * eff)[~g.p_nom_extendable].sum() / 1e3
            built = ((g["p_nom_opt"] - g["p_nom"]).clip(lower=0) * eff)[g.p_nom_extendable].sum() / 1e3
            if fixed + built > 0.05:
                cap.append({"carrier": c, "fixed_GW": _r(fixed, 2), "built_GW": _r(built, 2)})

    co2 = n.stores.index[n.stores.carrier == "co2"]
    co2_mt = float(n.stores_t.e[co2].iloc[-1].sum() / 1e6) if len(co2) else None
    fleet = pd.read_csv(ROOT / "data" / "fleet" / "custom_powerplants.csv")
    fleet_gw = (fleet.groupby("Fueltype").Capacity.sum() / 1e3).round(2).to_dict()
    mix = {}
    for c, v in supply.items():
        g = MIX_GROUPS.get(c, "other")
        mix[g] = mix.get(g, 0) + v
    total = sum(mix.values())
    return {
        "run": run, "label": label, "planning_year": year, "overlay": overlay, "network": files[0].name,
        "mix_share": {g: _r(v / total, 4) for g, v in mix.items()},
        "snapshots": int(len(n.snapshots)), "step_h": _r(float(w.iloc[0]), 1), "objective_EUR": _r(n.objective, 0),
        "co2_Mt": _r(co2_mt, 1), "co2_cap": "none",
        "demand_TWh": [{"carrier": c, "use": _demand_use(c), "TWh": _r(v, 2)} for c, v in demand.items()],
        "electricity_demand_TWh": _r(float(demand[[c for c in demand.index if _demand_use(c) == "electricity"]].sum()), 1),
        "final_demand_TWh": _r(float(demand.sum()), 1),
        "electricity_supply_TWh": supply,
        "electricity_capacity_GW": sorted(cap, key=lambda r: -(r["fixed_GW"] + r["built_GW"])),
        "official_fleet_GW": fleet_gw,
        "reference": {"co2_fuel_combustion_2025_Mt": 239.5, "electricity_consumption_2024_TWh": 283.8,
                      "taipower_system_generation_2024_TWh": 251.4},
    }


def official_mix_2025(repo):
    """Official national generation shares in 2025 (Energy Administration, via taiwan_timeseries.csv)."""
    ts = pd.read_csv(ROOT / "data" / "taiwan_timeseries.csv", dtype={"year": str})
    g = ts[(ts.year == "2025") & (ts.kind == "history") & ts.series.str.startswith("generation_")]
    v = g.set_index("series").value
    total = v["generation_total"]
    parts = {"gas": "generation_gas", "coal": "generation_coal", "oil": "generation_oil", "nuclear": "generation_nuclear",
             "solar": "generation_solar", "wind": "generation_wind", "hydro": "generation_hydro",
             "pumped_storage": "generation_pumped_storage"}
    shares = {k: float(v.get(s, 0)) / total for k, s in parts.items()}
    shares["biomass_waste"] = sum(float(v.get(s, 0)) for s in ("generation_biomass", "generation_waste", "generation_geothermal")) / total
    return {"total_TWh": _r(float(total), 1), "mix_share": {k: _r(x, 4) for k, x in shares.items()},
            "source_id": "moeaea_generation_annual"}


def export_sector_draft(repo, out):
    """Sector-coupled runs for the draft review page (docs/sector-draft.html)."""
    runs = [r for r in (sector_run_payload(repo, *args) for args in SECTOR_DRAFT_RUNS) if r]
    if not runs:
        return
    payload = {"generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "currency": CURRENCY,
               "official_2025": official_mix_2025(repo), "runs": runs}
    (out / "sector_draft.json").write_text(json.dumps(payload, indent=1), encoding="utf-8")
    print(f"wrote sector_draft.json ({', '.join(r['run'] for r in runs)})")


# ---------- Sector-coupled pathway 2030 -> 2050 (myopic) ----------
_PATH = "config/scenarios/sector_path_2050"
# (run, id, English label, Chinese label, overlays merged in order)
SECTOR_PATHWAYS = [
    # Taiwan's official 2050 pathway (notes/TAIWAN_2050_PATHWAY.md); the first entry is the page's default
    ("tw_sector_path2050_24h_official_imp", "official_imp", "Official options, all imports (no new nuclear)",
     "官方選項，全部進口選項（不新建核電）",
     [f"{_PATH}.yaml", f"{_PATH}_D_float_geothermal.yaml", f"{_PATH}_official.yaml", f"{_PATH}_official_imports.yaml"]),
    ("tw_sector_path2050_24h_official", "official", "Official options: no new nuclear", "官方選項：不新建核電",
     [f"{_PATH}.yaml", f"{_PATH}_D_float_geothermal.yaml", f"{_PATH}_official.yaml"]),
    ("tw_sector_path2050_24h_official_mix", "official_mix", "Official power mix of 2050", "官方 2050 年電力結構",
     [f"{_PATH}.yaml", f"{_PATH}_D_float_geothermal.yaml", f"{_PATH}_official.yaml", f"{_PATH}_official_mix.yaml"]),
    ("tw_sector_path2050_24h_official_highprice", "official_hi", "Official options, high import prices",
     "官方選項，高進口價格",
     [f"{_PATH}.yaml", f"{_PATH}_D_float_geothermal.yaml", f"{_PATH}_official.yaml", f"{_PATH}_official_highprice.yaml"]),
    ("tw_sector_path2050_24h_official_imp_nuc", "official_imp_nuc", "Official options, all imports, nuclear allowed",
     "官方選項，全部進口選項，允許核電",
     [f"{_PATH}.yaml", f"{_PATH}_D_float_geothermal.yaml", f"{_PATH}_official.yaml", f"{_PATH}_official_imports.yaml",
      f"{_PATH}_official_imports_nuc.yaml"]),
    ("tw_sector_path2050_24h_official_imp_twcost", "official_imp_twcost", "Official options, all imports, Taiwan renewable costs",
     "官方選項，全部進口選項，台灣再生能源成本",
     [f"{_PATH}.yaml", f"{_PATH}_D_float_geothermal.yaml", f"{_PATH}_official.yaml", f"{_PATH}_official_imports.yaml",
      "config/scenarios/sector_path_2050_taiwan_costs.yaml"]),
    ("tw_sector_path2050_24h_official_imp_twcost_nuc", "official_imp_twcost_nuc", "Taiwan renewable costs, nuclear allowed",
     "台灣再生能源成本，允許核電",
     [f"{_PATH}.yaml", f"{_PATH}_D_float_geothermal.yaml", f"{_PATH}_official.yaml", f"{_PATH}_official_imports.yaml",
      "config/scenarios/sector_path_2050_taiwan_costs.yaml", "config/scenarios/sector_path_2050_taiwan_costs_nuc.yaml"]),
    # The same three runs with 4-hour instead of daily time steps (a check on the daily-step results)
    ("tw_sector_path2050_4h_official_imp", "official_imp_4h", "Official options, all imports, 4-hour steps",
     "官方選項，全部進口選項，4 小時時間步長",
     [f"{_PATH}.yaml", f"{_PATH}_D_float_geothermal.yaml", f"{_PATH}_official.yaml", f"{_PATH}_official_imports.yaml",
      "config/scenarios/sector_4h_official_imp.yaml"]),
    ("tw_sector_path2050_4h_official_imp_twcost", "official_imp_twcost_4h", "Taiwan renewable costs, 4-hour steps",
     "台灣再生能源成本，4 小時時間步長",
     [f"{_PATH}.yaml", f"{_PATH}_D_float_geothermal.yaml", f"{_PATH}_official.yaml", f"{_PATH}_official_imports.yaml",
      "config/scenarios/sector_path_2050_taiwan_costs.yaml", "config/scenarios/sector_4h_official_imp_twcost.yaml"]),
    ("tw_sector_path2050_4h_official_imp_twcost_nuc", "official_imp_twcost_nuc_4h",
     "Taiwan renewable costs, nuclear allowed, 4-hour steps", "台灣再生能源成本，允許核電，4 小時時間步長",
     [f"{_PATH}.yaml", f"{_PATH}_D_float_geothermal.yaml", f"{_PATH}_official.yaml", f"{_PATH}_official_imports.yaml",
      "config/scenarios/sector_path_2050_taiwan_costs.yaml", "config/scenarios/sector_path_2050_taiwan_costs_nuc.yaml",
      "config/scenarios/sector_4h_official_imp_twcost_nuc.yaml"]),
    # Early tests: unlimited new nuclear, no fuel imports (not a realistic picture of Taiwan)
    ("tw_sector_path2050_24h_w2013_6b", "central", "Early test: unlimited new nuclear, no imports", "早期測試：新核電不設上限、無進口",
     [f"{_PATH}.yaml"]),
    ("tw_sector_path2050_24h_A_nuclear_cap", "A", "A: new nuclear at most 6.75 GW", "A：新核電至多 6.75 GW",
     [f"{_PATH}.yaml", f"{_PATH}_A_nuclear_cap.yaml"]),
    ("tw_sector_path2050_24h_B_slower_growth", "B", "B: demand +1%/yr after 2035", "B：2035 年後需求年增 1%",
     [f"{_PATH}.yaml", f"{_PATH}_B_slower_growth.yaml"]),
    ("tw_sector_path2050_24h_C_h2_import", "C", "C: hydrogen imports at 90 €/MWh", "C：進口氫氣（每 MWh 90 歐元）",
     [f"{_PATH}.yaml", f"{_PATH}_C_h2_import.yaml"]),
    ("tw_sector_path2050_24h_D_float_geothermal", "D", "D: floating offshore wind and geothermal", "D：浮動式離岸風電與地熱",
     [f"{_PATH}.yaml", f"{_PATH}_D_float_geothermal.yaml"]),
]
# Sources behind the pathway assumptions (ids in data/sources.csv), listed on the page
PATHWAY_SOURCES = ["moea_psd_fy2024", "ndc_2050_pathway", "ndc_2050_wind_solar", "ndc_2050_forward_energy",
                   "ndc_2050_geothermal", "ndc_2050_hydrogen", "ndc_2050_grid_storage", "ndc_2050_ccus", "ndc_2050_ev",
                   "netl_baseline_rev4a_capture", "hampp2023_import_options", "aea_co2free_ammonia_cost",
                   "aea_ammonia_gas_turbines", "irena_rpgc_2023_geothermal"]
# Import-price sweep (all import prices x factor), with and without new nuclear
IMPORT_SWEEP = [(f, nuc, "tw_sector_path2050_24h_official_imp" + ("_nuc" if nuc else "") + tag)
                for f, tag in ((0.75, "_x075"), (1.0, ""), (1.5, "_x150")) for nuc in (False, True)]
# Electricity producers and storage -> groups shown on the page
PATH_GEN_GROUPS = {"coal": "coal", "CCGT": "gas", "OCGT": "gas", "oil": "oil", "nuclear": "nuclear",
                   "solar": "solar", "solar rooftop": "solar", "onwind": "wind", "offwind-ac": "wind",
                   "offwind-dc": "wind", "offwind-float": "wind", "ror": "hydro", "hydro": "hydro", "PHS": "storage",
                   "battery discharger": "storage", "home battery discharger": "storage", "H2 Fuel Cell": "hydrogen",
                   "H2 turbine": "hydrogen", "OCGT H2": "hydrogen", "urban central solid biomass CHP": "other_re",
                   "urban central solid biomass CHP CC": "other_re", "solid biomass": "other_re", "biomass": "other_re",
                   "geothermal": "other_re", "urban central gas CHP": "gas", "urban central gas CHP CC": "gas",
                   "CCGT CC": "gas_cc", "H2 CCGT": "hydrogen", "NH3 CCGT": "hydrogen"}


def _flow_into(n, buses, w):
    """TWh delivered to the given buses by generators, links (any output port) and storage units."""
    out = {}
    gen = n.generators[n.generators.bus.isin(buses) & (n.generators.carrier != "load shedding")]
    for c, v in (n.generators_t.p[gen.index].mul(w, axis=0).sum().groupby(gen.carrier).sum() / 1e6).items():
        out[c] = out.get(c, 0) + v
    for i in (1, 2, 3, 4):
        col = f"bus{i}"
        if col not in n.links or f"p{i}" not in n.links_t:
            continue
        idx = n.links.index[n.links[col].isin(buses) & ~n.links["bus0"].isin(buses)]
        idx = idx.intersection(n.links_t[f"p{i}"].columns)
        if len(idx):
            v = (-n.links_t[f"p{i}"][idx]).clip(lower=0).mul(w, axis=0).sum()
            for c, x in (v.groupby(n.links.loc[idx, "carrier"]).sum() / 1e6).items():
                out[c] = out.get(c, 0) + x
    su = n.storage_units[n.storage_units.bus.isin(buses)]
    for c, v in (n.storage_units_t.p[su.index].clip(lower=0).mul(w, axis=0).sum().groupby(su.carrier).sum() / 1e6).items():
        out[c] = out.get(c, 0) + v
    return out


def _capacity(n, buses):
    """GW of electricity producers active in this horizon: kept from earlier (fixed) and newly built."""
    rows = {}
    for comp in ("generators", "links", "storage_units"):
        df = getattr(n, comp)
        if comp == "links":
            df = df[df.bus1.isin(buses) & ~df.bus0.isin(buses)]
            eff = df["efficiency"]
        else:
            df = df[df.bus.isin(buses)]
            eff = 1.0
        df = df[df.carrier != "load shedding"]
        eff = eff if isinstance(eff, float) else eff.loc[df.index]
        opt = df["p_nom_opt"] if "p_nom_opt" in df else df["p_nom"]
        ext = df.p_nom_extendable
        # Existing capacity on an extendable asset sits in p_nom / p_nom_min (base-year renewables).
        floor = df["p_nom"].combine(df.get("p_nom_min", df["p_nom"]), max)
        total = (opt.where(ext, df["p_nom"]) * eff).groupby(df.carrier).sum()
        built = ((opt - floor).clip(lower=0) * eff)[ext].groupby(df.carrier[ext]).sum()
        for c in total.index:
            r = rows.setdefault(c, [0.0, 0.0])
            r[0] += float(total.get(c, 0) - built.get(c, 0)) / 1e3
            r[1] += float(built.get(c, 0)) / 1e3
    return {c: {"total_GW": _r(a + b, 2), "built_GW": _r(b, 2)} for c, (a, b) in rows.items() if a + b > 0.05}


def sector_pathway_year(n, year, cap_Mt):
    w = n.snapshot_weightings.generators
    elec = n.buses.index[n.buses.carrier.isin(["AC", "low voltage"])]
    supply = _flow_into(n, elec, w)
    groups = {}
    for c, v in supply.items():
        g = PATH_GEN_GROUPS.get(c)
        if g is None:
            continue  # grid-internal flows (distribution grid, chargers) are not generation
        groups[g] = groups.get(g, 0) + v
    h2 = n.buses.index[n.buses.carrier == "H2"]
    h2_in = _flow_into(n, h2, w) if len(h2) else {}
    co2_atm = n.stores.index[n.stores.carrier == "co2"]
    net_co2 = float(n.stores_t.e[co2_atm].iloc[-1].sum() / 1e6) if len(co2_atm) else None
    # CO2 put into geological storage and removed by DAC, from the links' flows (Mt/yr).
    def link_out(carrier_like, port):
        idx = n.links.index[n.links.carrier.str.contains(carrier_like, regex=False)]
        if not len(idx) or f"p{port}" not in n.links_t:
            return 0.0
        idx = idx.intersection(n.links_t[f"p{port}"].columns)
        return float((-n.links_t[f"p{port}"][idx]).mul(w, axis=0).sum().sum() / 1e6)
    stored = n.stores.index[n.stores.carrier == "co2 stored"]
    shed = n.generators.index[n.generators.carrier == "load shedding"]
    loads = n.loads_t.p.mul(w, axis=0).sum().groupby(n.loads.carrier).sum()
    static = (n.loads.p_set * w.sum()).groupby(n.loads.carrier).sum()
    demand = loads.add(static[~static.index.isin(loads.index)], fill_value=0) / 1e6
    demand = demand[(demand > 0.05) & ~demand.index.str.contains("emissions")]
    use = {}
    for c, v in demand.items():
        use[_demand_use(c)] = use.get(_demand_use(c), 0) + float(v)
    capacity = _capacity(n, elec)
    cap_groups = {}
    for c, v in capacity.items():
        g = PATH_GEN_GROUPS.get(c)
        if g is not None:
            t = cap_groups.setdefault(g, {"total_GW": 0.0, "built_GW": 0.0})
            t["total_GW"] += v["total_GW"]
            t["built_GW"] += v["built_GW"]
    batt = n.stores[n.stores.carrier.isin(["battery", "home battery"])]
    h2s = n.stores[n.stores.carrier.str.startswith("H2")]
    ely = n.links[n.links.carrier == "H2 Electrolysis"]
    co2_stored_buses = [b for b in n.buses.index if "co2 stored" in str(b)]
    co2_stored_price = (float((n.buses_t.marginal_price[co2_stored_buses].mean(axis=1) * w).sum() / w.sum())
                        if co2_stored_buses and not n.buses_t.marginal_price.empty else None)
    ac_buses = [b for b in n.buses.index if n.buses.loc[b, "carrier"] == "AC"]
    if ac_buses and not n.buses_t.marginal_price.empty:
        mp_ac = n.buses_t.marginal_price[ac_buses]
        # Map nodal electricity loads (on AC or low-voltage buses prefixed with the node name, e.g. 'TW0 0')
        elec_loads = n.loads.index[n.loads.carrier == "electricity"]
        if len(elec_loads) and hasattr(n.loads_t, "p") and not n.loads_t.p.empty:
            lp = n.loads_t.p[elec_loads.intersection(n.loads_t.p.columns)].copy()
            nodes = n.loads.loc[lp.columns, "bus"].map(lambda b: next((ab for ab in ac_buses if str(b).startswith(ab)), None))
            lp = lp.T.groupby(nodes).sum().T.reindex(columns=ac_buses, fill_value=0.0)
            tot_ac = float(lp.mul(w, axis=0).sum().sum())
            elec_price = float((mp_ac * lp).mul(w, axis=0).sum().sum() / tot_ac) if tot_ac > 0 else float(mp_ac.mul(w, axis=0).sum().mean() / w.sum())
        else:
            elec_price = float(mp_ac.mul(w, axis=0).sum().mean() / w.sum())
    else:
        elec_price = None
    return {
        "year": year, "snapshots": int(len(n.snapshots)), "step_h": _r(float(w.iloc[0]), 1),
        "objective_EUR": _r(n.objective, 0),
        "co2": {"net_Mt": _r(net_co2, 1), "cap_Mt": _r(cap_Mt, 1),
                # CO2 captured (from plants, industry and DAC) into the "co2 stored" buffer, then
                # sequestered (limited by co2_sequestration_potential) or used for synthetic fuels.
                "captured_Mt": _r(float(n.stores_t.e[stored].max().sum() / 1e6) if len(stored) else 0.0, 1),
                "dac_Mt": _r(link_out("DAC", 1) if "DAC" in set(n.links.carrier) else 0.0, 1)},
        "generation_TWh": {g: _r(v, 1) for g, v in sorted(groups.items(), key=lambda x: -x[1]) if v > 0.05},
        "generation_by_carrier_TWh": {c: _r(v, 2) for c, v in sorted(supply.items(), key=lambda x: -x[1]) if v > 0.05},
        "capacity_GW": capacity,
        "capacity_by_group_GW": {g: {k: _r(x, 2) for k, x in v.items()} for g, v in cap_groups.items()},
        "hydrogen_TWh": {c: _r(v, 2) for c, v in h2_in.items() if v > 0.05},
        "electrolysis_GW": _r(float(ely.p_nom_opt.sum() / 1e3), 2) if len(ely) else 0.0,
        # Imported hydrogen, ammonia and synthetic fuels (TWh, LHV), from the fork's import
        # generators and links (the links take the fuel's carbon from the atmosphere)
        "imports_TWh": {**{c: _r(float(n.generators_t.p[i].mul(w, axis=0).sum().sum() / 1e6), 1)
                           for c in ("H2 import", "NH3 import")
                           for i in [n.generators.index[n.generators.carrier == c]] if len(i)},
                        **{c: _r(float((-n.links_t.p1[i]).mul(w, axis=0).sum().sum() / 1e6), 1)
                           for c in ("synthetic oil import", "synthetic gas import")
                           for i in [n.links.index[n.links.carrier == c].intersection(n.links_t.p1.columns)] if len(i)}},
        "co2_price_EUR_t": _r(float(-n.global_constraints.mu["CO2Limit"]), 0)
                           if "CO2Limit" in n.global_constraints.index and "mu" in n.global_constraints else None,
        "co2_stored_price_EUR_t": _r(abs(co2_stored_price), 0) if co2_stored_price is not None else None,
        "elec_price_EUR_MWh": _r(elec_price, 1) if elec_price is not None else None,
        "battery_GWh": _r(float(batt.e_nom_opt.sum() / 1e3), 1) if len(batt) else 0.0,
        "h2_storage_GWh": _r(float(h2s.e_nom_opt.sum() / 1e3), 1) if len(h2s) else 0.0,
        "demand_by_use_TWh": {k: _r(v, 1) for k, v in sorted(use.items(), key=lambda x: -x[1])},
        "load_shedding_TWh": _r(float(n.generators_t.p[shed].mul(w, axis=0).sum().sum() / 1e6) if len(shed) else 0.0, 2),
    }


def _deep_merge(a, b):
    out = dict(a)
    for k, v in (b or {}).items():
        out[k] = _deep_merge(out.get(k, {}), v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def pathway_sources():
    """Records of data/sources.csv shown on the 2050 page; needs no model run."""
    src = pd.read_csv(ROOT / "data" / "sources.csv", dtype=str).fillna("").set_index("source_id")
    missing = [i for i in PATHWAY_SOURCES if i not in src.index]
    assert not missing, f"pathway sources not in sources.csv: {missing}"
    keep = ["short_cite", "title", "title_en", "publisher", "published", "landing_url", "file_url", "origin", "evidence", "note"]
    return [{"source_id": i, **src.loc[i, keep].to_dict()} for i in PATHWAY_SOURCES]


def export_sector_pathway(repo, out):
    """Myopic sector-coupled pathways (central and sensitivities) for docs/sector-draft.html#pathway."""
    import re

    import yaml

    payload = []
    for run, pid, label, label_zh, overlays in SECTOR_PATHWAYS:
        files = sorted((repo / "results" / run / "postnetworks").glob("*.nc"))
        if not files:
            continue
        cfg = {}
        for o in overlays:
            cfg = _deep_merge(cfg, yaml.safe_load(resolve(o).read_text(encoding="utf-8")))
        budget = cfg.get("co2_budget", {})
        base = float(budget.get("co2base_value", 0))
        years = []
        for f in files:
            m = re.search(r"_(20\d\d)_", f.name)
            if not m:
                continue
            year = int(m.group(1))
            cap = base * budget.get("year", {}).get(year, 1.0) / 1e6
            years.append(sector_pathway_year(pypsa.Network(str(f)), year, cap))
        years.sort(key=lambda y: y["year"])
        horizons = cfg.get("scenario", {}).get("planning_horizons", [])
        if [y["year"] for y in years] != horizons:
            print(f"[skip] pathway {run}: incomplete ({[y['year'] for y in years]} of {horizons})")
            continue
        payload.append({"id": pid, "run": run, "label": label, "label_zh": label_zh, "overlay": overlays[-1],
                        "horizons": horizons, "co2_base_Mt": _r(base / 1e6, 1), "years": years,
                        "assumptions": {"co2_factors": budget.get("year", {}),
                                        "co2_storage_Mt": cfg.get("sector", {}).get("co2_sequestration_potential"),
                                        "ev_share": cfg.get("sector", {}).get("land_transport_electric_share"),
                                        "fcev_share": cfg.get("sector", {}).get("land_transport_fuel_cell_share"),
                                        "extendable": cfg.get("electricity", {}).get("extendable_carriers", {})}})
    if not payload:
        return
    # 2050 of the import-price sweep: cost with and without new nuclear at each price level
    sweep = []
    for factor, nuc, run in IMPORT_SWEEP:
        f = repo / "results" / run / "postnetworks" / "elec_s_6_ec_lcopt_Co2L-4H_24h_2050_0.071_AB_0export.nc"
        if not f.exists():
            continue
        y = sector_pathway_year(pypsa.Network(str(f)), 2050, 0.0)
        sweep.append({"factor": factor, "nuclear_allowed": nuc, "run": run,
                      "objective_EUR": y["objective_EUR"], "load_shedding_TWh": y["load_shedding_TWh"],
                      "nuclear_GW": (y["capacity_by_group_GW"].get("nuclear") or {}).get("total_GW", 0.0),
                      "imports_TWh": y["imports_TWh"]})
    sources = pathway_sources()
    (out / "sector_pathway.json").write_text(json.dumps({"generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
                                                         "currency": CURRENCY, "pathways": payload,
                                                         "import_sweep": sweep, "sources": sources}, indent=1), encoding="utf-8")
    print(f"wrote sector_pathway.json ({', '.join(p['id'] for p in payload)})")


# ---------- Energy security (docs/energy-security.html) ----------
SUPPLY_GROUP = {"CCGT": "gas", "OCGT": "gas", "coal": "coal", "oil": "oil", "nuclear": "nuclear", "solar": "solar",
                "onwind": "onwind", "offwind-ac": "offwind", "offwind-dc": "offwind", "ror": "hydro", "hydro": "hydro",
                "PHS": "storage", "battery": "storage", "load shedding": "unserved"}


def security_case(n, meta):
    """Daily series and headline numbers of one blockade case."""
    w = n.snapshot_weightings.generators
    ac = n.buses.index[n.buses.carrier == "AC"]
    supply = {}
    gen = n.generators[n.generators.bus.isin(ac)]
    for c, s_ in n.generators_t.p[gen.index].mul(w, axis=0).T.groupby(gen.carrier).sum().T.items():
        supply[SUPPLY_GROUP.get(c, "other")] = supply.get(SUPPLY_GROUP.get(c, "other"), 0) + s_
    links = n.links[n.links.bus1.isin(ac)]
    if len(links):
        for c, s_ in (-n.links_t.p1[links.index]).mul(w, axis=0).T.groupby(links.carrier).sum().T.items():
            supply[SUPPLY_GROUP.get(c, "other")] = supply.get(SUPPLY_GROUP.get(c, "other"), 0) + s_
    for c, s_ in n.storage_units_t.p.clip(lower=0).mul(w, axis=0).T.groupby(n.storage_units.carrier).sum().T.items():
        supply[SUPPLY_GROUP.get(c, "other")] = supply.get(SUPPLY_GROUP.get(c, "other"), 0) + s_
    demand = n.loads_t.p_set.sum(axis=1).mul(w)
    day = lambda s_: s_.resample("D").sum() / 1e3  # GWh per day
    daily = {g: [_r(v, 1) for v in day(s_)] for g, s_ in supply.items() if s_.abs().sum() > 1}
    stocks = {}
    for st in n.stores.index[n.stores.carrier.str.endswith(" stock")]:
        e = n.stores_t.e[st]
        e0 = n.stores.at[st, "e_initial"]
        stocks[st.split()[1]] = [_r(v, 1) for v in (e.resample("D").last() / e0 * 100 if e0 > 0 else e * 0)]
    unserved = supply.get("unserved", demand * 0)
    shed_daily = day(unserved)
    dem_daily = day(demand)
    empty = {}
    for fuel, series in stocks.items():
        first = next((i + 1 for i, v in enumerate(series) if v is not None and v < 1), None)
        empty[fuel] = first
    total_d, total_u = float(demand.sum() / 1e3), float(unserved.sum() / 1e3)
    # Rationed demand is cut before the solve, so add it back to count it as not supplied.
    r = float(meta["spec"]["levers"].get("rationing_frac", 0) or 0)
    rationed = total_d * r / (1 - r) if r < 1 else 0.0
    full_d = total_d + rationed
    peak = unserved / w
    return {
        "dates": [str(d.date()) for d in dem_daily.index],
        "demand_GWh": [_r(v, 1) for v in dem_daily],
        "supply_GWh": daily,
        "stock_pct": stocks,
        "unserved_GWh": [_r(v, 1) for v in shed_daily],
        "metrics": {
            "demand_GWh": _r(total_d, 0), "unserved_GWh": _r(total_u, 0),
            "unserved_share": _r(total_u / total_d if total_d else 0, 4),
            "rationed_GWh": _r(rationed, 0), "normal_demand_GWh": _r(full_d, 0),
            "short_GWh": _r(total_u + rationed, 0), "short_share": _r((total_u + rationed) / full_d if full_d else 0, 4),
            "worst_day_share": _r(float(((shed_daily + dem_daily * r / (1 - r)) / (dem_daily / (1 - r))).max())
                                  if len(dem_daily) and r < 1 else 0, 4),
            "stock_left_pct": {f: v[-1] for f, v in stocks.items() if v},
            "peak_shortfall_GW": _r(float(peak.max() / 1e3) if len(peak) else 0, 2),
            "days_until_empty": empty,
        },
    }


def export_security(repo, out):
    """Energy-security (blockade) cases from results/sandbox/, with their no-blockade reference."""
    root = repo / "results" / "sandbox"
    if not root.exists():
        return
    levers = _sandbox_modules(repo)
    sec_out = out / "security"
    (sec_out / "cases").mkdir(parents=True, exist_ok=True)
    rows = []
    for spec_file in sorted(root.glob("*/spec.json")):
        meta = json.loads(spec_file.read_text(encoding="utf-8"))
        lv = meta["spec"]["levers"]
        if not set(lv) & set(levers.SECURITY_LEVERS) or meta["spec"].get("variant", "central") != "central":
            continue
        if levers.spec_hash(meta["spec"]) != meta["hash"]:
            continue
        nc = spec_file.parent / "networks" / f"{levers.BASES[meta['spec']['base']]['case']}.nc"
        case = security_case(pypsa.Network(str(nc)), meta)
        sec = levers.security(meta["spec"])
        entry = {"hash": meta["hash"], "label": meta["label"], "base": meta["spec"].get("base", "today"), "levers": lv, "security": sec,
                 "changed": levers.changed(meta["spec"]), "metrics": case["metrics"], "applied": meta["applied"]}
        rows.append(entry)
        (sec_out / "cases" / f"{meta['hash']}.json").write_text(json.dumps({**case, "scenario": entry}, separators=(",", ":")),
                                                                  encoding="utf-8")
    # Reference: the same window with normal imports and no other change.
    for r in rows:
        ref = next((x for x in rows if x["base"] == r["base"] and x["security"]["blockade_days"] == r["security"]["blockade_days"]
                    and x["security"]["blockade_season"] == r["security"]["blockade_season"]
                    and set(x["changed"]) <= {"blockade_days", "blockade_season"}), None)
        r["reference"] = ref["hash"] if ref else None
        if ref:
            r["extra_unserved_GWh"] = _r(r["metrics"]["unserved_GWh"] - ref["metrics"]["unserved_GWh"], 0)
            r["extra_short_GWh"] = _r(r["metrics"]["short_GWh"] - ref["metrics"]["short_GWh"], 0)
    meta_levers = {k: {"default": d, "min": lo, "max": hi, "unit": u, "description": desc}
                   for k, (d, lo, hi, u, desc) in levers.SECURITY_LEVERS.items()}
    (sec_out / "index.json").write_text(json.dumps({
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "levers": meta_levers, "seasons": levers.BLOCKADE_SEASONS, "damage_sites": levers.DAMAGE_SITES,
        "standby_units": levers.STANDBY_UNITS, "nuclear_plants": levers.NUCLEAR_PLANTS, "scenarios": rows,
        "bases": {k: v["label"] for k, v in levers.BASES.items() if any(r["base"] == k for r in rows)},
    }, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {len(rows)} energy-security cases to {sec_out.relative_to(ROOT)}")


def main():
    logging.disable(logging.WARNING)
    warnings.filterwarnings("ignore")
    repo = resolve_repo(Path(__file__).parent)
    out = ROOT / "docs" / "data"
    (out / "cases").mkdir(parents=True, exist_ok=True)

    index, details = [], {}
    setups = run_setups(repo)
    for nc in sorted((repo / "results").glob("*/networks/*.nc")):
        run = nc.parent.parent.name
        if run.startswith("_"):  # skip results/_archive
            continue
        summary, detail = export_case(repo, run, nc)
        summary["setup"] = setup_for_run(setups, run)
        detail["summary"] = summary
        details[summary["id"]] = detail
        (out / "cases" / f"{summary['id']}.json").write_text(
            json.dumps(detail, separators=(",", ":")), encoding="utf-8"
        )
        index.append(summary)
        flag = "OK  " if not summary["warnings"] else "WARN"
        text = "; ".join(describe_warning(w) for w in summary["warnings"])
        print(f"[{flag}] {summary['id']}: {text or 'no warnings'}")

    featured = repo / "results" / FEATURED_CASE.split("__")[0] / "networks" / (FEATURED_CASE.split("__")[1] + ".nc")
    export_catalog(repo, out)
    comparison = build_comparison(repo, featured)
    if comparison:
        (out / "comparison.json").write_text(json.dumps(comparison, indent=1), encoding="utf-8")
        print("wrote comparison.json (PyPSA-Earth default vs Taiwan data)")

    scenarios = build_scenarios(repo, index, details)
    (out / "scenarios.json").write_text(json.dumps(scenarios, indent=1), encoding="utf-8")
    print("wrote scenarios.json (" + ", ".join(f"{g}: {sum(r['available'] for r in rows)}/{len(rows)}"
                                              for g, rows in scenarios.items()) + ")")

    (out / "index.json").write_text(
        json.dumps(
            {"generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
             "featured": FEATURED_CASE if any(c["id"] == FEATURED_CASE for c in index) else None,
             "currency": CURRENCY,
             "setup": model_setup(repo),
             "cases": index},
            indent=1,
        ),
        encoding="utf-8",
    )
    print(f"wrote {len(index)} cases to {out.relative_to(ROOT)}")
    export_sandbox(repo, out)
    export_sector_draft(repo, out)
    export_sector_pathway(repo, out)
    export_security(repo, out)
    from export_model_data import export_model_data  # docs/model-data.html
    from export_grid_data import export_grid_data  # docs/grid.html
    from export_weather_re_data import export_weather_re_data  # docs/weather-re.html

    export_model_data(repo, out)
    export_grid_data(repo, out)
    export_weather_re_data(repo, out)
    # Cache busting: give each CSS/JS link a content hash, so browsers load changed files at once.
    from stamp_assets import stamp

    changed, _ = stamp(ROOT / "docs")
    print(f"stamped asset versions in {len(changed)} page(s)")


if __name__ == "__main__":
    main()
