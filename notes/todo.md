# this is the TODO list for PyPSA-Earth/Taiwan

aim:
 - stage 1: make the PyPSA-Earth/Taiwan runable for today's (2025) energy system, and make sure the results make sense
 - stage 2: vistulise the key/all of input/output data of today's model
 - stage 3: implement updated/customised input data
 - stage 4: run/test future scenarios

Framework:
 - test the model with predefined config files (under config/), from simple to complicated
 - a review ipynb (`viewer/simulation_viewer.ipynb`) is defined
 - a raw input viewer ipynb (`viewer/raw_input_viewer.ipynb`) is defined

Simulation runs: see SIMULATION_TABLE.md

Rule:
 - new finding or key changes are logged in 'log.md'



## Future work (open items, collected 2026-09-27)

Everything still open, in one place. Details are in the linked notes; the phase lists below keep the history.

### Model and scenarios
1. [ ] **2050 blockade exposure:** designed in `notes/BLOCKADE_2050_DESIGN.md`, not built. It needs four decisions:
   - stocks for the new fuels (proposed: synthetic methane 14 days, synthetic oil 90 days, ammonia 14/30/60 days);
   - one shortage price, or protect electricity and heat first;
   - which 2050 systems to test;
   - daily or 4-hour networks (the 4-hour runs now exist).
   Then build `sandbox/blockade_2050.py`, its tests, the exporter block and a "2050" choice on `docs/energy-security.html` (about one working day).
2. [ ] **Import prices for Taiwan:** Hampp et al. (2023) price delivery to Germany. Find or estimate delivery to Taiwan (shipping distance, terminals).
3. [ ] **Capture retrofits:** only new gas combined cycle with capture is offered; existing gas and coal plants cannot be retrofitted.
4. [ ] **Methanol:** the model has no methanol bus for Taiwan's demand.
5. [ ] **Combined sensitivity:** Taiwan costs together with the high import price and the official mix, rather than one change at a time.
6. [x] **More regions (12-bus overlay & 345 kV cutset diagnostics):** added `config/scenarios/clusters_12.yaml` (`[12]` subregions) and exported latitudinal 345/161/69 kV cutsets across `elec.nc`, 12-cluster `elec_s.nc`, and 6-cluster `elec_s_6_ec.nc` into `docs/grid.html` (solving a full 12-node sector chain remains optional future work).
7. [x] **CO₂ price check:** verified that `-n.global_constraints.mu["CO2Limit"]` (`467 €/t`) across 2050 ×1 import runs is analytically pinned by marginal carbon-neutral synthetic oil imports (`120 €/MWh ÷ 0.2571 tCO₂/MWh = 466.7 €/t`); exported `co2_stored_price_EUR_t` (`392–470 €/t`) and load-weighted `elec_price_EUR_MWh` (`100.9–180.3 €/MWh`) in `viewer/export_dashboard_data.py`.
8. [ ] **Other weather years:** the 2011 and 2018 cutouts (Phase 4 #3). *(Partially done: 2013 vs. 2018 cutouts, severe hydro drought `-50%` inflow & calibrated onshore wind stress tests exported to `docs/weather-re.html`; `2011` ERA5 cutout still to download if needed.)*
9. [ ] **Today's system:** hydro inflow, fuel costs and coal constraints, battery hours, pumped-hydro use (Phase 3 #4, #6, #8, #10).
10. [ ] **2025 reference rerun** with the current fleet and the fork options.
11. [ ] **Future years:** the 2026 outlook (Phase 4 #4) and letting the model invest in 2030/2034 (Phase 4 #5).

### Data to verify (evidence `search_summary` in `data/sources.csv`)
12. [ ] **CO₂ storage:** the 2050 volume of 40 Mt/yr. It is not in the CCUS action plan's text; check the NDC pathway PDF by hand.
13. [ ] **2050 demand:** the official 2050 electricity demand. The model uses its own +2.5%/yr.
14. [ ] **Taipower total:** Taipower's 2024 system generation of 251.4 TWh (the key fact has no link).
15. [ ] **Ammonia turbines:** their efficiency (Ammonia Energy Association).
16. [ ] **Geothermal cost:** IRENA's geothermal cost.
17. [ ] **Ammonia cost:** the Ammonia Energy Association's CO₂-free ammonia cost.
18. [ ] **Japan hydrogen target:** Japan's hydrogen cost target.
19. [ ] **Fuel stocks:** the stock figures behind the blockade cases (LNG safety stock page, news and think-tank sources).
20. [x] **Registry:** registered all 8 transcribed/archived files in `data/official/`, linked `moeaea_household_appliances_2024` to its transcribed CSV, and added the missing link to `taiwan_key_facts.csv` (`data/check_data.py`: `68 sources checked: 0 errors, 0 warnings`).

### Website
21. [x] **Visitor counts:** GoatCounter on every page (https://taiwan-energy-system-platform.goatcounter.com/).
22. [ ] **Scenario request form:** the form service key.
23. [ ] **Repository size:** `docs/data/sandbox` is 12.5 MB and grows with each scenario; consider trimming time series or moving them to release assets.
24. [ ] **Live solving (Phase 2):** designed in `sandbox/PHASE2_LIVE_SOLVING.md`, not built.

### Grid and energy networks
25. [x] **Detailed Taiwan electrical grid & energy network data:** compiled Taipower transmission/substation stats (`18,782 ckt-km`, `627` substations), MOEA historical line losses & load factors, 10-Year Grid Resilience Plan (`NT$564.5B`), 345 kV trunk bottlenecks/upgrades, OpenStreetMap (`734` substations, `1,876` lines, `253` cables) vs. PyPSA `elec.nc`/`elec_s_6_ec.nc` analysis, and all 7 LNG terminals & figure-8 gas pipelines into `notes/TAIWAN_GRID_DATA.md`, `data/sources.csv`, `data/taiwan_key_facts.csv`, `viewer/export_grid_data.py`, and the dedicated `docs/grid.html` tab.
26. [ ] **Verify and replace `search_summary` grid/gas statistics** with direct official files/links (Taipower `18,782 ckt-km` / `627` substations sustainability report table, `NT$564.5B` resilience plan breakdown, CPC LNG tank & pipeline data).
27. [x] **Fix Hualien 690 kV OSM tagging artifact (`way/1331526157`, `初英分歧線`):** overrode `"690000": "69000"` in the fork's `scripts/clean_osm_data.py` (documented in `FORK_CHANGES.md` and pinned in `model.lock`). *(Existing pre-built `elec.nc` in `tw_test2` retains the snapshot until `clean_osm_data` is rerun.)*
28. [ ] **Ingest Taipower open feeder & HV hosting capacity datasets** (`data.gov.tw` / `taipower.com.tw` 11/22.8 kV feeders and 69/161 kV substation remaining capacity) and reconcile missing OSM multi-circuit line tags against real 345 kV North–Central transfer margins (`104 MW` C→N, `1,608 MW` S→C).
29. [x] **Model sub-national LNG terminal & gas pipeline bottlenecks** in `sandbox/levers.py` & `sandbox/run_scenario.py` (`yongan_lng`, `taichung_lng`, `guantang_lng`, `subsea_gas_pipeline`) and export 30-day blockade stress tests to `docs/grid.html`.

### Weather and renewable potential
30. [x] **Detailed Taiwan weather & RE potential dataset and website tab:** exported ERA5 2013 vs. 2018 spatial weather fields, wind roses, diurnal/seasonal complementarity, 30-plant hydro inflow, Dunkelflaute & typhoon cut-out analysis, 5-carrier technical potential (`solar`, `onwind`, `offwind-ac`, `offwind-dc`, `offwind-float`), Copernicus/GEBCO/WDPA exclusion rules, and 22-county official solar approvals into `notes/TAIWAN_WEATHER_RE_DATA.md`, `viewer/export_weather_re_data.py`, `docs/data/weather_re_data.json`, and `docs/weather-re.html`.
31. [ ] **Multi-year ERA5 weather climatology (e.g. 2011–2024):** extend beyond 2013 and 2018 cutouts to quantify multi-year typhoon, drought (2021 hydro drought), and Dunkelflaute tail risks.
32. [ ] **Bias-correct ERA5 onshore wind/solar against CWA ground stations** (`opendata.cwa.gov.tw`) and Taipower real-time solar/wind output to tighten Central Mountain Range and urban rooftop accuracy.
33. [ ] **Overlay MOEA offshore wind block-development zones (區塊開發) and rooftop-solar building footprints** on the model's `0.3°` potential cells.

### Repositories
34. [ ] **Upstream pull requests** for the bug fixes in the fork's `FORK_CHANGES.md`, section 2 (`notes/REPO_SPLIT_PLAN.md`, step 6; postponed).
35. [ ] **Update the fork** to current upstream (step 7; about 73 commits behind as of 2026-09-26).
36. [ ] **Old branch:** delete `pypsa-taiwan-dev` in the fork once nobody needs it (the tag `pre-split-2026-09` keeps its state).
37. [ ] **`model.lock`:** update it after the next fork change (it matches fork commit `ef45b96f` now, the tip of `taiwan` on 2026-12-23).

### Published results to check
38. [ ] **2050 adequacy ([issue #1](https://github.com/BartonChenTW/taiwan-energy-model/issues/1), open since 2026-09-30):** a check with hourly shapes finds the 2050 fleet short on a calm summer weekday evening (19:00): 9.5–12.9 GW in `official_imp` and 2.4–6.0 GW in `official_imp_4h`, although both runs report no unmet demand. Proposed in the issue:
   - re-solve the 2050 dispatch at 1-hour steps with fixed capacities, also for a second weather year, and report unmet demand;
   - limit vehicle-to-grid (60.6 GW in the model) to a realistic share, e.g. 10–20% in the evening;
   - add a firm-capacity margin, or report the margin over the net peak;
   - if the fleet changes, update `sector_pathway.json` and `notes/TAIWAN_2050_PATHWAY.md`.
39. [ ] **Reproduce the base case from a fresh clone** (needs a machine with the model). `config/scenarios/base_case.yaml` was written on 2026-12-23 from the settings in `sandbox/levers.py` and has not been solved since.
   - Run it and print the three figures with the commands in `GETTING_STARTED.md`, section 5, then run `$PY -m pytest sandbox -q` in this folder.
   - Expected (`docs/data/index.json`): objective 9.4119e9, 834.9 GWh unserved, 134.1 Mt CO₂.
   - The published run used OpenStreetMap data of 2026-07-17 and the model before the Hualien 690 kV fix (#27). A fresh clone downloads current data, so the result may differ. If it does, archive the OSM extract or republish the base case.
   - The website exporter still reads Test 2's own folders (`BASE_RUN` in `viewer/export_model_data.py`), so refreshing the site also needs the networks of Test 2.
40. [ ] **MOTEL records:** `data/export_motel.py` no longer gives exactly the committed files. No value changes; one source description drops an outdated file path, and some lines wrap differently. Re-export them when the records are next updated.


## Phase 1: baseline model (today's 2025 energy system runs, results make sense)

1. [x] run test 1 with today's configuration (no expansion for RE and load shedding) and see why some doesn't work (bus TW1 0 and TW2 0 are isolated)
   - Completed 2026-07-23: `tw_test1_highs_2013_7d_4h_6b` has a solved result and uses fixed current-system settings.
   - Finding: `TW1 0` and `TW2 0` are inherited from disconnected OSM/base-network subnetworks before final clustering. See `notes/log.md`.
2. [x] why two buses in TW are isolated?
   - Answer: they came from disconnected OSM/base-network subnetworks and were preserved by clustering before the Test 1 config fix.
3. [x] solve the bus isolated issue for Test 1 clustering
   - Completed 2026-07-23: added `cluster_options.simplify_network.p_threshold_merge_isolated: false` and `s_threshold_fetch_isolated: 0.05` to both Test 1 configs.
   - Verified after rerunning `tw_test1_gurobi_2013_7d_4h_6b`: `elec_s.nc`, `elec_s_6.nc`, and the prepared solve network each have one connected component and no isolated buses.
4. [x] does the gurobi solver work?
   - Answer: yes, `results/tw_test1_gurobi_2013_7d_4h_6b/networks/elec_s_6_ec_lcopt_Co2L-4H.nc` was produced after the Test 1 Gurobi run.
5. [x] with no RE and load shedding extendable, can bus TW0 meet demand? Check whether the remaining issue is feasibility/capacity rather than physical connectivity.
   - Answer (2026-09-24, corrected the same day): connectivity is solved. Test 1 (March week) meets demand without load shedding. Test 2 (full year) is infeasible because the aggregated **transmission corridor into Taipei** (line `TW0 1`–`TW0 4`, limit 0.7 × 13.93 GW) cannot carry the summer peak. The limit binds in every shedding snapshot while spare gas capacity sits elsewhere. With `lines.s_max_pu: 1.0` the full year has no unserved energy. An earlier note said "capacity shortfall, no line at its limit"; that check wrongly compared flows with `s_nom` instead of `s_max_pu × s_nom`.
6. [x] what is the performance difference between Gurobi and Highs?
   - Answer (2026-09-24): identical results. Test 1: both about 0.05 s. Full-year Test 2 diagnostic: Gurobi `0.84 s` vs HiGHS `9.26 s` solver time (about 11×), `16.1 s` vs `24.2 s` for the whole step.
7. [x] rerun `tw_test2_highs_2013_fullyear_4h_6b` with valid weather data (2026-09-24: infeasible, see #5)
8. [x] build a full-year 2013 Taiwan cutout (ERA5 via CDS), then rerun Test 1 (both solvers) and Test 2
   - 2026-09-24: `cutouts/cutout-2013-era5-tw.nc`, 8,760 hourly steps, 374 MB. Its time range is fixed in the Test configs.
9. [x] fix the transmission grid for current-system runs: set `scenario.ll: ["v1.0"]` in the Test configs
10. [x] add a check that the cutout time range covers the snapshots
   - `check_profile_covers_snapshots()` in `scripts/add_electricity.py`
11. [x] calibrate demand to today: `load_options.scale: 0.86` (GEGIS 2030 profile scaled to 2024's 288.6 TWh). Superseded the same day by 0.749 (Taipower system), see Phase 3 #5.
12. [ ] make Test 2 feasible with realistic inputs: the binding constraint is the Taipei transmission corridor in the 6-bus model (see Phase 3 #9)


## Phase 2: visualise input/output data of today's model

1. [x] create raw input viewer for PyPSA Taiwan
   - Completed 2026-07-23: `viewer/raw_input_viewer.ipynb` now shows raw OSM inputs, base-network CSVs, PyPSA network elements, renewable profiles, busmaps, isolated-bus counts, and per-network bus maps.
   - Helper functions are consolidated in `viewer/viewer_helper.py`.
2. [x] update the GitHub Page to show the latest results (in both English and Traditional Chinese for Taiwan)
   - 2026-09-24: rebuilt `docs/`. The page reads `docs/data/`, generated by `viewer/export_dashboard_data.py`; nothing is typed in by hand. See `notes/GITHUB_PAGES.md`.
3. [x] run more runs and check the results, then put them on the GitHub Page
   - 2026-09-24: Test 1 (both solvers), Test 2 and the Test 2 load-shedding diagnostics (both solvers). The exporter flags each case automatically.
4. [x] review input data, time series. Dashboard "Inputs" section:
   - demand: national time series, plus annual total and peak per bus
   - renewable availability `p_max_pu` for solar, onwind, offwind and ror, with mean capacity factors
   - hydro inflow and storage: storage hours are in the technology table (reveals pumped hydro `max_hours = 0`)
   - cutout coverage: automatic warning, plus the check in `add_electricity.py`
5. [x] review input data, technology. Dashboard technology table: units, capacity, marginal and capital cost, efficiency, CO₂ intensity, lifetime, storage hours, mean build year, extendable; line table with capacity, length and loading
6. [x] review results data. Dashboard "Results" and "All runs" sections:
   - key figures (demand, CO₂, mean price, unserved demand, solve time)
   - generation mix and installed capacity, with capacity factors in the table
   - dispatch time series, with storage charging below zero and unserved demand
   - national electricity price
   - network map with line loading
   - run inventory and generation mix by run
   - not yet: prices per bus over time, and system cost broken down by component


## Phase 3: implement updated/customised input data

Found while checking the 2026-09-24 results against Taiwan 2024 (gas 42.4%, coal 39.3%, nuclear 4.2%, renewables 11.6%, pumped storage 1.1%; model: coal 55%, gas 21%, nuclear 15%, renewables 9%):

1. [x] nuclear: remove or phase out the 5.3 GW (Maanshan 2 shut down in May 2025)
   - 2026-09-24: done in the draft fleet (#2); the Taipower list has no nuclear units.
2. [x] fleet capacities: update to 2025 levels. **Enabled 2026-09-24; to review, see `notes/REVIEW_CHECKLIST.md`.**
   - 2026-09-24: `data/fleet/custom_powerplants.csv` built by `data/build_custom_powerplants.py` from Taipower's official unit list (snapshot 2026-09-24), with coordinates from OSM or powerplantmatching and solar spread by Energy Administration county data. Sources and assumptions: `data/README.md`.
   - Totals: gas 22.3, coal 11.4, oil 1.3, solar 15.4, offshore wind 3.4, onshore wind 0.8, hydro 2.1, pumped hydro 2.6, batteries 0.85 GW (60.1 GW; Taipower states 59.8 GW for 2025).
   - Enabled in the Test configs: `custom_powerplants: replace`, `powerplants_filter` up to 2026, `estimate_renewable_capacities.stats: false`. Total 64.0 GW, including 3.9 GW of new gas units (#7).
3. [x] pumped hydro: set real storage hours (6 h in the draft fleet, source in the README). The draft also fixes the root cause: the old list had no `Duration`, and `add_electricity` only replaces `max_hours == 0`.
4. [ ] hydro: check run-of-river and reservoir inflow (run-of-river capacity factor was 2.8%; 15% with the draft fleet)
5. [x] demand: scale to **Taipower-system** generation, not the national total (scale 0.749 enabled 2026-09-24; the 251.44 TWh figure is still to confirm)
   - The draft fleet covers Taipower's system only, so demand scaled to 288.6 TWh (national, including self-generation such as Mailiao) is too high. Scale 0.749 gives 250.9 TWh against 251.44 TWh for Taipower 2024 (to confirm), and a 41.4 GW peak against the official 40,882 MW.
   - Diagnostic with the fleet and scale 0.749: unserved 0.83 TWh (0.33%), June–August, all behind the Taipei corridor (#9). Mix: gas 46%, coal 40%, renewables 14% (Taipower 2024: gas 47%, coal 31%, renewables 12%, nuclear 8%).
6. [ ] costs: move from `costs_2030.csv` to current fuel prices, and consider coal availability or emission limits; coal still runs at a 100% capacity factor
7. [x] new units in trial operation: Taichung CC #1–2 and Hsinta new CC #3 (1,300 MW each, sources in `data/supplementary_units.csv`) added 2026-09-24. Hsinta new CC #2 is left out (not generating yet). They did **not** change the unserved energy, because the limit is transmission (#9).
8. [ ] battery storage hours: currently pypsa-earth's 6 h default; Taiwan's grid batteries are probably shorter
9. [ ] transmission into Taipei: in the 6-bus model one aggregated line (`TW0 1`–`TW0 4`, 13.93 GW rating, 0.7 usable) carries all imports to the Taipei bus (87 TWh demand, 3.8 GW local generation). Options: check the OSM 345 kV corridors in the base network, run with more buses (SIMULATION_TABLE runs 5–6, 20 buses), or revisit `s_max_pu`.
10. [ ] pumped hydro is unused in the full-year runs (capacity factor 0%): coal runs at 100%, so there is no cheap surplus to pump with. Linked to #6 (coal constraints).


## Phase 4: run/test future scenarios

1. [x] future fleets for 2030 and 2034 from the MOEA 2025 supply-demand report (thermal schedule Figure 3-3, renewable targets Table 3-1): `data/build_future_powerplants.py`. To review, see `notes/REVIEW_CHECKLIST.md`.
2. [x] scenario configs `config/scenarios/future_{2030,2034}.yaml` (2013 weather, demand +1.7%/yr, fixed grid, load shedding allowed) and results on the dashboard (2026-09-24)
3. [ ] weather-year sensitivity: `config/scenarios/weather_{2011,2018}.yaml` written. 2018 is solved and published (51.2 GWh unserved); 2011 waits for its ERA5 cutout.
4. [ ] future years with the 2026 outlook (+2.5%/yr demand, about 26 GW new gas) once the full report is published
5. [ ] let the model invest (extendable generators, storage, lines) in future years, instead of the fixed planned fleet


NOTE:
 - [2026-07-23] it seems gurobi can run
