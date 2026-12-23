"""
Solve one sandbox scenario: a base case plus a lever spec (see levers.py).

    python sandbox/run_scenario.py spec.json
    python sandbox/run_scenario.py --levers '{"add_offwind_GW": 10}'

Loads the base case's prepared network, applies the levers in memory, then
solves it with ``scripts/solve_network.py`` (its ``prepare_network`` and
``solve_network``, so load shedding, the CO2 constraint and the solver options
are exactly those of a Snakemake run). No Snakemake run and no intermediate
files are created.

Writes ``results/sandbox/<hash>/networks/<case>.nc``, ``spec.json`` next to
it, and the solver log to ``logs/sandbox/<hash>/solve_network/``. A spec that
has already been solved is not solved again (``--force`` overrides).

HiGHS only: the sandbox may later be triggered by a web service, and the
Gurobi licence does not cover that.
"""

import argparse
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pypsa
import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
from paths import MODEL_DIR, resolve  # noqa: E402

REPO = MODEL_DIR  # model outputs (networks/, results/, logs/) and scripts/
sys.path.insert(0, str(REPO / "scripts"))

from levers import (  # noqa: E402
    BASES, BLOCKADE_SEASONS, DAMAGE_SITES, NUCLEAR_NEW_SITE, NUCLEAR_PLANTS, STANDBY_UNITS, VARIANTS,
    base_path, describe, normalise, security, spec_hash,
)

SANDBOX = REPO / "results" / "sandbox"
NEW_BATTERY_HOURS = 4.0  # storage duration of added batteries
NUCLEAR_AVAILABILITY = 0.9  # constant p_max_pu for nuclear (outages and refuelling)


def _deep_update(base, extra):
    for k, v in extra.items():
        base[k] = _deep_update(base.get(k, {}), v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return base


def base_config(base):
    """The merged config the base run was solved with."""
    cfg = {}
    for rel in BASES[base]["configs"]:
        cfg = _deep_update(cfg, yaml.safe_load(resolve(rel).read_text(encoding="utf-8")))
    return _deep_update(cfg, BASES[base]["overrides"])


def emissions_t(n):
    """CO2 in t, counted as the CO2Limit constraint does (fuel use x carrier emissions)."""
    w = n.snapshot_weightings.generators
    fuel = n.generators_t.p.mul(w, axis=0).sum() / n.generators.efficiency
    return float((fuel * n.generators.carrier.map(n.carriers.co2_emissions).fillna(0)).sum())


def _share(weights, total):
    weights = weights.clip(lower=0)
    if weights.sum() <= 0:
        raise ValueError("nothing to spread the addition over")
    return weights / weights.sum() * total


def _peak_load_by_bus(n):
    load = n.loads_t.p_set.T.groupby(n.loads.bus).sum().T
    return load.max().reindex(n.buses.index, fill_value=0.0)


def _nearest_bus(n, lat, lon):
    d = (n.buses.x - lon) ** 2 + (n.buses.y - lat) ** 2
    return d.idxmin()


def add_renewables(n, carriers, total_mw, record):
    """Raise p_nom of existing renewable generators, in proportion to remaining potential."""
    gens = n.generators[n.generators.carrier.isin(carriers)]
    headroom = (gens.p_nom_max - gens.p_nom).replace(np.inf, np.nan).fillna(0)
    if total_mw > headroom.sum() + 1e-6:
        raise ValueError(f"{carriers}: {total_mw:.0f} MW exceeds the remaining potential of {headroom.sum():.0f} MW")
    add = _share(headroom, total_mw)
    n.generators.loc[add.index, "p_nom"] += add
    record.update({f"{g}": round(v, 1) for g, v in add.items() if v > 0})


def add_ccgt(n, total_mw, record):
    """New CCGT units by bus, in proportion to peak demand; costs of the existing CCGT fleet."""
    ref = n.generators[n.generators.carrier == "CCGT"]
    add = _share(_peak_load_by_bus(n), total_mw)
    for bus, mw in add.items():
        if mw <= 0:
            continue
        name = f"{bus} CCGT sandbox"
        n.add("Generator", name, bus=bus, carrier="CCGT", p_nom=mw,
              marginal_cost=ref.marginal_cost.mean(), efficiency=ref.efficiency.mean())
        record[name] = round(mw, 1)


def add_battery(n, total_mw, costs, record):
    """New batteries by bus, in proportion to peak demand.

    Charge and discharge efficiency are technology-data's inverter efficiency
    (0.96 each way). The existing battery in the base network has 1.0, which
    would make new batteries lossless.
    """
    eff = costs.at["battery inverter", "efficiency"]
    add = _share(_peak_load_by_bus(n), total_mw)
    for bus, mw in add.items():
        if mw <= 0:
            continue
        name = f"{bus} battery sandbox"
        n.add("StorageUnit", name, bus=bus, carrier="battery", p_nom=mw, max_hours=NEW_BATTERY_HOURS,
              efficiency_store=eff, efficiency_dispatch=eff, cyclic_state_of_charge=True)
        record[name] = round(mw, 1)


def add_nuclear(n, name, mw, lat, lon, costs, record):
    bus = _nearest_bus(n, lat, lon)
    gen = f"{bus} nuclear {name}"
    n.add("Generator", gen, bus=bus, carrier="nuclear", p_nom=mw, p_max_pu=NUCLEAR_AVAILABILITY,
          marginal_cost=costs.at["nuclear", "marginal_cost"], efficiency=costs.at["nuclear", "efficiency"])
    record[gen] = mw


def remove_capacity(n, component, carriers, total_mw, record):
    """Remove existing capacity: every unit of these carriers scaled down by the same share.

    A removal larger than what exists (the lever bounds are rounded to the slider
    step) removes all of it. Returns the MW actually removed.
    """
    df = getattr(n, component)
    i = df.index[df.carrier.isin(carriers)]
    existing = float(df.loc[i, "p_nom"].sum())
    removed = min(total_mw, existing)
    if existing > 0:
        df.loc[i, "p_nom"] *= 1 - removed / existing
    record["+".join(carriers)] = round(removed, 1)
    return removed


def scale_fuel_price(n, carriers, mult, vom):
    """Multiply the fuel part of the marginal cost: VOM + mult * (marginal_cost - VOM)."""
    i = n.generators.index[n.generators.carrier.isin(carriers)]
    mc = n.generators.loc[i, "marginal_cost"]
    v = n.generators.loc[i, "carrier"].map(vom)
    n.generators.loc[i, "marginal_cost"] = v + mult * (mc - v)


def apply_levers(n, spec, base_emissions):
    """Apply a normalised spec to the prepared network in place. Returns what was changed."""
    lv = spec["levers"]
    costs = pd.read_csv(base_path(REPO, spec["base"], "costs"), index_col=0)
    applied = {}

    if lv["demand_scale"] != 1.0:
        n.loads_t.p_set *= lv["demand_scale"]
    if lv["line_rating"] != 0.7:
        n.lines["s_max_pu"] = lv["line_rating"]
    if lv["coal_retire_frac"] > 0:
        i = n.generators.index[n.generators.carrier == "coal"]
        applied["coal_retired_MW"] = round(float(n.generators.loc[i, "p_nom"].sum() * lv["coal_retire_frac"]), 1)
        n.generators.loc[i, "p_nom"] *= 1 - lv["coal_retire_frac"]

    # Negative capacity levers remove existing capacity (before anything is added).
    removed = {}
    for lever, component, carriers in [("add_solar_GW", "generators", ["solar"]),
                                       ("add_onwind_GW", "generators", ["onwind"]),
                                       ("add_offwind_GW", "generators", ["offwind-ac", "offwind-dc"]),
                                       ("add_ccgt_GW", "generators", ["CCGT"]),
                                       ("add_battery_GW", "storage_units", ["battery"])]:
        if lv[lever] < 0:
            remove_capacity(n, component, carriers, -lv[lever] * 1e3, removed)
    if removed:
        applied["removed_MW"] = removed

    added = {}
    for lever, carriers in [("add_solar_GW", ["solar"]), ("add_onwind_GW", ["onwind"]),
                            ("add_offwind_GW", ["offwind-ac", "offwind-dc"])]:
        if lv[lever] > 0:
            add_renewables(n, carriers, lv[lever] * 1e3, added)
    if lv["add_ccgt_GW"] > 0:
        add_ccgt(n, lv["add_ccgt_GW"] * 1e3, added)
    if lv["add_battery_GW"] > 0:
        add_battery(n, lv["add_battery_GW"] * 1e3, costs, added)
    for plant in lv["nuclear_restart"]:
        p = NUCLEAR_PLANTS[plant]
        add_nuclear(n, plant, p["MW"], p["lat"], p["lon"], costs, added)
    if lv["add_nuclear_new_GW"] > 0:
        add_nuclear(n, "new", lv["add_nuclear_new_GW"] * 1e3, NUCLEAR_NEW_SITE["lat"], NUCLEAR_NEW_SITE["lon"],
                    costs, added)
    applied["added_MW"] = added

    vom = costs["VOM"]
    if lv["gas_price_mult"] != 1.0:
        scale_fuel_price(n, ["CCGT", "OCGT"], lv["gas_price_mult"], vom)
    if lv["coal_price_mult"] != 1.0:
        scale_fuel_price(n, ["coal"], lv["coal_price_mult"], vom)
    if lv["co2_cap_frac"] is not None:
        cap = lv["co2_cap_frac"] * base_emissions
        n.global_constraints.at["CO2Limit", "constant"] = cap
        applied["co2_cap_t"] = round(cap)
    return applied


# ---------- Energy security: blockade window, fuel stocks, damage, restarts ----------
FUELS = {"gas": ["CCGT", "OCGT"], "coal": ["coal"], "oil": ["oil"]}
STOCK_KEYS = {"gas": ("lng_stock_days", "lng_import_frac"), "coal": ("coal_stock_days", "coal_import_frac"),
              "oil": ("oil_stock_days", "oil_import_frac")}


def fuel_use_per_day(n, snapshots=None):
    """Average daily fuel use of the power plants (MWh of fuel per day) in a solved network,
    over the whole year or over the given snapshots."""
    w = n.snapshot_weightings.generators
    p = n.generators_t.p
    if snapshots is not None:
        w, p = w.loc[snapshots], p.loc[snapshots]
    days = w.sum() / 24
    fuel = p.mul(w, axis=0).sum() / n.generators.efficiency
    return {f: float(fuel[n.generators.index[n.generators.carrier.isin(c)]].sum() / days) for f, c in FUELS.items()}


def apply_security(n, spec, base_solved, costs):
    """Rationing, damage, restarts and, for a blockade window, fuel stocks and limited imports.

    Stocks are "stock days x the power plants' average daily fuel use over the year"; imports are a
    share of the base case's fuel use in the same window, so 100% imports reproduces normal operation.
    """
    sec = security(spec)
    applied = {}
    if sec["rationing_frac"] > 0:
        n.loads_t.p_set *= 1 - sec["rationing_frac"]

    for site in sec["damage"]:
        d = DAMAGE_SITES[site]
        if "lng_region_outage" in d or "gas_corridor_cut" in d:
            # Applied inside the blockade fuel network builder below (requires regional LNG topology).
            applied[f"damage {site}"] = {k: v for k, v in d.items() if k in ("lng_region_outage", "gas_corridor_cut")}
            continue
        bus = _nearest_bus(n, d["lat"], d["lon"])
        if "line_factor" in d:
            i = n.lines.index[(n.lines.bus0 == bus) | (n.lines.bus1 == bus)]
            n.lines.loc[i, "s_nom"] *= d["line_factor"]
            applied[f"damage {site}"] = {"bus": bus, "lines": list(i)}
            continue
        lost = {}
        for carrier, mw in d["remove_MW"].items():
            i = n.generators.index[(n.generators.bus == bus) & (n.generators.carrier == carrier)]
            have = float(n.generators.loc[i, "p_nom"].sum())
            cut = min(mw, have)
            if have > 0:
                n.generators.loc[i, "p_nom"] *= 1 - cut / have
            lost[carrier] = round(cut, 1)
        applied[f"damage {site}"] = {"bus": bus, "removed_MW": lost}

    ref = n.generators[n.generators.carrier == "coal"]
    for unit in sec["standby_restart"]:
        u = STANDBY_UNITS[unit]
        bus = _nearest_bus(n, u["lat"], u["lon"])
        n.add("Generator", f"{bus} coal standby {unit}", bus=bus, carrier="coal", p_nom=u["MW"],
              marginal_cost=ref.marginal_cost.mean(), efficiency=ref.efficiency.mean())
        applied[f"restart {unit}"] = {"bus": bus, "MW": u["MW"]}

    days = sec["blockade_days"]
    if not days:
        return applied
    # Solve only the blockade window, at the base time step.
    step_h = float(n.snapshot_weightings.generators.iloc[0])
    start = pd.Timestamp(BLOCKADE_SEASONS[sec["blockade_season"]])
    window = n.snapshots[(n.snapshots >= start) & (n.snapshots < start + pd.Timedelta(days=days))]
    n.set_snapshots(window)
    n.snapshot_weightings.loc[:, :] = step_h
    year_use = fuel_use_per_day(base_solved)
    window_use = fuel_use_per_day(base_solved, window)

    vom = costs["VOM"]
    stocks = {}
    reg_gas_outages = {DAMAGE_SITES[s]["lng_region_outage"]
                       for s in sec["damage"] if "lng_region_outage" in DAMAGE_SITES[s]}
    cut_north_gas = any("gas_corridor_cut" in DAMAGE_SITES[s] for s in sec["damage"])
    regional_gas = (bool(reg_gas_outages) or cut_north_gas)

    def _gas_region(bus_name):
        y = float(n.buses.at[bus_name, "y"])
        if y >= 24.65:
            return "north"
        if y >= 23.50:
            return "central"
        return "south"

    for fuel, carriers in FUELS.items():
        gens = n.generators[n.generators.carrier.isin(carriers)]
        if gens.empty:
            continue
        days_key, import_key = STOCK_KEYS[fuel]
        # Fuel price per MWh of fuel, as in the generators' marginal cost (after any price levers).
        fuel_price = float(((gens.marginal_cost - gens.carrier.map(vom)) * gens.efficiency).mean())
        stock = sec[days_key] * year_use[fuel]
        imp = sec[import_key] * window_use[fuel] / 24

        if fuel == "gas" and regional_gas:
            # Regional LNG model: Yongan (South 58%), Taichung (Central 28%), Guantang (North 14%).
            shares = {"south": 0.58, "central": 0.28, "north": 0.14}
            for c in ("gas fuel", "gas stock"):
                if c not in n.carriers.index:
                    n.add("Carrier", c)
            for reg in ("south", "central", "north"):
                fbus, sbus = f"TW gas_{reg} fuel", f"TW gas_{reg} stock"
                n.add("Bus", fbus, carrier="gas fuel", x=n.buses.x.mean(), y=n.buses.y.mean())
                n.add("Bus", sbus, carrier="gas stock", x=n.buses.x.mean(), y=n.buses.y.mean())
                avail_sh = 0.0 if reg in reg_gas_outages else shares[reg]
                r_stock = stock * avail_sh
                r_imp = imp * avail_sh
                n.add("Store", sbus, bus=sbus, carrier="gas stock", e_nom=r_stock, e_initial=r_stock, e_cyclic=False)
                n.add("Link", f"{sbus} withdrawal", bus0=sbus, bus1=fbus, carrier="gas stock",
                      p_nom=max(r_stock, 0.0), marginal_cost=fuel_price)
                n.add("Generator", f"TW gas_{reg} imports", bus=fbus, carrier="gas fuel", p_nom=max(r_imp, 0.0),
                      marginal_cost=fuel_price)
                stocks[f"gas_{reg}"] = {"share": shares[reg], "available": avail_sh > 0,
                                        "stock_MWh": round(r_stock), "imports_MW": round(r_imp, 1)}
            # North-South figure-8 gas trunk pipeline (South <-> Central always intact; Central <-> North cut if damaged).
            pipe_cap = max(float(year_use["gas"] / 24.0 * 1.5), 1.0)
            for a, b, cap in (("south", "central", pipe_cap), ("central", "south", pipe_cap),
                              ("central", "north", 0.0 if cut_north_gas else pipe_cap),
                              ("north", "central", 0.0 if cut_north_gas else pipe_cap)):
                n.add("Link", f"TW gas pipe {a}->{b}", bus0=f"TW gas_{a} fuel", bus1=f"TW gas_{b} fuel",
                      carrier="gas fuel", p_nom=cap, efficiency=1.0, marginal_cost=0.0)
            for g, r in gens.iterrows():
                reg = _gas_region(r.bus)
                n.add("Link", f"{g} (fuel)", bus0=f"TW gas_{reg} fuel", bus1=r.bus, carrier=r.carrier,
                      p_nom=r.p_nom / r.efficiency, efficiency=r.efficiency,
                      marginal_cost=vom.get(r.carrier, 0) * r.efficiency)
            n.mremove("Generator", gens.index)
            continue

        fbus, sbus = f"TW {fuel} fuel", f"TW {fuel} stock"
        for b, c in ((fbus, f"{fuel} fuel"), (sbus, f"{fuel} stock")):
            if c not in n.carriers.index:
                n.add("Carrier", c)
            n.add("Bus", b, carrier=c, x=n.buses.x.mean(), y=n.buses.y.mean())
        # Plants draw fuel from the national fuel bus (link rated on its fuel side).
        for g, r in gens.iterrows():
            n.add("Link", f"{g} (fuel)", bus0=fbus, bus1=r.bus, carrier=r.carrier, p_nom=r.p_nom / r.efficiency,
                  efficiency=r.efficiency, marginal_cost=vom.get(r.carrier, 0) * r.efficiency)
        n.mremove("Generator", gens.index)
        # Stock: a store that can only be drawn down (one-way link to the fuel bus).
        n.add("Store", f"TW {fuel} stock", bus=sbus, carrier=f"{fuel} stock", e_nom=stock, e_initial=stock,
              e_cyclic=False)
        n.add("Link", f"TW {fuel} stock withdrawal", bus0=sbus, bus1=fbus, carrier=f"{fuel} stock",
              p_nom=max(stock, 1.0), marginal_cost=fuel_price)
        # Imports: a share of the normal fuel use in this window, spread evenly.
        n.add("Generator", f"TW {fuel} imports", bus=fbus, carrier=f"{fuel} fuel", p_nom=max(imp, 0.0),
              marginal_cost=fuel_price)
        stocks[fuel] = {"stock_MWh": round(stock), "imports_MW": round(imp, 1), "fuel_price": round(fuel_price, 2),
                        "normal_use_MWh_per_day": round(year_use[fuel]),
                        "window_use_MWh_per_day": round(window_use[fuel])}
    applied["blockade"] = {"days": days, "start": str(start.date()), "snapshots": len(window), "fuels": stocks}
    return applied


def load_solve_module(cfg, opts):
    """Import scripts/solve_network.py and give it the globals it reads from Snakemake."""
    import solve_network as sn

    sn.snakemake = SimpleNamespace(config=cfg, params=SimpleNamespace(policy_config=cfg["policy_config"],
                                                                      solving=cfg["solving"]))
    sn.opts = opts
    return sn


def run(spec, force=False):
    norm = normalise(spec)
    key = spec_hash(norm)
    b = BASES[norm["base"]]
    out_dir = SANDBOX / key
    nc = out_dir / "networks" / f"{b['case']}.nc"
    # spec.json is written last, so a solve that was interrupted is not taken as cached.
    if nc.exists() and (out_dir / "spec.json").exists() and not force:
        print(f"[cached] {key}: {describe(norm)}")
        return key, nc

    cfg = base_config(norm["base"])
    if cfg.get("augmented_line_connection", {}).get("add_to_snakefile"):
        raise NotImplementedError("augmented_line_connection is set in solve_network.py's main block only")
    opts = b["case"].split("_")[-1].split("-")  # e.g. ["Co2L", "4H"], as the {opts} wildcard
    sn = load_solve_module(cfg, opts)

    # A CO2 cap is a fraction of the central base case's emissions, the same absolute cap in every variant.
    base_solved = pypsa.Network(str(REPO / b["solved"]))
    base_emissions = emissions_t(base_solved)
    variant = VARIANTS[norm.get("variant", "central")]
    prepared = (REPO / b["weather_variants"][variant["weather"]] if "weather" in variant
                else base_path(REPO, norm["base"], "prepared"))
    if not prepared.exists():
        raise FileNotFoundError(f"{prepared} is missing: run its Snakemake scenario first")
    n = pypsa.Network(str(prepared))
    effective = norm
    if "mult" in variant:  # fuel prices and demand scaled on top of the scenario's own levers
        effective = {**norm, "levers": {**norm["levers"], **{
            k: norm["levers"][k] * variant["mult"] for k in ("gas_price_mult", "coal_price_mult", "demand_scale")}}}
    if "hydro_cf_scale" in variant:
        sc = float(variant["hydro_cf_scale"])
        ror_i = n.generators.index[n.generators.carrier == "ror"].intersection(n.generators_t.p_max_pu.columns)
        if len(ror_i):
            n.generators_t.p_max_pu.loc[:, ror_i] = (n.generators_t.p_max_pu[ror_i] * sc).clip(upper=1.0)
        hy_i = n.storage_units.index[n.storage_units.carrier == "hydro"].intersection(n.storage_units_t.inflow.columns)
        if len(hy_i):
            n.storage_units_t.inflow.loc[:, hy_i] *= sc
    if "onwind_cf_scale" in variant:
        sc = float(variant["onwind_cf_scale"])
        onw_i = n.generators.index[n.generators.carrier == "onwind"].intersection(n.generators_t.p_max_pu.columns)
        if len(onw_i):
            n.generators_t.p_max_pu.loc[:, onw_i] = (n.generators_t.p_max_pu[onw_i] * sc).clip(upper=1.0)
    applied = apply_levers(n, effective, base_emissions)
    applied.update(apply_security(n, effective, base_solved, pd.read_csv(base_path(REPO, norm["base"], "costs"), index_col=0)))

    log_dir = REPO / "logs" / "sandbox" / key / "solve_network"
    log_dir.mkdir(parents=True, exist_ok=True)
    n = sn.prepare_network(n, cfg["solving"]["options"], config=cfg["solving"]["options"])
    t0 = time.perf_counter()
    n = sn.solve_network(n, config=cfg, solving=cfg["solving"], log_fn=str(log_dir / f"{b['case']}_solver.log"))
    wall = time.perf_counter() - t0

    nc.parent.mkdir(parents=True, exist_ok=True)
    n.export_to_netcdf(str(nc))
    meta = {"hash": key, "label": (spec or {}).get("label") or describe(norm), "spec": norm, "applied": applied,
            "variant": norm.get("variant", "central"), "prepared": str(prepared.relative_to(REPO)).replace("\\", "/"),
            "base_run": b["run"], "base_emissions_t": round(base_emissions), "objective": n.objective,
            "solve_wall_s": round(wall, 2), "solver": cfg["solving"]["solver"]["name"],
            "solved": time.strftime("%Y-%m-%d %H:%M:%S")}
    (out_dir / "spec.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"[solved] {key}: {meta['label']} | objective {n.objective:.6e} | {wall:.1f} s")
    return key, nc


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("spec", nargs="?", help="spec JSON file")
    ap.add_argument("--levers", help="levers as a JSON object (instead of a file)")
    ap.add_argument("--base", default="today")
    ap.add_argument("--force", action="store_true", help="solve again even if cached")
    a = ap.parse_args()
    if a.spec:
        spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    else:
        spec = {"base": a.base, "levers": json.loads(a.levers) if a.levers else {}}
    run(spec, force=a.force)


if __name__ == "__main__":
    main()
