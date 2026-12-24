# Taiwan's 2050 net-zero pathway in PyPSA-Earth

The sector-coupled pathway (`sector_path_2050.yaml`) reaches net zero in 2050 mostly with new
nuclear (about 41 GW). Taiwan's official pathway has no nuclear. It relies on options that
PyPSA-Earth's sector model lacks. This note records how this fork adds those options and how
the official pathway is run. The website summary is the "model gaps" panel on
`docs/sector-draft.html`.

## Official targets used

All figures come from the approved key-strategy action plans (核定本, April 2023), which are
downloaded to `data/official/` and registered in `data/sources.csv`.

| Item | 2050 target | Source (PDF page) | In the model |
| --- | --- | --- | --- |
| Power mix | renewables 60–70%, hydrogen 9–12%, thermal with carbon capture 20–27% | power system and storage plan, p. 3, quoting the NDC pathway (2022) | `official_mix` only |
| Offshore wind | 40–55 GW, moving toward floating | wind/solar plan, p. 10 | total bound, 2050 |
| Solar | 40–80 GW (50–100 TWh/yr) | wind/solar plan, p. 15 | total bound, 2050 |
| Geothermal | 3–6.2 GW | forward-energy plan, p. 6 | total bound, 2050 (max in every year) |
| Biomass, ocean | 1.4–1.8 GW, 1.3–7.5 GW | forward-energy plan, p. 6 | not bounded; ocean not modelled |
| Hydrogen | imported as well as domestic (liquid hydrogen by ship) | hydrogen plan, pp. 5, 8 | imports at a fixed price |
| Ammonia | 800 MW coal–ammonia co-firing by 2030 (KPI) | hydrogen plan, p. 6 | imports; cracked to hydrogen |
| Storage | batteries 5.5 GW by 2030; later targets to be set | power system and storage plan, p. 15 | not bounded |
| Road transport | 100% electric new cars and scooters in 2040 | EV plan, p. 22 | as in `sector_path_2050.yaml` |
| CO₂ storage | 2030 CCUS 1.7–4.6 Mt/yr; no 2050 volume in the plan's text | CCUS plan, p. 19 | 40 Mt/yr as before, still to verify |
| Nuclear | none | NDC pathway | new nuclear capped at 0 |

## What the fork adds

In `scripts/prepare_sector_network.py`, `add_taiwan_power_options` reads `sector.taiwan_power`.
Every option can be built at every node.

- **`CCGT CC`** is a stand-alone gas combined cycle with post-combustion capture. It uses the CCGT row
  of the cost file with NETL's ratios for an H-class NGCC with 95% capture (Baseline Rev. 4a):
  - investment × 2.041 (1,980 vs 970 $/kW);
  - efficiency × 0.885 (54.0% vs 61.0% LHV).

  95% of the CO₂ goes to the CO₂ store, which shares the 40 Mt/yr limit with direct air capture
  and industry. The other 5% goes to the atmosphere.
- **`H2 CCGT`** is a hydrogen-fired combined cycle at the CCGT cost and efficiency. Until now the only
  hydrogen-to-power option was fuel cells, with a 10-year life.
- **`NH3 import`** brings in ammonia at a fixed landed price, 100 €/MWh LHV (to verify). The existing
  ammonia cracker can turn it into hydrogen.
- **`NH3 CCGT`** is ammonia-fired power. It is optional and off, because no sourced efficiency was
  found.
- Hydrogen imports (`sector.hydrogen_import`, already added for sensitivity C) cost 90 €/MWh
  (to verify).

In `scripts/solve_network.py`:

- `solving.options.capacity_total_MW` bounds the total capacity of a group of carriers.
  - Bounds are `min` and `max`, either in MW or as `{planning horizon: MW}`.
  - Earlier horizons' builds count towards the total.
  - Links count their electric output.
- `solving.options.generation_share` bounds each group's share of annual generation, by horizon.
  The shares are of the groups' combined generation.

## Runs

Both runs reuse sensitivity D's electricity network, which has floating offshore wind and
geothermal:

```bash
B="--configfile config/config_tw_test2_highs.yaml config/scenarios/sector_path_2050.yaml config/scenarios/sector_path_2050_D_float_geothermal.yaml"
S=config/scenarios
python -m snakemake -j 1 solve_sector_networks_myopic $B $S/sector_path_2050_official.yaml $S/solver_gurobi_local.yaml --rerun-triggers mtime
python -m snakemake -j 1 solve_sector_networks_myopic $B $S/sector_path_2050_official.yaml $S/sector_path_2050_official_mix.yaml $S/solver_gurobi_local.yaml --rerun-triggers mtime
```

- **official** (`sector_path_2050_official.yaml`): the official options and 2050 capacity ranges, no
  new nuclear, least cost otherwise.
- **official_mix** (`+ sector_path_2050_official_mix.yaml`): the same, plus the official 2050 power
  mix as generation-share bounds.
- **official_hi** (`+ sector_path_2050_official_highprice.yaml`): official options with hydrogen at
  150 €/MWh and ammonia at 125 €/MWh.

Each run takes about 12 minutes (3 horizons, daily steps, Gurobi). The exporter lists them as
`official`, `official_mix` and `official_hi` on the draft page (`?pathway=official`).

## First results (2050, daily steps, 2026-09-26)

| 2050 | Central (nuclear) | official | official_mix | official_hi |
| --- | --- | --- | --- | --- |
| System cost (bn €/yr) | 65.5 | 58.2 | 70.0 | 75.1 |
| New nuclear (GW) | 41.4 | 0 | 0 | 0 |
| Offshore / onshore wind (GW) | – | 55 / 17 | 40 / 15 | 55 / 43 |
| Solar incl. rooftop (GW) | 106 | 80 | 80 | 80 |
| Gas with carbon capture (GW) | – | 0 | 11.4 | 0 |
| Hydrogen turbines (GW) | – | 27.6 | 10.2 | 27.1 |
| Hydrogen imported (TWh) | 0 | 315 | 436 | 265 |
| of which to synthetic fuels / turbines (TWh) | – | 183 / 143 | 349 / 82 | 155 / 126 |
| Ammonia imported (TWh) | – | 0 | 0 | 0 |
| Demand not met (TWh) | 0 | 0 | 0 | 0 |

The rows for hydrogen use count total hydrogen input, domestic and imported.

- **Feasibility:** with the official options, net zero in 2050 is reached without new nuclear and
  without unmet demand, as averages over 4 or 24 hours. By the hour, a simple check finds 2.4 to 12.9 GW missing on a calm summer evening ([issue 1](https://github.com/BartonChenTW/taiwan-energy-model/issues/1)). Sensitivity A had no imports and no gas with capture, and left 215 TWh unmet.
- **Imported hydrogen** is 8–13 Mt a year. Most of it becomes synthetic liquid fuels
  (Fischer-Tropsch) for industry feedstock, aviation and shipping; the rest goes to hydrogen
  turbines.
  - The no-nuclear route is cheaper than the nuclear one only with hydrogen landed at about
    90 €/MWh.
  - At 150 €/MWh it costs about €10 bn a year more, and imports still reach 265 TWh.
- **Ammonia** is never imported: after cracking losses, it costs more than hydrogen at these prices.
- **Gas with carbon capture** is built only when the official mix forces 20% thermal power. The
  official mix costs about €12 bn a year more than the least-cost choice within the same options.
- **Offshore wind** sits at the plan's 55 GW maximum whenever imports are dear.

A first version of `generation_share` also counted the coal and oil fuel-supply generators as
power. Their carrier names match those of power plants, which let renewables exceed 70%. It now
counts only output into electricity buses, and the 2050 step of official_mix was re-solved.

## All imports and the price sweep (2026-09-26)

The hydrogen-only runs could import nothing but hydrogen. The fork now also imports synthetic oil
and methane: `sector.taiwan_power.efuel_import_price_EUR_per_MWh`, a link from `co2 atmosphere` to
the oil or gas bus, so the fuel is carbon-neutral. Ammonia turbines (`NH3 CCGT`, efficiency
× 0.95, to verify) are also switched on.

Prices come from one basis, Hampp et al. (2023): 2050 costs delivered by ship to Germany.

| Carrier | Price (€/MWh) |
| --- | --- |
| Hydrogen | 90 |
| Ammonia | 80 |
| Synthetic oil | 120 |
| Synthetic methane | 90 |

Overlays: `sector_path_2050_official_imports.yaml`, plus `_x075`, `_x150` and `_nuc*`. The `_nuc*`
overlays allow new nuclear with no cap. The six runs took about 45 minutes, seeded with the
official run's sector resources.

| 2050, all import prices × | 0.75 | 1 | 1.5 |
| --- | --- | --- | --- |
| No new nuclear: cost (bn €/yr) | 41.2 | 49.1 | 63.0 |
| Nuclear allowed: cost (bn €/yr) | 41.2 | 49.1 | 60.5 |
| New nuclear built (GW) | 0 | 0 | 16.7 |
| Imports without nuclear (TWh) | 343 | 310 | 278 |
| Imports with nuclear allowed (TWh) | 343 | 310 | 171 |

- **Imports at ×1** (310 TWh a year):
  - synthetic methane 120 TWh;
  - ammonia 93 TWh, all of it burned in ammonia turbines;
  - synthetic oil 92 TWh;
  - hydrogen 4 TWh.

  The earlier 300–440 TWh of imported *hydrogen* came from hydrogen being the only importable
  carrier. The amount of imported energy is the robust part.
- **Nuclear:** it is not built at ×0.75 or ×1, even when allowed. At ×1.5 it saves €2.5 bn a year
  (4%) and cuts imports by 107 TWh. For Taiwan the nuclear question is about import dependence
  (blockade exposure), not cost.
- **Price basis:** prices are for delivery to Germany. Distances from Australia or the Middle East
  to Taiwan are shorter than Argentina to Germany, but the study's exporters and costs of capital
  are European assumptions.

## Taiwan's renewable costs (2026-09-27)

The runs so far priced technologies with PyPSA's technology-data, mostly European figures.
Taiwan's official figures are far higher: the MOEA feed-in tariff parameters in
`data/taiwan_cost_benchmarks.csv`, compared on the website's Model data page.

`config/scenarios/sector_path_2050_taiwan_costs.yaml` scales PyPSA's investment rows by
Taiwan/PyPSA (cost year 2030). A new fork option, `costs.investment_factor`, does the scaling and
keeps technology-data's decline to 2050. The overlay also sets Taiwan's O&M shares.

| Technology | Investment factor |
| --- | --- |
| Utility-scale solar | ×2.74 |
| Rooftop solar | ×1.43 |
| Onshore wind | ×1.02 |
| Offshore wind | ×2.44 |
| Floating offshore wind (assumed like fixed) | ×2.44 |
| Geothermal | ×1.58 |
| Small hydro | ×1.33 |

The model's 7% discount rate is kept. The electricity network is rebuilt with these costs
(run `tw_path2050_D_twcost_w2013_6b`); its regions and grid are identical to pathway D.

| 2050, official options, all imports | PyPSA costs | Taiwan costs | Taiwan costs, nuclear allowed |
| --- | --- | --- | --- |
| System cost (bn €/yr) | 49.1 | 64.3 | 64.0 |
| New nuclear (GW) | 0 | 0 | 6.7 |
| Wind / solar (GW) | 61 / 80 | 57 / 80 | 57 / 80 |
| Imports (TWh) | 310 | 379 | 315 |
| of which ammonia (TWh) | 93 | 125 | 63 |

- **Cost:** Taiwan's cost level raises the 2050 system cost by 31%.
- **Mix:** wind falls slightly. Solar stays at the plan's 80 GW maximum. More ammonia and synthetic
  methane is imported.
- **Nuclear:** it now enters when allowed, but only just: 6.7 GW for a saving of €0.3 bn a year
  (0.5%). It mostly replaces imported ammonia burned for power.
- **Conclusion:** nuclear remains close to break-even, and the main difference between the routes is
  still import dependence.
- **Caveat:** Taiwan's tariffs also include grid connection and developer margins, and are nominal
  NT$ of 2026 (EUR 2020 for PyPSA), so this is an upper estimate of the cost gap.

## 4-hour time steps (2026-09-27)

Daily steps average out the solar day, so they undervalue batteries and overstate what solar can
do. The three import runs were rerun with 4-hour steps: `sopts: ["4h"]`, with the overlays
`sector_4h_official_imp.yaml`, `_twcost.yaml` and `_twcost_nuc.yaml`. Each run layers last on its
daily-step overlays and writes to `tw_sector_path2050_4h_<id>`. The three runs took about 21 minutes each with Gurobi.

| 2050 | Official, all imports | Taiwan costs | Taiwan costs, nuclear allowed |
| --- | --- | --- | --- |
| System cost (bn €/yr), daily → 4-hour | 49.1 → 48.7 | 64.3 → 64.5 | 64.0 → 64.3 |
| New nuclear (GW) | 0 → 0 | 0 → 0 | 6.7 → 5.5 |
| Imports (TWh) | 310 → 318 | 379 → 384 | 315 → 331 |
| Battery (GWh) | 5 → 50 | 5 → 33 | 5 → 36 |

- **Main result:** the conclusions hold. Costs change by less than 1% and imports by 2-5%.
- **Batteries:** they grow about tenfold, carrying solar power into the night.
- **Nuclear:** allowed nuclear shrinks a little (5.5 GW), so it is still near break-even.
- **Earlier years cost more with 4-hour steps:** for official_imp, 2030 costs 11.1 instead of
  10.4 bn € (+6%), and 2040 costs 14.1 instead of 12.1 bn € (+16%). The 4-hour steps see the evening
  peak after sunset, which daily steps average away. The effect is largest in 2040, when solar is
  large but storage is still small. By 2050 batteries close the gap.

## 2050 CO₂ & Electricity Shadow Price Diagnostics (2026-11-24)

Every 2050 `×1` import-price run (`official_imp`, `official_imp_nuc`, `official_imp_twcost`, and 4-hour steps) reports `-CO2Limit.mu = 467 €/tCO₂`. Inspecting `postnetworks/*2050*.nc` confirms this is a structural linear-program dual identity rather than an exporter bug:
- Carbon-neutral `synthetic oil import` links draw from `co2 atmosphere` to `oil` at `120 €/MWh` with `0.2571 tCO₂/MWh`, displacing fossil oil (`~0.01 €/MWh`) on the margin and pinning the economy-wide CO₂ price at `(120 - 0.01) / 0.2571 = 466.7 €/tCO₂`.
- At `0.75×` import prices (`90 €/MWh` oil), the dual drops proportionally to `350 €/t`; at `1.5×` (`180 €/MWh`), it rises to `700 €/t`; in H₂/NH₃-only `official` (`647 €/t`) and `official_hi` (`987 €/t`), domestic Fischer-Tropsch sets a higher marginal abatement cost.
- `viewer/export_dashboard_data.py` now also exports `co2_stored_price_EUR_t` (`392–470 €/tCO₂`, showing the `~75 €/t` geological storage rent when the 40 Mt/yr limit binds) and demand-weighted `elec_price_EUR_MWh` (`100.9 €/MWh` in `official_imp` vs. `116.9 €/MWh` with Taiwan RE costs vs. `106.2 €/MWh` when nuclear is allowed).

## Still open

- The 2050 CO₂ storage volume: 40 Mt/yr comes from a search summary and is not in the CCUS plan's
  text.
- The 2050 electricity demand of the official pathway. The model uses its own demand
  (+2.5%/yr for electricity and electronics).
- Import prices: the sweep (×0.75 to ×1.5) is done, but the Hampp et al. prices are for delivery to
  Germany; prices for delivery to Taiwan are still needed.
- Retrofitting existing gas and coal plants with capture. Only new CCGT CC is offered.
- Energy security of the import-based route. Imported hydrogen and ammonia raise blockade
  exposure; this should be compared with the nuclear route on the energy-security page. The method
  is designed in `notes/BLOCKADE_2050_DESIGN.md` and waits for four decisions.
- Methanol imports: the model has no methanol bus for Taiwan's demand.
